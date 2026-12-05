# Force-surrogate kinematic sweep (`prelim_sweep`)

A reproducible corpus of **27 IAMReX input decks** over the preliminary kinematic
grid, generated for the Track B force-only surrogate (see
[`docs/force_surrogate/roadmap.md`](../../docs/force_surrogate/roadmap.md), row #2). These decks are
the input side of the eventual predicted-vs-CFD evidence figure; the
[Argo sweep workflow](../../cluster/argo/README.md) runs them on the cluster, PR4 extracts forces,
PR5 trains, PR6 plots.

**Force-only (CC-6):** every deck sets `amr.plot_int = -1` — no field plotfiles (forces come from
the IB-particle CSV), which sidesteps the velocity-field-in-plotfiles issue entirely.

## What's here

| File | Contents |
|---|---|
| `inputs/inputs.3d.s{φ₀}_f{f*×100}_p{α₀}` | 27 decks, one per grid point (e.g. `inputs.3d.s35_f085_p30`). |
| `sweep_manifest.json` | Deterministic config description: per-config kinematics, `nu_star`, `reynolds`, `max_step`/`stop_time`, `plot_int`, train/holdout `split`; plus grid levels and the holdout seed. |
| `sweep_manifest.units.json` | Units of the measured columns (dimensionless / deg). |
| `sweep_provenance.json` | git commit, base-inputs SHA256, and the caller-supplied timestamp (kept **separate** from the manifest so the non-reproducible git SHA cannot defeat byte-identity). |
| `generate_sweep.py` | Thin driver; all logic lives in `mosquito_cfd.force_surrogate.sweep`. |

## The grid

The levels are the `PRELIM_GRID_*` constants in
[`force_surrogate/constants.py`](../../src/mosquito_cfd/force_surrogate/constants.py); per-config
Reynolds numbers are in `sweep_manifest.json` — they are not re-tabulated here to avoid drift.
Summary: stroke half-amplitude φ₀ ∈ {35, 45, 55}°, dimensionless frequency f\* ∈ {0.85, 1.0, 1.15},
pitch half-amplitude α₀ ∈ {30, 45, 60}° → 27 configs.

> **Note on the kinematics.** These levels are the project's own choices; they are not measured
> mosquito kinematics. What they are, and what has been measured, is in the roadmap's
> [Sweep design](../../docs/force_surrogate/roadmap.md#sweep-design) section.
> Real *Anopheles coluzzii* values, and how this grid's Re and reduced frequency compare with
> them, are in [`docs/mosquito-flight-scale.md`](../../docs/mosquito-flight-scale.md).

## Reynolds policy (CC-7: ν\* held fixed)

Viscosity `ns.vel_visc_coef = ν* = 0.115` is **held fixed** across all 27 configs, so the Reynolds
number (≈ 43–90) varies as a deterministic function of the swept φ₀ and f\*. This keeps the
(φ₀, f\*, α₀) → force map well-posed (Re is a function of the inputs, not a hidden variable) and keeps
every deck differing from the validated base in only the swept/derived keys. Per-config Re is
recorded in the manifest. (See `design.md` D1 of the `add-force-surrogate-sweep-config` change.)

## Run duration

Each deck covers **2 whole wingbeats**: `stop_time = 2 / f*`, `max_step = round(stop_time / 5e-4)`
(the validated `dt`). So low-frequency configs run longer in steps, guaranteeing whole periodic
cycles for force extraction — **at this corpus's 64³ grid resolution**, where `ns.fixed_dt` binds
and `ns.cfl` never limits the realized timestep (the domain's CFL headroom is ~4× the validated
`dt` here). This guarantee is conditional on that, not structural: at the fine corpus's 256³
resolution, `ns.cfl` can reduce the realized timestep below `ns.fixed_dt`, so the same `max_step`
formula does not guarantee whole cycles there — see `examples/prelim_sweep_fine/README.md` and
issue #92.

## Held-out configs (CC-4)

6 configs (seeded, drawn from grid **non-corners** so the figure measures interpolation) are labelled
`split = "holdout"` in the manifest. The label only excludes them from *training* — all 27 are still
generated and run, since the held-out set is the CFD ground truth.

## Regenerating

```bash
uv run python examples/prelim_sweep/generate_sweep.py --timestamp <iso-8601>   # run from the repo root
```

`--timestamp` is required (a real regeneration must supply a fresh, caller-chosen value --
fix-force-surrogate-sweep-hinge; there is no default). Given the same seed and timestamp,
regeneration is **byte-identical**; the test `test_committed_sweep_matches_regeneration` enforces
this against the seed/timestamp recorded in the committed `sweep_provenance.json`. Re-running into
an existing directory prunes any stale decks first, so a shrunk config set never leaves orphans.

> **Naming resolution.** Deck file names (`inputs.3d.s{φ₀}_f{f*×100}_p{α₀}`) encode **whole-degree**
> stroke/pitch and **0.01-resolution** f\*. Configs finer than that (e.g. φ₀=42.5° or f\*=1.005) would
> collide on the same name; the generator detects this and raises before writing, rather than
> silently overwriting a deck. Widening the grid to sub-degree resolution requires changing the
> naming scheme.

## Running the sweep on the cluster

Both paths write each run's IB-particle force CSV to `runs/<name>/IB_Particle_1.csv` — exactly the
per-config layout `scripts/extract_forces.py --input-dir runs/` consumes (no glue) — plus a portable
per-run `run_metadata.json` pinned to the container **digest**. The raw `runs/` tree is **not**
committed (`.gitignore`d); the committed corpus + provenance land via `dataset.parquet` (below).

### Production: Argo workflow

The corpus is produced cluster-side by **[Argo Workflows](../../cluster/argo/README.md)** — one A40
pod per config whose main process is `mpirun`, with built-in retries and no laptop/VPN dependency.
This is the production path; see [`cluster/argo/README.md`](../../cluster/argo/README.md) for the
submit/monitor flow and the post-merge digest-pin preconditions.

### Local/dev fallback (`scripts/run_sweep.py`)

`scripts/run_sweep.py` (library `mosquito_cfd.force_surrogate.runner`) is a **local/dev fallback**,
not the production path: it drives each config from the laptop via `runai workspace exec` into one
long-lived A40 workspace. That exec stream blocks for ~10 min/config and **drops intermittently** —
on the first full run it dropped after config 2 and left an orphaned `amr3d` holding 34 GB of the
A40, so configs 3–27 crashed on a busy GPU (**1 of 27** completed). Use it only for a one-off
single config or when you have no Argo access; for the full corpus, use the Argo workflow above. It
resumes a partial corpus (skips configs whose CSV already passes the completion check).

#### 1. Stage `wing.vertex` at the mount root

`prelim_sweep` ships none, and the decks reference it relatively
(`particle_inputs.geometry_file = wing.vertex`; `radius = 1.5` is already in every deck). Use the
validated **dimensionless** wing:

```bash
# either reuse the validated file …
cp examples/flapping_wing/wing.vertex Z:/users/eberrigan/mosquito-cfd/examples/prelim_sweep/wing.vertex
# … or regenerate it (must be dimensionless: span 3, chord 1)
uv run generate-wing-planform --span 3.0 --chord 1.0 --spacing 0.05 \
    --output Z:/users/eberrigan/mosquito-cfd/examples/prelim_sweep/wing.vertex
```

#### 2. Submit one long-lived A40 workspace

Mount the **`prelim_sweep`** dir at `/workspace` (`,readwrite` is mandatory) and keep the container
alive with `sleep infinity` so the driver can exec into it 27 times:

```bash
wsl -e bash -c "export KUBECONFIG=~/.kube/kubeconfig-runai-talmo-lab.yaml && \
  /home/elizabeth/.runai/bin/runai workspace submit force-sweep \
    -p talmo-lab \
    --image ghcr.io/talmolab/mosquito-cfd:fp64 \
    --image-pull-policy Always \
    --gpu-devices-request 1 \
    --preemptible \
    --host-path path=/hpi/hpi_dev/users/eberrigan/mosquito-cfd/examples/prelim_sweep,mount=/workspace,readwrite \
    -- bash -c 'sleep infinity'"
```

The mount maps the **same** directory three ways — keep them consistent with step 3 (the canonical
copy of this mapping lives in
[`openspec/runai-dev-workflow.md`](../../openspec/runai-dev-workflow.md#workspace-mount-mapping)):

| View | Path |
|---|---|
| Windows host (`--output-root`/`wing.vertex` staging) | `Z:\users\eberrigan\mosquito-cfd\examples\prelim_sweep\` |
| Cluster NFS (`--host-path path=`) | `/hpi/hpi_dev/users/eberrigan/mosquito-cfd/examples/prelim_sweep/` |
| Inside container (`--container-workspace`, default) | `/workspace/` |

#### 3. Run the driver (loops `runai workspace exec`)

Get the pinned digest from the `docker.yml` build run's job summary ("FP64 image digest"), then run
the driver with `--workspace` = the name you submitted and `--output-root` = the **host** view of
`runs/` (same dir the container sees as `/workspace/runs`):

```bash
uv run python scripts/run_sweep.py \
    --manifest examples/prelim_sweep/sweep_manifest.json \
    --output-root Z:/users/eberrigan/mosquito-cfd/examples/prelim_sweep/runs \
    --workspace force-sweep \
    --docker-digest ghcr.io/talmolab/mosquito-cfd@sha256:<64hex> \
    --timestamp <iso-8601>
```

The driver wraps each launch with the RunAI/WSL/`KUBECONFIG` invocation (overridable via
`--kubeconfig`/`--runai-binary`); see
[`openspec/runai-dev-workflow.md`](../../openspec/runai-dev-workflow.md) for the underlying cluster
workflow and `runai` CLI details. A re-run resumes (skips already-complete configs); the driver
exits non-zero if any config failed. When the corpus is done, free the GPU with
`runai workspace delete force-sweep`.

Each launched config writes the solver's captured stdout/stderr to `runs/<name>/run.log` (referenced
from `run_metadata.json`), so a failed or anomalous config is debuggable from its own output — `tail`
it between configs to watch progress or diagnose a failure.

> **Force-CSV name.** `IB_Particle_1.csv` (PR4's contract) is **verified against the real IAMReX
> output** of the A40 corpus — the committed `dataset.parquet` was extracted from
> `runs/<name>/IB_Particle_1.csv`. The `--csv-name` flag stays overridable should a future run write
> forces under a different name.

## Dataset (`dataset.parquet`)

PR4's extractor (`scripts/extract_forces.py`, library `mosquito_cfd.force_surrogate.dataset`)
turns each config's IB-particle force CSV into a tidy table — **one row per (config, timestep)** —
of kinematics + phase + normalized force/moment coefficients + raw forces/moments, joined to this
sweep's `reynolds` and train/holdout `split`. The raw `Mx/My/Mz` and the derived `CF_m*` differ in
**moment reference point** (solver particle origin vs the deck's declared hinge); see
[`docs/coordinate-convention.md`](../../docs/coordinate-convention.md#moments). Raw and derived also
differ in **sign**: the coefficients `CF_x..CF_mz` are the IB force and moment **on the wing**, while
the raw `Fx..Mz` keep the solver's `ib_force`/`ib_moment`, which act on the fluid; see
[force and moment sign](../../docs/coordinate-convention.md#force-and-moment-sign). Forces come from the IB-particle CSV **only**
(`amr.plot_int = -1`, CC-6); no plotfiles.
The decks' domain and boundary conditions are in the [boundary model](../../docs/coordinate-convention.md#boundary-model).

| File | Status | Contents |
|---|---|---|
| `dataset.units.json` | **committed** | The column→unit contract (the schema sidecar). Pure metadata — no force values — so a consumer (PR5) has a `read_units_sidecar`-validatable contract to develop against. |
| `dataset.parquet` | **committed** | The data — the 27-config corpus extracted to one row per (config, timestep). PR4 deliberately deferred this until a real corpus existed (committing the synthetic test fixture, with a required `sha256:` digest in `run_metadata.json`, would have misrepresented synthetic numbers as real CFD output with false provenance); it landed once the cluster Argo sweep (PR #16) produced all 27 runs. |
| `run_metadata.json` | **committed** | Provenance for the dataset build (pinned `:fp64` container digest of the CFD image, caller timestamp, local build host / git SHA, manifest input hash, any `dropped_configs`). Each CFD run's own A40 provenance lives in its `runs/<name>/run_metadata.json` (not committed — the `runs/` tree is gitignored). |

The **normative column schema** is the `force-surrogate` spec's *"Columns are the documented
schema"* scenario; the units are in the committed `dataset.units.json` — neither is re-listed here
to avoid drift.

**Phase and cycle selection (read before training).** Every timestep is kept and tagged:

- `phase = (time · f*) mod 1 ∈ [0, 1)` — fraction through the current wingbeat.
- `wingbeat = floor(time · f*)` — integer cycle index; **`0` is the startup transient**.

The extractor does **not** drop the startup beat. **Filter to the converged last beat yourself**
— with the current 2-wingbeat corpus that is `wingbeat ≥ 1`. (Keeping all rows avoids the silent
masking trap; the consumer decides the window explicitly.)

`phase`/`wingbeat` are deterministic functions of the `time` value **as written in the CSV**. A
single timestep that lands exactly on a beat boundary (`time · f* = k`) can fall on either side by
one step depending on how the solver records `time` (e.g. accumulated solver time may sit one ULP
below `k`). This affects at most one boundary row and is immaterial to converged-beat filtering, but
do not assume beat boundaries align to an exact `phase = 0.0` row.

### Regenerating

```bash
uv run python scripts/extract_forces.py \
    --manifest examples/prelim_sweep/sweep_manifest.json \
    --input-dir <runs-dir> \
    --docker-digest ghcr.io/talmolab/mosquito-cfd@sha256:<64hex> \
    --timestamp <iso-8601> \
    --out examples/prelim_sweep/dataset.parquet \
    --units examples/prelim_sweep/dataset.units.json \
    --metadata examples/prelim_sweep/run_metadata.json
```

## Surrogate (`metrics.json`, predictions, checkpoint)

PR5's trainer (`scripts/train_surrogate.py`, library `mosquito_cfd.force_surrogate.train`) learns
the **kinematics(+phase) → force-coefficient** map from `dataset.parquet` with a **PhysicsNeMo**
regressor ([architecture](../prelim_sweep_fine/README.md#model-architecture)) and evaluates it on the **held-out configurations** (CC-4). Inputs are the three swept
kinematic knobs + a cyclic `(sin, cos)(2π·phase)` encoding (Reynolds excluded — derivable under the
ν\*-fixed policy); targets are all six `CF_*` coefficients; only the converged beat (`wingbeat ≥ 1`)
is used. Force-coefficients only — no field/plotfile reading, DoMINO, or RL (CC-6).

The four artifacts live under **`surrogate/`** (a subdirectory so the surrogate's `run_metadata.json`
does not collide with the dataset build's `run_metadata.json` one level up):

| File | Status | Contents |
|---|---|---|
| `surrogate/metrics.json` | **committed** | Per-target / aggregate / per-config RMSE/MAE/R² on the 6 holdout configs + skill over the phase-only baseline (`phase_baseline_skill`) + per-seed statistics and their ranges over seeds 1234–1238 (`seed_sweep`) + an inference latency/throughput block + a reproducibility block. |
| `surrogate/holdout_predictions.parquet` | **committed** | Per holdout (config, timestep): `CF_*_true`/`CF_*_pred` — the versioned input to the PR6 figure. |
| `surrogate/surrogate.pt` | **committed** | The trained checkpoint (state dict + the train-fit standardizer stats). Binary (`*.pt` pinned in `.gitattributes`). |
| `surrogate/run_metadata.json` | **committed** | Provenance: the dataset corpus's pinned `:fp64` digest, git SHA, host/GPU, seeds, resolved `torch`/`physicsnemo` versions. |

Training runs made after #130 also record `python`, `numpy`, `pandas` and `pyarrow` under
`library_versions`. The committed surrogate records (here and in the fine corpus) predate those
entries; for them, `uv.lock` at the recorded commit is the record of the Python environment.
Runs made after #199 also record `model_architecture`, the network's full constructor call; the
committed records predate it and name `physicsnemo` 2.1.1, whose defaults are the pinned
architecture.

The **normative schemas** for `metrics.json` and the predictions table are the `force-surrogate`
spec scenarios *"metrics.json carries per-target, aggregate, per-config, and inference keys"*,
*"config_resolved block is present per target"*, and *"Predictions parquet schema"*, plus the
requirements *"Phase-only baseline skill in metrics.json"* and *"Multi-seed sweep reported by the
trainer"* — none is re-listed here to avoid drift.

> **Read skill over the phase-only baseline, not just the aggregate R² (CC-4).** The pointwise
> aggregate R² (~0.999) is **≥99% the within-beat force waveform** — a smooth periodic shape shared
> by every config — so it overstates the kinematics→force-*map* skill. `metrics.json` reports, per
> target, `phase_baseline_skill` (how much the surrogate beats the mean training waveform) and
> `seed_sweep` (its range over five seeds); it also keeps `config_resolved.config_mean_r2` (R² on
> the per-config **cycle-mean**, strongly seed-dependent for some targets at six holdout
> configurations) and `within_config_variance_fraction` (how waveform-driven the aggregate is). The
> PR6 figure reports skill, not the aggregate — see the honest-reading section.

**Training is local — the RTX A5000 (24 GB, FP32/TF32) via WSL2 + `uv`, *not* RunAI.** The GPU
deps are an opt-in group. Inside WSL2, from the worktree root:

```bash
export UV_PROJECT_ENVIRONMENT="$HOME/.venvs/mosquito-cfd-train"  # ext4; never the Windows .venv
uv sync --frozen --group train   # installs PhysicsNeMo + CUDA torch + wandb (Linux/WSL2 only)
uv run --frozen --group train python scripts/train_surrogate.py \
    --dataset examples/prelim_sweep/dataset.parquet \
    --out-dir examples/prelim_sweep/surrogate \
    --docker-digest "$(python -c 'import json,sys;print(json.load(open("examples/prelim_sweep/run_metadata.json"))["docker_image"])')" \
    --timestamp <iso-8601> \
    --seed 1234 --sweep-seeds 1235 1236 1237 1238 \
    --device cuda --wandb online        # --wandb defaults to "disabled" (CI/rerun-safe)
```

`--seed` is the committed model; `--sweep-seeds` (default: the four seeds after `--seed`) are
trained in the same run for `metrics.json`'s `seed_sweep` only, after the primary seed, and leave
the primary seed's checkpoint, predictions and timing unchanged. Train into a scratch `--out-dir`
outside the repository, check it, then copy the four files into `surrogate/`: nothing is written
until the last seed finishes, but a failure during the writes themselves can leave a partial set. `--wandb online` logs the run to Weights & Biases; the default `disabled` is a
no-op (no login needed) and `metrics.json` is always written from local state regardless of wandb.

Pass `--group train` on **every** `uv run` (a bare `uv run` re-syncs the default groups and can
remove torch). Do not export `GIT_DIR`/`GIT_WORK_TREE`: `run_metadata.json`'s git capture already
resolves a Windows worktree from WSL (#78), and an export records the wrong commit. Leave
`CUBLAS_WORKSPACE_CONFIG` unset, as the committed runs did. Train from a clean, committed tree so
the record says `dirty: false`: an untracked, non-ignored file also makes the tree dirty (#187).
`wandb/`, which `--wandb online` writes in the working directory, is gitignored, so it does not.

**Reproducibility (honest scope).** Seeds + `torch.use_deterministic_algorithms` are set. The
**torch-free CPU helper chain** (features/split/standardizer/metrics) is **bitwise-reproducible**
and CI-tested. The GPU run is not *guaranteed* bitwise (`warn_only` determinism, no
`CUBLAS_WORKSPACE_CONFIG`), so `metrics.json` records `reproducibility.bitwise == "cpu_only"`; on the
training A5000, three runs at seed 1234 on identical data were nonetheless observed to be
bitwise-identical (only the wall-clock `inference` timing differed), and the five-seed retrain that
added `seed_sweep` (on the pre-#109 model, #128) reproduced the committed checkpoint and predictions byte-for-byte and every
seed's config-resolved R² in `surrogate/seed_variation.json` exactly. The model trains in **FP32** (the A5000 path); the
predictions are FP32 and `metrics.json` values are computed in float64 on the inverse-transformed
predictions (the float32→float64 round-off is ≪ the reported RMSE).

**Tests.** CPU-tier tests are cluster-free and gate CI. The GPU tier (PhysicsNeMo construction, a
seeded loss-decrease, and the full train→predict→`metrics.json` round-trip) is marked
`@pytest.mark.gpu`, auto-skipped when CUDA/PhysicsNeMo are unavailable, and run on the A5000 with:

```bash
uv run pytest -m gpu        # operator-only; CI runs `-m "not gpu"`
```

## Figure (`figures/`)

PR6's generator (`scripts/make_evidence_figure.py`, library
`mosquito_cfd.force_surrogate.evidence_figure`) reads the committed `surrogate/` artifacts and
produces the Track B *Evidence-of-Readiness* figure: predicted-vs-CFD scatter for **CF_x / CF_z /
CF_my** on the held-out configurations (points colored by config with a shared legend), and an honest
caption + batched-throughput speedup annotation. A translational **Sane–Dickinson** quasi-steady model
is computed as a reference number (overshoot factor) but **not** overlaid — see the honest-reading note.
Force-only (CC-6): the only inputs are the committed predictions parquet + `metrics.json` — no
plotfiles, cluster, or GPU.

See [`figures/README.md`](figures/README.md) for the full file table (including the cluster-free
wing-phase hinge-geometry diagnostic) and regeneration commands. The coarse-vs-fine comparison
figures, which read both corpora's surrogates, are described in the fine README's
[Comparison figures](../prelim_sweep_fine/README.md#comparison-figures).

| File | Status | Contents |
|---|---|---|
| `figures/evidence_figure.png` | **committed** | The ≥200-dpi figure (3 predicted-vs-CFD panels, points colored by held-out config with a shared legend, + caption). A snapshot artifact — review it visually, not by byte-diff; its numbers are auditable from the sidecar below. |
| `figures/evidence_figure_metrics.json` | **committed** | Every number on the figure: per-axis surrogate RMSE, the plotted seed and seed count, per-target skill with its seed range, pointwise and phase-only-baseline R², the skill floor, the `quasi_steady_reference` block (overshoot factor + CF_z RMSE), the per-config rows-per-wingbeat, and the full speedup decomposition (throughput + latency factors, batch size, parallelism factor). |
| `figures/run_metadata.json` | **committed** | Provenance: the pinned `:fp64` container **digest**, the caller-supplied timestamp, git SHA / host, and the SHA256 of **both** consumed inputs (predictions parquet + `metrics.json`) under `inputs`. |

The figure's metric *numbers* are **not** re-tabulated here (read `evidence_figure_metrics.json` /
`surrogate/metrics.json`) — only the interpretation below.

### Honest reading of the figure (CC-4)

The on-figure caption is deliberately **compact** (headline + a terse Caveats line + a terse
quasi-steady-reference line + a pointer here); the full discussion lives here so the figure stays
legible without losing any disclosure:

- **Pipeline readiness, not validated aerodynamics.** The corpus is a **coarse 64×32×64** grid. The
  figure proves the data→surrogate→inference pipeline runs end-to-end on local hardware and that the
  PhysicsNeMo stack is usable — it is **not** a validated-aerodynamics claim. This is the deliberately
  reduced "easy" surrogate (roadmap Vision / §9), not the funded DoMINO/latent-dynamics surrogate.
- **What the figure reports: skill over a phase-only baseline.** The pointwise aggregate R²≈0.999
  is ≥99% the shared within-beat **phase waveform** and overstates the kinematics→force-*map* skill.
  Each panel therefore leads with **skill = 1 − MSE/MSE₀**, where MSE₀ is the holdout error of a
  **phase-only baseline**: the mean training waveform (each of the 21 training configurations'
  converged-beat waveform, interpolated periodically in phase, averaged with equal weight per
  configuration). The baseline knows the phase but ignores stroke amplitude, frequency and pitch,
  so skill measures what the surrogate gains from the kinematics: 0 is no better than the baseline,
  1 is perfect, below 0 is worse. It is pooled over every holdout row, so it also credits predicting
  how the waveform's amplitude and shape change with the kinematics, not only the cycle-mean force.
  The baseline alone already scores a high pointwise R² (last column), which is how much of the
  pointwise R² the shared waveform explains. From `surrogate/metrics.json` (`phase_baseline_skill`,
  `seed_sweep`; the five seeds are 1234–1238, trained in one run, and only seed 1234 is committed as
  a model):

  | target | skill, seed 1234 | skill, 5 seeds | phase-only baseline R² |
  |---|---|---|---|
  | `CF_x` | 0.988 | 0.986 to 0.994 | 0.955 |
  | `CF_y` | 0.975 | 0.972 to 0.983 | 0.973 |
  | `CF_z` | 0.981 | 0.981 to 0.989 | 0.897 |
  | `CF_mx` | 0.979 | 0.978 to 0.988 | 0.913 |
  | `CF_my` | 0.973 | 0.973 to 0.988 | 0.944 |
  | `CF_mz` | 0.992 | 0.985 to 0.993 | 0.961 |

  Every target beats the phase-only baseline at every seed. Five seeds give the spread observed,
  not a confidence interval.
- **Why config-resolved (cycle-mean) R² left the figure.** Earlier versions of the figure reported
  the per-axis **config-resolved** R² instead: R² on the per-config cycle-mean, the phase-removed
  config-to-config skill. With six holdout configurations whose cycle-means barely differ for most
  targets, it divides by a near-zero spread and swings with the training seed. It stays in
  `metrics.json` (`config_resolved`); the plotted seed's config-resolved R² is CF_x ≈−6.70,
  CF_z ≈0.99 and CF_my ≈−0.14 for the panel targets, and CF_mx ≈0.98 and CF_mz ≈−0.96 off them.
  Retraining with the same code at seeds 1234–1238 gives these config-resolved R² ranges on the
  current data and on its two earlier versions (per-seed values, commits and environment in
  [`surrogate/seed_variation.json`](surrogate/seed_variation.json)):

  | target | on-wing (current), 5 seeds | before #109 (on-fluid sign), 5 seeds | before #108 (particle-origin moments), 5 seeds |
  |---|---|---|---|
  | `CF_x` | −6.70 to 0.65 | −4.72 to 0.48 | −1.45 to 0.73 |
  | `CF_y` | 0.76 to 0.99 | 0.63 to 0.99 | 0.81 to 0.98 |
  | `CF_z` | 0.95 to 1.00 | 0.96 to 1.00 | 0.95 to 1.00 |
  | `CF_mx` | 0.95 to 0.99 | 0.96 to 1.00 | 0.97 to 1.00 |
  | `CF_my` | −0.14 to 0.95 | −1.96 to 0.93 | −0.46 to 0.81 |
  | `CF_mz` | −2.76 to 0.23 | −8.45 to 0.92 | −5.45 to 0.86 |

  On the current data `CF_z` and `CF_mx` are robust to the seed (spread ≤ 0.05), `CF_y` moderately
  so, and `CF_x`, `CF_my` and `CF_mz` not at all; the committed seed-1234 model is the lowest of the
  five draws for `CF_x` and `CF_my`. Since the runs are bitwise-reproducible at a fixed seed, the spread comes from the seed's
  initialisation and its choice of the three validation configurations, not GPU noise. Only for `CF_z` and `CF_mx` does this record support saying the surrogate resolves
  the per-config average force.

  **Reading the columns.** The pre-registered #109 gate compared **skill**, not config-resolved R²:
  each target's on-wing 5-seed skill range intersects its range before #109
  (`tests/test_wing_force_sign_retrain_gate.py`). The config-resolved R² columns are reported, not
  gated. The on-wing data differ from the before-#109 data only in the sign of all six targets.
  Training at a seed on the negated targets gives exactly the negation of what training at that
  seed on the old targets gives when the output layer's initial weights are negated (its bias
  starts at zero). This was checked bitwise for the trainer's own code path on a small CPU problem
  (G0), and on the production problem: retraining the before-#109 data at seed 1234 on the A5000
  with the output-layer initial weights negated reproduced the committed on-wing predictions,
  negated, bit for bit, on both corpora. Negating those initial weights is an equally likely
  draw, so each on-wing seed is paired with its before-#109 counterpart (the same hidden-layer
  initialisation and validation carve), not independent of it; at n=5 their per-seed values show
  no consistent correlation.

  **Before #108.** Between the before-#109 (hinge-referenced) and before-#108 (particle-origin)
  columns, under a pre-registered, deliberately conservative rule — a target counts as moved only
  if its two 5-seed ranges are disjoint — no shift is detected. Five seeds a side cannot rule out
  shifts as large as the seed spread, though, and the lower tails of `CF_x`, `CF_my` and `CF_mz`
  are lower in the before-#109 column. Only `CF_mx`/`CF_mz` targets differ between those two
  datasets; `CF_x`, `CF_y`, `CF_z` and `CF_my` are byte-identical, so any change in
  *their* skill comes from training all six jointly in one shared-trunk network, not from the
  moment re-referencing itself.

  The concrete tell that the pointwise aggregate is inflated: `CF_x`'s config-resolved R² is
  **negative** (worse than predicting the per-config mean) for two of the five seeds, the committed
  seed 1234 among them, even though
  its pointwise scatter looks visually perfect — the config-to-config error is masked by the shared
  waveform. (Earlier captions named whichever target's config-resolved R² was most negative, which
  moved from `CF_y` to `CF_mz` with the corrected hinge geometry, #71.)
- **Headline moment = the M_y component, not "pitch moment".** The three plotted axes (`CF_x`, `CF_z`,
  `CF_my`) are **fixed by design** (`PANEL_COEFFICIENTS`, D1), not re-derived per corpus. In the
  pre-fix corpus, `CF_my` happened to be the only moment with genuine config-to-config signal
  (≈56% between-config variance, the highest config-resolved R² among the three moments) — that
  empirical ranking has since changed: since the corrected hinge geometry (#71), and still with
  hinge-referenced moments (#108) and the on-wing sign (#109), `CF_mx` is the one moment whose
  config-resolved R² is robust across seeds (0.95 to 0.99; seed 1234: CF_mx ≈0.98), while `CF_my`
  ranges −0.14 to 0.95 (seed
  1234: CF_my ≈−0.14) and `CF_mz` −2.76 to 0.23 (seed 1234: CF_mz ≈−0.96). `CF_my`'s between-config
  variance fraction is a sliver (≈0.005%). The panel set itself does not change (`CF_mx`/`CF_mz`
  stay **omitted** from the
  plotted axes), but the caption discloses their skill and seed range rather than claiming they
  carry "no between-config signal." CF_my is named the **M_y component** rather than
  "pitch moment" because moments are **lab-frame** components about the hinge, not wing-frame
  (biomechanical) moments — see [`docs/coordinate-convention.md`](../../docs/coordinate-convention.md#moments).
  The wing-frame conversion (`R(t)ᵀM`) is deferred and not currently tracked.
- **The Sane–Dickinson quasi-steady model is a reference, not a plotted baseline.** It is an
  **uncalibrated, zero-parameter** translational quasi-steady model (Sane & Dickinson 2002;
  hovering-scoped; **symmetric-rotation** AoA; rotational + added-mass terms **omitted**; lift defined
  **stroke-plane-normal** while CFD CF_z is the **lab-z** force), computed through the single-source
  `compute_force_reference` helper (CC-3). **It is deliberately *not* drawn on the scatter.** At this
  coarse grid it overshoots the CFD lift ~1.3× in RMS, and on the 256×128×256 grid ~1.4× (each is
  `quasi_steady_reference.overshoot_factor` in that corpus's `figures/evidence_figure_metrics.json`).
  The ratio has changed with each corpus correction (#36, #71); its history is in the git log of
  `figures/evidence_figure_metrics.json`. The ratio stays above 1 on the fine grid. Why the
  uncalibrated model over-predicts the lift was not investigated here; the omitted terms would be
  expected to add lift, so they are unlikely to explain it. Its RMS error against the CFD lift
  (`quasi_steady_reference.baseline_rmse_cf_z`, 0.517) fell from 1.78 when the CFD coefficients
  took the on-wing sign (#109), because the two lifts now share a sign; the ratio is an RMS ratio
  and did not change. Pointwise its R² against the CFD lift is only about 0.05: it tracks the
  shape (correlation 0.72) but not the scale, so it remains a poor fit. An overlay would mostly **re-display the model's analytic loops, not surrogate
  skill over the analytic model** — a hollow comparison — so it is reported as a
  reference number only. A *fair* quantitative comparison would require scale-calibrating the QS model
  to the CFD, which makes it a fitted model and is out of scope here.
- **The >1,000× speedup is batched GPU throughput, honestly decomposed.** The headline
  (≈2.8×10⁶× = `inference.throughput_rows_per_s` ÷ the **sequential** coarse-grid A40 CFD timestep
  rate; the surrogate is timed on the local RTX A5000, the CFD ran on the cluster's A40s, so the two
  sides are on different GPUs) equals `latency_speedup × parallelism_factor` (~7,470× this run — measured independently from,
  and not identical to, the nominal batch size N=12,535, the whole holdout set evaluated in parallel;
  the surrogate is a pointwise map, a CFD time integration cannot be batched). The conservative
  **per-evaluation latency speedup is ~372×** and is reported as the like-for-like floor. It is a
  single wall-clock timing sample and a noisy one: bitwise-identical runs of the pre-#109 model
  measured ~257–470×, so read it as a few hundred ×, not a precise factor. The throughput and
  parallelism factors are likewise single samples. Both
  factors, the batch size, and the parallelism factor are in `evidence_figure_metrics.json`.

### Regenerating

```bash
uv run python scripts/make_evidence_figure.py \
    --predictions examples/prelim_sweep/surrogate/holdout_predictions.parquet \
    --metrics examples/prelim_sweep/surrogate/metrics.json \
    --out-dir examples/prelim_sweep/figures \
    --docker-digest ghcr.io/talmolab/mosquito-cfd@sha256:<64hex> \
    --timestamp <iso-8601>
```

After retraining this corpus's surrogate, also re-render the
[comparison figures](../prelim_sweep_fine/README.md#comparison-figures); their committed-figure
test fails until they are.
