# Field surrogate (Stage 2) — implementation roadmap

Umbrella tracking doc for the **field-based surrogate**: a latent-dynamics model
(zₜ, kinematicsₜ) → (zₜ₊₁, forcesₜ), the DreamerV3-style world-model architecture from the
2026-04-28 lab meeting deck (`content/04-mlsurrogates.md` in the vault), whose encoder and dynamics
architectures are decided empirically by F3's bake-off (see "F3 framing decision" below) rather than
fixed up front. Same conventions as `docs/force_surrogate/roadmap.md` (this doc's sibling,
"Track B"): OpenSpec changes authored just-in-time per PR, GitHub issues drafted lazily, status checkboxes here
are the source of truth.

**Relationship to Track B:** this was originally scoped as funded-only, gated on an NVIDIA H100
award (`docs/force_surrogate/roadmap.md` CC-6 / "Out of scope", now both superseded — see the note
there dated 2026-08-07). Not waiting for that award. This roadmap starts the work on the existing
Salk RunAI `talmo-lab` A40 allocation and the local RTX A5000, same hardware Track B used.

**Sequencing note (updated 2026-08-10):** Track B's frozen coarse corpus and the fine corpus's
committed decks carried a wing-hinge geometry defect since the 2026-07-02 axis-convention refactor
(fixed by `fix-force-surrogate-sweep-hinge`), which also found the fine corpus's prior cluster
regeneration (submitted via the already-merged `add-fine-grid-corpus-full` scaffolding; the actual
Argo job ran 2026-08-04→08-07) ran against that defect and needs re-running regardless of any
Stage-2 decision. That already-run job cost ~54 A40-GPU-hours (now sunk, invalidated by the hinge
defect); the pilot report's own pre-run projection for a full 27-config fine-grid regeneration is
~61 hours (~2.55 days) — the two numbers describe different things (actual sunk cost vs. a
separate projection), not a discrepancy. Rather than pay for a second full regeneration later,
**F1's standalone field-capture pilot below is superseded**: the corrected fine-grid re-run is
bundled with full 27-config field capture directly, in `add-fine-corpus-field-capture` — an
explicit, deliberate deviation from this roadmap's own
CC-F3 "measure storage on a small pilot before committing to the full corpus" default, decided
with the user rather than assumed. That follow-on change measures storage from the real run instead
of a preceding pilot (see its proposal's "Deviation and scoping decisions"). It must also re-confirm
`dt=5e-4` numerical stability against the corrected hinge before submitting — the fine-grid pilot's
stability result was measured against the buggy midspan pivot's roughly-half-length rotation arm and
is not confirmed to transfer (see `docs/force_surrogate/fine-grid-pilot-report.md`'s geometry note).
`talmo-lab`'s RunAI quota was already at 171.74% allocation during the fine-grid force pilot
(`docs/force_surrogate/fine-grid-pilot-report.md`) — still confirm quota headroom before submitting.

> **Resolved 2026-09-19 — it did not transfer.** The corrected-hinge fine-grid run (this note's own
> `add-fine-corpus-field-capture` regeneration) was submitted at the pilot's `ns.cfl = 0.3` and
> confirmed, per issue #92, that the pilot's stability result did **not** transfer to the corrected
> geometry: 15 of 27 configs were CFL-limited, truncating mid-wingbeat. The fix
> (`add-fine-corpus-run-verification`, `ns.cfl = 0.3 → 0.6`) is merged and the corpus has since been
> regenerated and re-run at `ns.cfl = 0.6`; `examples/prelim_sweep_fine/`'s 27 configs are now all
> stable at the validated `dt = 5e-4` with zero CFL limiting, confirmed by the post-run acceptance
> gate.

---

## Vision

Extend Track B's kinematics→force map into the architecture the NVIDIA Academic Grant draft proposal
describes (`nvidia-proposal/draft/proposal.md` in the vault — **unsubmitted**: the program closed
before submission and we are waiting for it to reopen): a latent state, plus a dynamics model that
rolls it forward — the piece that makes an eventual RL-in-the-loop (MJX-Warp) training run possible,
since a latent state is what would let the surrogate carry flow history the wing's commanded motion
alone does not determine. **Whether that history matters on our data is an empirical question F3
answers**, not an assumption.

### Still the *not-yet-in-the-RL-loop* surrogate

| | **Track B (done)** | **This roadmap (Stage 2)** | **Funded / long-term** |
|---|---|---|---|
| Mapping | kinematics(+phase) → force coefficients | (z,k)→(z',forces), z from F3's winning arm | same, + RL-in-loop |
| Inputs | scalar kinematic parameters | kinematics window; CFD field snapshots (velocity + ∇p) | + multi-agent swarm scenes |
| Model | small PhysicsNeMo MLP | F3 bake-off: windowed MLP / `Mesh_Reduced` + `Sequence_Model` / DoMINO | + MJX-Warp deployment, ablations |
| In RL loop | no | no (this roadmap trains the surrogate only) | yes |

The force-surrogate outputs are the IB force and moment on the wing
([sign convention](../coordinate-convention.md#force-and-moment-sign)); the solver's free-body
balance would add a grid-dependent internal-fluid term, together with its angular counterpart for
the moments, whose physical status is open (#135).

Framing carried over from Track B CC-4 (scientific honesty): report what this pipeline actually
achieves at each PR, not the hoped-for end-state.

## F3 framing decision (2026-10-15)

### The finding: stock DoMINO is geometry → fields, not fields → latent

Verified against `NVIDIA/physicsnemo` — `physicsnemo/models/domino/model.py` last changed at
`cbb1bf1` (2026-05-04), unchanged between the 2026-09-22 check and this decision:

- `DoMINO.forward()` reads geometry (`geometry_coordinates`, the `sdf_*` grids, `surface_mesh_*`),
  sampled positions (`volume_mesh_centers`, `pos_*`) and `global_params_*`, and **returns**
  `(volume_output, surface_output)`. No flow-field value is an input. `GeometryRep` is called as
  `geo_rep_volume(geo_centers_vol, p_grid, sdf_grid)` — it encodes geometry.
- The DoMINO paper (arXiv 2501.13350) abstract: *"DoMINO is a point cloud-based ML model that uses
  local geometric information to predict flow fields on discrete points."*
- PhysicsNeMo's transient DoMINO example (`transient_conjugate_heat_transfer_tank_fill`) is still
  geometry → fields: static geometry from the first timestep plus global parameters, all future
  timesteps in one forward pass, "no autoregressive rollout".

So the former F3 row, "DoMINO encoder: field snapshot → latent z", describes no DoMINO
configuration. **Provenance of the error:** the 2026-04-28 lab deck's slide 31 used DoMINO
*correctly* — encoder input = the wing surface point cloud (IB markers) — while its slide 29 caption
said "encoder compresses CFD snapshots → z". The June grant draft merged the two into one
self-contradicting sentence ("a DoMINO encoder (PhysicsNeMo's geometry neural operator) that
compresses each CFD flow state into a latent vector z"), and this roadmap inherited the flow-field
reading. The January 2026 slide deck (`eberrigan_physics_nemo_for_rl_proposal.pdf`, byte-identical
to `slides.pdf`) never mentions DoMINO.

**Why DoMINO-as-field-predictor alone is not the answer either:** a flapping wing passes through the
same pose twice per beat with different flow, so a pose → field map is ill-posed. Adding phase and
the config parameters as global parameters makes it well-posed **for fixed periodic kinematics**, but
once the commanded kinematics change mid-flight — an explicit goal after hover — the wake was built by
the previous command and there is no parameter vector to condition on. DoMINO has no state slot.

**PhysicsNeMo does ship a field → latent encoder:** `physicsnemo/models/mesh_reduced/` (last changed
`8e81b62`, 2026-02-11) — `Mesh_Reduced` (PbGMR-GMUS, arXiv 2201.09113), whose `encode()` takes node
field values to a latent at pivotal nodes, plus `Sequence_Model`, which rolls a latent sequence
forward with an optional physical `context` vector. Worked example:
`examples/cfd/vortex_shedding_mesh_reduced/`. **Unverified at our scale:** that example is 1,699
nodes in 2D; our corpus is 256×128×256 ≈ 8.4 M cells. On our fixed Eulerian IB grid the graph is
built once, never rebuilt, which removes the "graph rebuild each step" objection
`ml-surrogate-notes.md` raised against graph models (that objection assumes a body-fitted mesh) —
an inference, not a measurement.

### The decision

1. **F3 is a three-arm bake-off**, not an architecture commitment. One harness, the same held-out
   configs, two metrics (force error vs. CFD; inference latency):
   - **Arm A — first:** Track B's MLP with a **kinematics window** in place of instantaneous
     parameters + phase. The baseline any field model must beat.
   - **Arm B:** `Mesh_Reduced` encoder + `Sequence_Model` latent dynamics, kinematics as `context`.
   - **Arm C:** DoMINO used as designed — wing pose + phase + config parameters → fields.

   This is the draft proposal's promised "DoMINO-vs-DeepONet ablation", widened by one arm and given
   an honest baseline.
2. **A hover-only gate after arm A — a shortcut, never a cancellation.** On the 27 hover configs the
   kinematics are periodic, so a kinematics window is fully determined by the config parameters +
   phase: **on this corpus arm A carries no more information than Track B's existing model**, and the
   gate can only answer "on hover, does a kinematics baseline already reach the CFD's own noise?" It
   says nothing about history dependence after a command change. Outcomes:
   - **Pass** (arm A's held-out error within the CFD uncertainty) → arms B and C are **not evaluated**
     on the hover corpus; they are evaluated only on the commanded-change configs.
   - **Fail** → arms B and C are evaluated on the hover corpus as well as the commanded-change configs.

   Either way, hover snapshots remain available as **training** data (e.g. arm B's encoder): the
   gate decides where the arms are evaluated, not what they may learn from — 3–5 switching runs alone
   are too few to train an encoder.

   The uncertainty must be **measured before the gate is applied, not assumed**. It is
   component-dependent (T3c GCI_fine: CF_normal 3.7%, CF_chord 27.6%), so the gate is applied per
   component.
3. **Commanded-change configs always run, whatever the gate says.** A *command* is the kinematics
   the RL policy controls (stroke amplitude, frequency, pitch). Every hover config holds its command
   fixed for the whole run, so no hover result can show whether a latent is needed once the command
   changes. A handful (~3–5) of configs whose command switches mid-run (e.g. 2 beats at one stroke
   amplitude, then 2 at another) are **designed in F3's change and run after arm A** — arm A sets
   the order of work, not whether these runs happen. **How to produce them is itself open**
   (open question #6).
4. **No regeneration for pressure.** IAMReX stores pressure **nodally**
   (`NS_setup.cpp:376`, `Press_Type` on `TheNodeType`) and `gradp` cell-centered (`:386`); plotfiles
   carry cell-centered state, so our decks have `gradpx/y/z` and no `p`. In incompressible flow `p` is
   a function of `u` via the pressure Poisson equation and is fixed only up to a constant, so
   velocity + ∇p is the complete prognostic state plus the gauge-invariant term worth precomputing.
   Every **new** deck — starting with the commanded-change configs — sets
   `amr.derive_plot_vars = avg_pressure` (`NS_setup.cpp:494`; the domain study's decks in `examples/settling_check_domain/`, #204,
   are the first to set it),
   so pressure comes free whenever new CFD runs for another reason. A full-corpus regeneration just
   for it would add ≈ +76 GB (+13%) — derived from #112's measured 67.1 MB/field, not measured.
5. **Harpreet Sethi deck waits for arm A's result**, then asks whether `Mesh_Reduced` is the right
   tool on a fixed Eulerian IB grid and whether it has been run at 10⁶–10⁷ nodes. This replaces the
   long-open "DoMINO for rapid motion" question (`ml-surrogate-notes.md` Open Question #2).
6. **The draft proposal's Stage-2 text is corrected when the program reopens**, folding in arm A's
   result and Harpreet's feedback, so it is rewritten once.
7. **F2's output carries forward.** `FieldSnapshot` / `PointCloud` / `FieldCorpus` serve all three
   arms unchanged (`PointCloud.coords` / `.values` are `Mesh_Reduced`'s `position_mesh` / `x`).
   `to_domino_volume` is kept for arm C but is **known incomplete**: `forward()` also reads six keys
   absent from `GEOMETRY_HALF_KEYS` (`pos_volume_closest`, `pos_volume_center_of_mass`,
   `pos_surface_center_of_mass`, `surface_mesh_neighbors`, `surface_neighbors_normals`,
   `surface_neighbors_areas`), and its `grid` is the snapshot's own cell centres where stock
   DoMINO's is a fixed-resolution `interp_res` grid over the bounding box, paired with `sdf_grid`
   (#112; see `domino_adapter.py`'s module docstring). Both are arm C's to fix.

### Revision (2026-11-18): F3 becomes a model-comparison bench

Exploratory experiments E0–E7 (2026-11-16/17, local branch `explore-surrogate-experiments`, not
merged; exploration code, unreviewed) changed what F3 is for. The goal is no longer one verdict but
a **fair comparison of surrogate families that records where each one breaks**, because different
physics (fixed motion now, commanded changes later) will favour different models. What changes:

1. **One shared bench, model families plug in.** Same data, same splits, same metrics and
   yardsticks for every model; limitations recorded as numbers (accuracy, training cost, inference
   time, memory, degradation with fewer training configs). Every learned-model score is the spread
   over ≥ 5 seeds (config-resolved scores on this corpus are strongly seed-dependent).
2. **Two kinds of test, both inside the existing 27 configs, no new CFD:**
   - *Interpolation:* the corpus's 6 holdout configs, as now.
   - *Extrapolation:* hold out each face of the 3 × 3 × 3 grid in turn (e.g. all 9 `s55_*`
     configs) and train on the other 18. Because 18 configs is itself a data cut (E4: at the
     exploration's fixed hyperparameters the ridge fell to 0.41 on one of five random 18-config
     subsets; F3a separates the subset effect from the hyperparameter effect, `ridge_fixed` vs the
     re-selected `ridge`), every face score is reported beside random 18-configuration controls
     scored on the holdouts, and a like-for-like view; see the
     [fine README bench section](../../examples/prelim_sweep_fine/README.md#comparison-bench-f3a)
     for what that does and does not separate.
3. **The hover gate is run on main, not taken from E1.** On hover, arm A is Track B's MLP (a
   kinematics window adds nothing to periodic kinematics). E1 found it inside the CFD uncertainty
   yardsticks on the worst of 5 seeds, **narrowly** (worst-seed normal-peak error 3.2% against a
   3.7% band borrowed from one config, T3c in `examples/flapping_wing/RESULTS.md`) and only *about equal to* the settled-beat difference
   from E0b (beat 2 vs beat 6: 0.8–2.9% of peak at 45° pitch, 0.8–5.0% at 30°, coarse grid, two
   configs). F3a re-measures this on main and records a provisional verdict per component and
   yardstick, with no overall verdict; see the
   [fine README bench section](../../examples/prelim_sweep_fine/README.md#comparison-bench-f3a).
   Entries: the current MLP; the MLP with optional phase harmonics (default off, E4: skill 0.987 →
   0.995 with 3 harmonics; the shipped default does not change); the larger MLP (width 256,
   depth 5) with and without the harmonics (#195); a Fourier × polynomial ridge model as a
   reference a learned model must beat (E4: skill 0.9991 on the full 21 configs), re-selected per
   split, and the same ridge at the exploration's fixed point (`ridge_fixed`). For its collapse on
   one 18-config subset, see the fine README bench section.
4. **Arm C is run on hover even if the gate passes**, as a deliberate exception to decision 2
   above: the purpose is to learn the family's limits, not to pass a gate. Its yardstick is a
   field model that needs no encoder: wing-frame POD + a kinematics → coefficients ridge model
   (E7: near-wing velocity of unseen configs to 8.1% at 64 modes, against a 4.3% reconstruction
   floor and 19.2% for reusing the nearest training snapshot). Arm C starts as a throwaway spike;
   it gets a reviewed change only if the spike earns one.
5. **The baseline flow latent is wing-frame POD, not stock `Mesh_Reduced`.** E5: for the same
   fluid at full resolution, wing-frame POD reconstructs held-out flow to 4.3% at 64 modes against
   17.8% for lab-frame POD. E6: stock `Mesh_Reduced` fits at most ~18k nodes on the A5000 and at 216
   latent values reconstructed held-out flow to 16% against 4.6% for POD (stock, untuned, one seed,
   8× block-averaged — not a verdict on tuned graph encoders). Any learned encoder is judged
   against wing-frame POD at equal latent size. The wing-frame box stops at the wing tip; reaching
   past it needs a wider cached field patch.
6. **The corpus is rerun, so the bench must be rerunnable.** Corpus runs are 2 beats and the flow
   needs 4–5 to settle to within 1% of peak (E0b, coarse grid, two configs). #192's settling
   check ended in `stop`, so the corpus is not being regenerated
   ([`examples/settling_check/DECISION.md`](../../examples/settling_check/DECISION.md)); the
   domain study ([#204](https://github.com/talmolab/mosquito-cfd/issues/204),
   [`examples/settling_check_domain/`](../../examples/settling_check_domain/README.md)) decides
   whether one follows. If it does, every bench number is recomputed.
   Numbers from the 2-beat corpus are labelled as such.

**What no result here may claim:** anything beyond interpolation inside, and extrapolation to a
held-out outer layer of, a 3 × 3 × 3 grid of configs, on second-beat data that has not settled, for generic
sinusoidal validation kinematics (not van Veen's and not a mosquito's, #142). The bench's own
statement of this scope, `BENCH_SCOPE`, is quoted in the
[fine README bench section](../../examples/prelim_sweep_fine/README.md#comparison-bench-f3a). Commanded changes,
history dependence and arms A/B proper still need the commanded-change runs (open question #6).

> **Framing gap (verified 2026-09-21), resolved 2026-10-15:** stock DoMINO is geometry →
> fields, not a fields → latent encoder. See "F3 framing decision" below for the finding and
> what replaced the original F3 framing.

## Inputs and outputs

- **Input:** the same validated flapping-wing setup and sweep grid as Track B
  (`examples/prelim_sweep_fine/`, 27-config preliminary grid) — but with field output turned on for at
  least a pilot subset. **Force labels are already solved by Track B — do not recompute them.**
  Reuse the IB-particle CSV → coefficient pipeline (Track B PR1/PR4 helpers) for `F_t`; this
  roadmap only adds the field half.
- **Intermediate:** AMReX plotfiles (`plt00100`, ...) per pilot/corpus config, read via a `yt`-based
  extractor into either a uniform-grid array or an unstructured point cloud (decision: F1/F2).
- **Output:** F3's bake-off result (which arm, if any, beats a kinematics window), the winning
  latent-dynamics model, `metrics.json`, and a Stage-2 evidence figure comparing this surrogate
  against Track B's MLP and against CFD on
  held-out configurations (mirrors Track B CC-4).

## Hardware

- **CFD (field-capture pilot + corpus):** Salk RunAI **A40** (same `:fp64` container Track B uses;
  only `amr.plot_int` / `ns.init_iter` change in the decks — no rebuild expected).
- **Training:** local **RTX A5000** (24 GB), same as Track B, unless F1's storage/volume projection
  says otherwise (open question — flag if field-snapshot volume doesn't fit local disk/VRAM budget).

---

## Cross-cutting concerns

Numbered `CC-F*` to avoid colliding with Track B's `CC-1..7` (this doc's sibling); Track B's CC-1
(reproducibility), CC-2 (cluster-free fixtures), CC-3 (force normalization), CC-4 (scientific
honesty), and CC-5 (pure-data convention) all apply here unchanged and are not re-stated.

### CC-F1. `ns.init_iter = 2` is required for any field-capture deck — this is not optional.
**Known defect, already hit once in this repo:** with `ns.init_iter = 0`, IAMReX writes
`x_velocity = 0` to every plotfile — the velocity field is computed internally but silently never
persisted (`examples/flapping_wing/RESULTS.md`, "Note on the velocity field"). Forces are
unaffected (they use the interpolated marker velocity, not the plotfile field), which is exactly
why Track B's force-only decks never needed to notice this. Any F1+ deck **must** set
`ns.init_iter = 2` and F1 must assert the resulting plotfile's velocity field is non-zero
(`u` range check, mirroring the flapping-wing RESULTS.md confirmation: `u ∈ [-9.98, +1.90]`)
before trusting any of it as training data.

### CC-F2. Reuse the existing field reader — do not build one from scratch.
`ml-surrogate-notes.md` (2026-02-25) assumed "PhysicsNeMo has no native AMReX reader... a data
pipeline to PhysicsNeMo is not yet built." That's stale: `mosquito_cfd.benchmarks.stress_integral.extract_eulerian_box`
(a `yt`-based Eulerian-box extractor, built for the T3b LEV work) already reads this repo's
plotfiles. F2 adapts/extends it rather than writing a new reader; a synthetic plotfile fixture for
CI already exists too (issue #33, closed — "committed synthetic AMReX plotfile fixture for CI
coverage of the yt adapter").

> **Resolved (`add-field-surrogate-reader`, F2, #105/#106):** the single `yt` covering-grid read
> now lives in `mosquito_cfd.field_surrogate.snapshot.read_field_snapshot`, and
> `extract_eulerian_box` is a thin delegating wrapper with an unchanged import path, signature and
> returned keys — still the entry point for every in-repo caller. CC-F2's "rather than writing a
> new reader" means **one read path**, not one module: the repo still has exactly one
> Eulerian-box covering-grid read (`benchmarks/analyze_sphere.py` keeps a separate `yt.load` for
> IB-particle access, which this CC never covered). It is bit-identical to the pre-refactor
> implementation wherever the request meets the domain on every axis, enforced by a differential
> test against a frozen, hash-pinned copy of it; elsewhere it returns no more cells than before,
> and that divergence is pinned against the same copy (design.md D1).

### CC-F3. Storage budget must be measured before committing to a full corpus, not assumed.
The `6–32 TB for 20 sims` figure in `ml-surrogate-notes.md` predates the fine 256×128×256 grid and
the AMR level count actually used — it is not a safe planning number here. F1's pilot must produce
a fresh per-config, per-`plot_int`-interval storage measurement (mirroring how Track B's fine-grid
pilot measured `s/step` before projecting the full-corpus cost) and choose:
  - **subsampling interval** (`amr.plot_int`) — balance temporal resolution against storage;
  - **AMR level handling** — interpolate all levels onto a uniform base grid (simpler, loses
    near-wing resolution) vs. keep the native multi-level structure as an unstructured point cloud
    (preserves resolution, maps onto DoMINO's point-cloud **query-point** input more naturally, per
    `ml-surrogate-notes.md` "Moving Boundary Handling" — this is about the spatial sampling format
    DoMINO's `volume_mesh_centers` accepts, not about flow-field values being an input to DoMINO at
    all; see "F3 framing decision" for why that distinction matters).

> **Superseded 2026-08-10 (see the Sequencing note above):** `add-fine-corpus-field-capture`
> measures storage from the full corrected 27-config run itself,
> not a preceding small pilot — a deliberate, user-approved deviation from this CC's own default,
> made necessary by that corpus needing to be regenerated regardless of the field-capture decision.

> **Storage measurement (2026-09-19, from the `add-fine-corpus-run-verification` re-run):** at
> `amr.plot_int = 100` (every 100 steps), the full 27-config corpus writes **≈0.58 TB of
> plotfiles** (441/369/324 plotfiles across the three `frequency_fstar`-grouped `max_step` values
> {4706, 4000, 3478}, ≈513 MB each) plus **≈0.23 TB of AMReX checkpoints** (restart-only, not
> field-surrogate training input) — **≈0.84 TB total** per full run. This is insensitive to the
> `ns.cfl` change itself (`ns.cfl` affects the realized timestep, not `plot_int`'s step-count
> cadence or per-plotfile size); the figure is not directly comparable to the earlier
> `add-fine-corpus-field-capture` sizing note above, which predated this corpus's second
> (CFL-driven) regeneration.

### CC-F4. Cluster-free fixtures for everything downstream of raw plotfiles.
Same convention as Track B CC-2: F2 (field reader) and F3 (bake-off arms) must be tested against the
committed synthetic plotfile fixture, not real cluster output — no RunAI, no GPU, no real
plotfiles in CI.

---

## PR / issue split

Status: ⬜ not started/superseded | 🟡 in flight | ✅ merged.

| # | OpenSpec change-id (proposed) | Scope | Env | Status |
|---|---|---|---|---|
| F1 | `add-field-surrogate-capture-pilot` | ~~Small (2–3 config) field-capture pilot~~ **Superseded 2026-08-10** — subsumed by the full-corpus field-capture run in `add-fine-corpus-field-capture` (see the Sequencing note above). Original scope: `ns.init_iter=2`, `amr.plot_int` on; assert non-zero velocity field (CC-F1); measure per-config storage at a few candidate `plot_int` intervals; go/no-go + subsampling recommendation for the full corpus (CC-F3). | cluster | ⬜ superseded |
| F2 | `add-field-surrogate-reader` | Adapt `stress_integral.extract_eulerian_box` into a general plotfile→array/point-cloud reader for encoder training input; tested against the existing synthetic plotfile fixture (CC-F2, CC-F4). | local | ✅ |
| F3a | `add-surrogate-comparison-bench` | **Revision 2026-11-18.** Shared bench (splits: interpolation, grid-face extrapolation, random 18-config controls and the E4 control; metrics, yardsticks, results table, ≥ 5 seeds) + force entries: current MLP, MLP with optional phase harmonics (default off), larger MLP with and without harmonics (#195), ridge reference re-selected per split, `ridge_fixed`. Provisional per-component, per-yardstick gate; no overall verdict. Code [#188](https://github.com/talmolab/mosquito-cfd/pull/188), larger MLPs [#216](https://github.com/talmolab/mosquito-cfd/pull/216), results [#224](https://github.com/talmolab/mosquito-cfd/pull/224); values in the [fine README bench section](../../examples/prelim_sweep_fine/README.md#comparison-bench-f3a). | A5000 | ✅ |
| F3b | `add-wing-frame-field-baseline` | Wing-frame resampling, matched-region POD and the kinematics → field ridge model as field entries on F3a's bench; block-by-block reads from the share. Starts after F3a's proposal is approved (`harden-field-reader-pre-f3` merged as #169). | A5000 | ⬜ |
| F3c | `add-domino-field-arm` | Arm C (DoMINO, geometry → fields) on hover, judged against F3b. Throwaway spike first; this change only if the spike earns it. Owns the #112 adapter gaps. | A5000 | ⬜ |
| F3 | `add-field-surrogate-bakeoff` (was `add-field-surrogate-encoder`) | **Split 2026-11-18:** the hover part is F3a–F3c above; this row keeps the commanded-change configs and arms A/B on them. Original scope: Three-arm bake-off (see "F3 framing decision"): arm A (windowed-kinematics MLP) first, then a hover-only gate against the measured CFD uncertainty that decides whether arm B (`Mesh_Reduced` + `Sequence_Model`) and arm C (DoMINO, geometry → fields) are also tried on hover data. Also designs and runs the ~3–5 commanded-change configs (with `avg_pressure`) after arm A — always, regardless of the gate. | A5000 (+ cluster for the new configs) | ⬜ |
| F4 | `add-field-surrogate-corpus-full` | Full-corpus field regeneration at F1's recommended subsampling/level policy, budgeted by F1's measured storage/time. **Re-scope after F3:** whether a larger field corpus is needed depends on F3's results on the commanded-change configs; F3's hover gate alone cannot decide it. | cluster | ⬜ |
| F5 | `add-field-surrogate-dynamics` | Latent-dynamics model (zₜ, kinematicsₜ) → (zₜ₊₁, Fₜ) at production scale, architecture taken from F3's winning arm (DeepONet stays a candidate, not a commitment). Reuses Track B's force labels (`F_t`) unchanged — no force recomputation. | A5000 | ⬜ |
| F6 | `add-field-surrogate-evidence-figure` | Stage-2 evidence figure: predicted-vs-CFD on held-out configs, Stage-2 surrogate vs. Track B MLP vs. CFD (CC-4 honesty conventions carried over). | local | ⬜ |

**Dependency order:** F1 → F2 (can start in parallel once the fixture exists, cluster-free) → F3
(needs F2's reader + the fine corpus; arm A needs only Track B's labels. F2 snapshots are
DataLoader-safe (picklable) and carry `(config_id, step, run_id)` + the run digest
(`harden-field-reader-pre-f3`, #169). `FieldCorpus` reads the manifest and run metadata through the
stdlib-only `mosquito_cfd._manifest` / `mosquito_cfd._provenance`, so a spawned DataLoader worker no
longer imports the force-surrogate stack (pandas, pyarrow, `matplotlib.pyplot`) on its first sample
(`share-light-corpus-helpers`, #177, #160). A worker's first `snapshot()` still imports yt, about
3 s; preload it in a forkserver or use persistent workers.) → F4 (only after F3's
commanded-change results; see its re-scope note) → F5 (needs F3's winning arm + Track B's existing force labels) → F6 (needs
F5's predictions). **F1 is superseded (see above); F2 onward now depend on
`add-fine-corpus-field-capture` for corpus data instead.**

## How to execute (per-PR loop)

Same as Track B: `/new-feature` per PR — feature branch → `/openspec:proposal` → `/review-openspec`
→ approval → `/openspec:apply` (TDD) → `/pre-merge-check`. Draft the GitHub issue first to
`c:\vaults\physics surrogate models\nvidia-proposal\github_issues\issue_<change-id>.md`, referencing
this roadmap row and the CC-F items it touches. Tick the status checkbox here on merge.

## Open questions (prioritized)

1. ~~**DoMINO for rapid motion**~~ **Resolved 2026-10-15** — moot: stock DoMINO is geometry →
   fields and cannot be the field encoder at all (see "F3 framing decision"). Replaced by #4 and #5.
   - **Still relevant to arm C (literature checked 2026-09-23):** even used as designed,
     no published DoMINO result trains on a single geometry moving/deforming continuously through
     time — every result found (the [DoMINO paper](https://arxiv.org/abs/2501.13350), NVIDIA's own
     docs) trains on **static geometry variants** (1,000 different car shapes) at **steady-state**.
     The closest real precedent to this project's actual problem (an immersed-boundary body under
     **prescribed** kinematics — same one-way coupling this project already uses) is
     [Neural Operators for Immersed-Boundary Soft Swimmers Locomotion](https://arxiv.org/html/2608.07722),
     which uses a **grid-based Fourier Neural Operator**, not a point-cloud DoMINO-style model, is
     trained on IBAMR (not IAMReX) output, and explicitly does **not** generalize to unseen
     geometries/gaits/actuation patterns (only to held-out Reynolds numbers). This is a real data
     point against the "DoMINO's point-cloud architecture handles moving geometry naturally"
     assumption in `ml-surrogate-notes.md`'s Moving Boundary Handling section — the
     evidence arm C's hover-data result should be read against.
   - **Out of scope for this roadmap, not just unresolved:** true elastic, two-way fluid-structure
     interaction (a body whose deformation is *computed from* fluid loads rather than prescribed —
     e.g. a jellyfish) is a **different problem class** from anything F1–F6 currently plan. Published
     work on it ([an ALE-consistent graph-neural-operator + LSTM coupling](https://arxiv.org/abs/2605.00937))
     is early-stage academic proof-of-concept validated on one simple benchmark (a vibrating beam in
     a cylinder wake), not a swimmer. More fundamentally, IAMReX itself is a "particle-resolved"
     solver via **multidirect-forcing immersed boundary** for rigid/prescribed-motion bodies — no
     evidence found of an elastic-structure solver coupled to the fluid. The soft-swimmer/jellyfish
     literature that does handle real elastic deformation uses **IBAMR**, a different code with
     flexible-structure support. A genuine two-way-coupled elastic body would need either a
     substantial IAMReX extension or a different solver entirely — a CFD-solver-level gap, not
     something F3's architecture choice can work around. Not planned; noted here so it isn't silently
     assumed in scope later. A stepwise plan for a deformable wing (prescribed deformation first) is
     in [`future-work.md`](../future-work.md) §5 (#221).
2. **Storage/subsampling policy** (CC-F3) — no answer until F1 runs; do not pre-commit a `plot_int`
   value in F2/F3 design docs before F1's measurement exists.
3. **Does F5's latent-dynamics training need the pilot corpus (F1) or the full corpus (F4)?** —
   likely pilot-scale is enough to validate the training loop, full corpus needed for a trustworthy
   evidence figure (F6) — mirrors Track B's own coarse-grid-first, fine-grid-second sequencing.
   Confirm once F1 lands.
4. **What is the corpus's own CFD force uncertainty?** — F3's hover gate is defined against it
   and it must be measured on this corpus, not assumed (T3c GCI_fine was CF_normal 3.7% but
   CF_chord 27.6%). **Partly answered 2026-11-18 (exploration; F3a records stand-in yardsticks,
   see the [fine README bench section](../../examples/prelim_sweep_fine/README.md#comparison-bench-f3a);
   the corpus's own CFD uncertainty is still to be measured after regeneration):** the
   grid band still comes from one config and mixes grid and timestep refinement (T3c, `examples/flapping_wing/RESULTS.md`); the
   beat-to-beat difference of the 2-beat corpus is mostly start-up transient (E0: 5–17% of peak,
   median over configs, fine grid); the settled-beat difference is 0.8–5.0% of peak (E0b, coarse,
   two configs).
5. **Does `Mesh_Reduced` scale from 1,699 2-D nodes to ~8.4 M 3-D cells?** — **Not in stock
   form on the A5000 (E6, 2026-11-17):** ~0.6 MiB of GPU memory per node, 18k nodes at batch 1,
   147k out of memory. Still the first question for Harpreet Sethi: whether it has been run at
   10⁶–10⁷ nodes, and whether a 3-D convolutional autoencoder on the wing-frame box is the better
   learned comparator.
6. **How are commanded-change runs produced?** — unverified whether IAMReX can switch prescribed
   kinematics mid-run. One plausible route is restarting from a checkpoint with an edited deck (the
   corpus already writes checkpoints); the switch must also be smooth enough not to inject a
   wing-velocity discontinuity. F3's proposal settles this before any cluster submission.
7. **How long must corpus runs be?** — 2 beats today; E0b (coarse, two configs) needs 4 beats at
   45° pitch and 5 at 30° to settle within 1% of peak. #192's 8-beat runs, on both grids,
   ended in `stop` (no regeneration); the domain study (#204,
   [`examples/settling_check_domain/`](../../examples/settling_check_domain/README.md)) decides
   whether one follows.

## Out of scope (still deferred)

RL-in-the-loop (MJX-Warp PPO), multi-agent swarm scenes, multi-GPU scaling, the full LHS production
corpus. These remain genuinely H100-award-scale (RL training throughput, not the surrogate
architecture itself) — this roadmap trains and evaluates the Stage-2 surrogate, it does not put it
in an RL loop.
