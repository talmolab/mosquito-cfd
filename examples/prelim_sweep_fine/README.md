# Force-surrogate fine-grid kinematic sweep (`prelim_sweep_fine`)

The **256×128×256** counterpart of [`examples/prelim_sweep`](../prelim_sweep/README.md) (which
this file assumes as background — differences are called out, not re-derived). Same 27-config
preliminary kinematic grid (φ₀ ∈ {35,45,55}°, f\* ∈ {0.85,1.0,1.15}, α₀ ∈ {30,45,60}°),
same holdout split and Reynolds policy, but at fine grid resolution and with **field capture
enabled** — this corpus produces AMReX plotfiles, not just force CSVs.

The levels are the project's own choices, and φ₀ and α₀ are half-amplitudes
([Sweep design](../../docs/force_surrogate/roadmap.md#sweep-design)).
How this grid compares with real *Anopheles coluzzii* flight is in
[`docs/mosquito-flight-scale.md`](../../docs/mosquito-flight-scale.md).

## What's here

| File | Contents |
|---|---|
| `inputs/inputs.3d.s{φ₀}_f{f*×100}_p{α₀}` | 27 decks (same naming as the coarse corpus). |
| `sweep_manifest.json` / `sweep_manifest.units.json` | Per-config kinematics, `reynolds`, `max_step`/`stop_time`, `plot_int`, `init_iter`, **`cfl`**, train/holdout `split`. |
| `sweep_provenance.json` | git commit, base-inputs SHA256, `field_capture` policy, `timestep_policy` (this corpus's `ns.cfl`), `supersession_history` (superseded prior cluster runs — see below), and `cluster_run` (recorded post-run checks, e.g. CC-F1). |
| `run_metadata_<config>.json` | Per-config run-observed metadata (27 files) — see "Run-observed metadata" below. |
| `dataset.parquet` / `dataset.units.json` / `run_metadata.json` | The extracted force dataset and its build provenance — same schema and conventions as the coarse corpus's (see its README's "Dataset" section): the coefficients are the IB force and moment on the wing and the raw `Fx..Mz` act on the fluid ([force and moment sign](../../docs/coordinate-convention.md#force-and-moment-sign)). |
| `generate_full_corpus.py` | Thin driver over `mosquito_cfd.force_surrogate.sweep.generate_sweep()`. |
| `surrogate/` | The shipped force surrogate trained on this corpus (#110), with one phase harmonic (`--phase-harmonics 1`, the trainer's default): `surrogate.pt` (seed 1234), `holdout_predictions.parquet`, `metrics.json` (with `phase_baseline_skill` and the 5-seed `seed_sweep`), `run_metadata.json`. Same trainer, flags and file layout as the coarse corpus's `surrogate/`. |
| `figures/` | The evidence figure: `evidence_figure.png`, `evidence_figure_metrics.json` (every number on the figure), `run_metadata.json` (provenance, including the grid profile and the CFD cost per step). `figures/coarse_vs_fine/` holds the three coarse-vs-fine figures ([Comparison figures](#comparison-figures)). There is no separate `figures/README.md`; this file covers it. |
| `surrogate_h3/` | An alternative surrogate with three phase harmonics (`--phase-harmonics 3`), otherwise trained with the shipped settings; same four files as `surrogate/`. Not the shipped model ([Three-harmonic surrogate](#three-harmonic-surrogate-surrogate_h3)). |
| `figures_h3/` | The h3 model's evidence figure, from the same generator and `fine` profile; same three files as `figures/`. |
| `bench/` | The comparison bench (F3a): `results.parquet`, `splits.json`, `summary.json`, `bench_summary.png`, `run_metadata.json` ([Comparison bench](#comparison-bench-f3a)). `run_metadata.json`'s `mlp_hyperparameters` records the `hidden`, `num_layers`, `lr` and `phase_harmonics` passed to the trainer for each MLP entry; runs after #199 also record `mlp_architecture`, the shared [model architecture](#model-architecture) arguments (the committed record predates it and is read as the 2.1.1 defaults). The `mlp_h1` regression against `surrogate/` compares host, GPU driver, `torch` and `physicsnemo` only: the shipped run records neither the numpy version nor `CUBLAS_WORKSPACE_CONFIG`, and `surrogate_h3/` records numpy but not `CUBLAS_WORKSPACE_CONFIG` (the bench records numpy and that `CUBLAS_WORKSPACE_CONFIG` was unset). |

The surrogate and its figure are described in [Surrogate and evidence figure](#surrogate-and-evidence-figure)
below.

## Surrogate and evidence figure

The shipped surrogate is the `phase_harmonics = 1` model; the `h3` model in `surrogate_h3/` is an
alternative, trained on the same 2-beat corpus. The surrogate is the coarse corpus's, retrained
here with no functional change: the same trainer (`scripts/train_surrogate.py`), the same flags
(2000 epochs, primary seed 1234, sweep seeds 1235–1238, 3 validation configurations) and the same
holdout split; only the dataset differs. The trainer has since gained `--phase-harmonics`, whose
default of 1 is the behaviour this model was trained with. The network is described in
[Model architecture](#model-architecture). The
figure comes from the same generator with its `fine` grid profile. Background that is the same for
both corpora is in the coarse README's
[honest reading of the figure](../prelim_sweep/README.md#honest-reading-of-the-figure-cc-4) and is
not repeated here.

### Model architecture

Every force MLP here, the shipped surrogate, `surrogate_h3/` and the bench's MLP entries, is PhysicsNeMo's
`FullyConnected`: a plain multilayer perceptron, SiLU after each hidden layer, and a linear output
layer giving the six coefficients (standardised; the means and scales are in `surrogate.pt`). The trainer passes every constructor argument explicitly (#199):
the shape, plus the arguments below, held in `MLP_ARCHITECTURE` in
`src/mosquito_cfd/force_surrogate/train.py`. They equal the `nvidia-physicsnemo` 2.1.1 defaults, so
the models trained before they were pinned have the same architecture.

| Argument | Value |
|---|---|
| `activation_fn` | `"silu"` |
| `skip_connections` | `False` |
| `adaptive_activations` | `False` |
| `weight_norm` | `False` |
| `weight_fact` | `False` |

The shape differs by entry. Inputs are the three kinematic knobs plus a sine and cosine of the phase
per harmonic (3 + 2H); `mlp_h1` is the shipped model and `mlp_h3` is `surrogate_h3/`'s.

| Entry | Inputs | Hidden width | Hidden layers | Outputs |
|---|---|---|---|---|
| `mlp_h1` | 5 | 64 | 3 | 6 |
| `mlp_h3` | 9 | 64 | 3 | 6 |
| `mlp_w256d5` | 5 | 256 | 5 | 6 |
| `mlp_w256d5_h3` | 9 | 256 | 5 | 6 |

Training runs made after #199 record the full constructor call in `run_metadata.json`
(`model_architecture`; the bench records the shared arguments as `mlp_architecture`). The committed
records predate it and name `physicsnemo` 2.1.1, whose defaults these are.

### What the figure reports: skill over the phase-only baseline

Each panel leads with **skill = 1 − MSE/MSE₀**, where MSE₀ is the holdout error of the
**phase-only baseline**: the mean waveform of this corpus's 21 non-holdout configurations (the
`train` split, including the 3 the trainer sets aside for validation), which knows the phase but
ignores stroke amplitude, frequency and pitch. 0 is no better than the
baseline, 1 is perfect, below 0 is worse. Pooled over every holdout row, skill also credits
predicting how the waveform's amplitude and shape change with the kinematics, not only the
cycle-mean force. The baseline alone already scores a high pointwise R² (last column), which is how
much of the surrogate's pointwise R² the shared waveform explains. From `surrogate/metrics.json`
(the five seeds are trained in one run; only seed 1234 is committed as a model):

| target | skill, seed 1234 | skill, 5 seeds | phase-only baseline R² |
|---|---|---|---|
| `CF_x` | 0.992 | 0.988 to 0.995 | 0.933 |
| `CF_y` | 0.986 | 0.986 to 0.990 | 0.942 |
| `CF_z` | 0.986 | 0.980 to 0.989 | 0.907 |
| `CF_mx` | 0.980 | 0.980 to 0.991 | 0.925 |
| `CF_my` | 0.979 | 0.979 to 0.990 | 0.944 |
| `CF_mz` | 0.994 | 0.993 to 0.995 | 0.940 |

Every target beats the phase-only baseline at every seed. Five seeds give the spread observed, not
a confidence interval. The panels plot `CF_x`, `CF_z` and `CF_my`;
`CF_mx` and `CF_mz` are left off the panels by design (the panel set is fixed, not chosen per
corpus) and their skill is given in the table above and in the caption. Moments are **lab-frame**
components about the hinge, so `CF_my` is labelled the M_y component, not a wing-frame moment; the
wing-frame conversion is deferred, not currently tracked
([`docs/coordinate-convention.md`](../../docs/coordinate-convention.md#moments)).

### Config-resolved (cycle-mean) R², 5 seeds

R² over the six holdout configurations' cycle means, the phase-removed config-to-config measure. It
is off the figure for the reason given in the coarse README: for several targets it divides by a
near-zero spread of six cycle means and swings with the seed. It stays in `metrics.json`
(`config_resolved`, and `seed_sweep.range.<c>.config_mean_r2`):

| target | cycle-mean R², 5 seeds |
|---|---|
| `CF_x` | −2.86 to 0.77 |
| `CF_y` | 0.94 to 0.98 |
| `CF_z` | 0.98 to 1.00 |
| `CF_mx` | 0.95 to 1.00 |
| `CF_my` | −1.04 to 0.91 |
| `CF_mz` | −4.70 to 0.75 |

On this corpus `CF_y` and `CF_z` are robust to the seed (spread ≤ 0.05, the coarse README's
threshold), `CF_mx` nearly so (spread 0.052), and `CF_x`, `CF_my` and `CF_mz` are not. Only for
`CF_y` and `CF_z`, and with that caveat `CF_mx`, does the record support saying the surrogate
resolves the per-config average force.

### Coarse vs fine

The same 5-seed skill ranges for both corpora, each read from its own committed `metrics.json`:

| target | skill, 5 seeds, coarse | skill, 5 seeds, fine | ranges overlap |
|---|---|---|---|
| `CF_x` | 0.986 to 0.994 | 0.988 to 0.995 | yes |
| `CF_y` | 0.972 to 0.983 | 0.986 to 0.990 | no |
| `CF_z` | 0.981 to 0.989 | 0.980 to 0.989 | yes |
| `CF_mx` | 0.978 to 0.988 | 0.980 to 0.991 | yes |
| `CF_my` | 0.973 to 0.988 | 0.979 to 0.990 | yes |
| `CF_mz` | 0.985 to 0.993 | 0.993 to 0.995 | yes |

Both corpora use the same six holdout and the same three validation configurations. The rule was
fixed before the fine run, in the `add-fine-corpus-surrogate` OpenSpec change (design D5 and the
spec): a target counts as moved only if its two 5-seed ranges are disjoint (computed on the
unrounded values; touching ranges count as overlapping). Five of the six pairs overlap, so for
`CF_x`, `CF_z`, `CF_mx`, `CF_my` and `CF_mz`: no shift detected. The two `CF_y` ranges are
disjoint, so the rule allows the statement: `CF_y` skill is higher on fine across 5 seeds. On the before-#109 data, which differ from
these only in the sign of every target, the two `CF_y` ranges overlapped (coarse 0.974 to 0.984,
fine 0.980 to 0.994). Training at a seed on the negated targets is exactly the negation of
training at that seed on the old targets with the output layer's initial weights negated (checked
bitwise on CPU, and on the A5000 for the committed seed of both corpora; see the coarse README's
seed table), so the change from overlapping to disjoint comes from the initialisation draw alone:
here the rule fires on a seed artifact at n=5, and this `CF_y` difference is not robust to the
choice of seeds. Five seeds a side cannot rule out a difference as large as the seed spread. Each grid is scored against its own corpus's phase-only baseline, so a
difference would reflect the CFD data as well as the surrogate; this table is not a measurement of
the effect of grid resolution on its own.

The committed figure of these ranges, and two within-grid figures, are described under
[Comparison figures](#comparison-figures).

### Comparison figures

Three figures in [`figures/coarse_vs_fine/`](figures/coarse_vs_fine/) read both corpora's committed
surrogates (`surrogate/`):

- [`skill_ranges.png`](figures/coarse_vs_fine/skill_ranges.png) draws the table above, with each
  seed's skill as a marker. It is the only comparison between the grids, under the same rule and
  with the same caveats.
- [`error_histograms.png`](figures/coarse_vs_fine/error_histograms.png): within each grid, the
  error of seed 1234 beside the phase-only baseline's error on the same holdout rows, in units of
  that grid's baseline RMSE. Each panel gives the 5-seed skill range.
- [`cycle_mean_r2_diagnostic.png`](figures/coarse_vs_fine/cycle_mean_r2_diagnostic.png): why the
  cycle-mean R² above is ill-conditioned, for every seed. It shows the waveform RMS, the spread σ
  of the six true cycle means, and each seed's cycle-mean error ε = σ·√(1 − R²).

`error_histograms` and `cycle_mean_r2_diagnostic` each describe one grid at a time; neither compares
the grids.

Each figure's `_metrics.json` holds every plotted value, its caption and what was drawn. Its
`_run_metadata.json` records each input's repository-relative path and sha256, both corpora's CFD
image digests (`corpus_docker_images`), the library versions, the renderer's hashes
(`renderer_sources`) and the PNG's sha256 (`png_sha256`). Its `docker_image` is this corpus's CFD
digest, by convention: the figures were rendered natively on Windows, not in that container.
`git.commit` is the commit they were rendered from. It is a branch commit, so after the PR is
squash-merged it stays reachable through GitHub's `refs/pull/183/head`. Each figure is drawn under
matplotlib's `default` style, so a local `matplotlibrc` does not change it.

`tests/test_committed_comparison_figures.py` recomputes the sidecars from the committed inputs and
fails if any input, the renderer or a PNG changes. A corpus regeneration or a retrain therefore fails it on
purpose: retrain, then re-render all three figures into a scratch directory outside the repository
and copy them in. Rendering in place over the committed files would record `git.dirty: true`.

```bash
# from the repository root, on a clean committed tree
out="$(mktemp -d)"
digest="$(python -c 'import json;print(json.load(open("examples/prelim_sweep_fine/run_metadata.json"))["docker_image"])')"
ts="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
for fig in skill_ranges error_histograms cycle_mean_r2_diagnostic; do
  uv run --frozen --group viz python scripts/make_coarse_vs_fine_figures.py --figure "$fig" \
    --coarse-dir examples/prelim_sweep --fine-dir examples/prelim_sweep_fine \
    --out-dir "$out" --docker-digest "$digest" --timestamp "$ts"
done
cp "$out"/* examples/prelim_sweep_fine/figures/coarse_vs_fine/
```

The committed surrogate records predate the `python`, `numpy`, `pandas` and `pyarrow` entries in
`library_versions`; see the coarse README's
[Surrogate](../prelim_sweep/README.md#surrogate-metricsjson-predictions-checkpoint) section.

### Quasi-steady reference

The caption gives the ratio of an uncalibrated, translational-only Sane–Dickinson quasi-steady
model to the fine-grid CFD lift: ~1.4× in RMS (`quasi_steady_reference.overshoot_factor` in
`figures/evidence_figure_metrics.json`). The model omits rotational, added-mass and LEV lift, uses a
symmetric-rotation angle of attack, and defines lift stroke-plane-normal while the CFD `CF_z` is the
lab-z force, so it is reported as a reference number and not overlaid on the figure. The ratio is
above 1 even though the omitted terms would be expected to add lift, so they are unlikely to explain the gap; why
the uncalibrated model over-predicts this grid's lift was not investigated here. The model itself is
described in the coarse README.

### Validation status of the fine CFD

The caption says the figure shows agreement with CFD, not with experiment. The surrogate is scored
against this corpus's CFD; nothing here compares the CFD with measured forces. What has been checked
about the fine-grid CFD, all in [`examples/flapping_wing/RESULTS.md`](../flapping_wing/RESULTS.md):

- **Grid convergence was checked at one wing motion, outside this sweep:** the φ₀ = 70°
  validation stroke (this sweep's stroke half-amplitudes are 35–55°), on the A5000 at `dt` 2.5e-4 rather than this
  corpus's 5e-4, and on peak body-frame forces only. The three-grid study (T3c, PR #52) gives
  GCI_fine 3.7 % for `CF_normal` and 27.6 % for `CF_chord`. No moment and no lab-frame time series
  was grid-checked.
- **Comparison with a model, not a measurement** (T4): at that same point the `CF_normal` peak
  agrees in magnitude with van Veen's quasi-steady force model, within the graded tolerance. The
  `CF_chord` peak does not agree with the model's and is not explained by it. The numbers and
  the limits of that comparison are in the
  [T4 subsection](../flapping_wing/RESULTS.md#t4-per-component-decomposition--validated-against-van-veens-quasi-steady-model-normal-peak-magnitude).
- **This sweep's 27 runs** passed only the acceptance gate's internal checks (CFL, row counts, CC-F1,
  beat symmetry; see below), not a comparison with any reference.

### Speedup

The headline (≈8.4×10⁷×) is batched GPU throughput (`inference.throughput_rows_per_s`, the
surrogate timed on the local RTX A5000) divided by the **sequential** fine-grid CFD rate (run on the
cluster's A40s), so the two sides are on different GPUs. It equals the latency speedup times the
parallelism factor (~15,460× this run; the batch is the whole holdout set, N=12,535 rows, evaluated in parallel,
which a CFD time integration cannot do). The like-for-like per-evaluation latency speedup is
~5,434×. Both are single wall-clock timing samples, in `figures/evidence_figure_metrics.json`, and
noisy ones: a network of the same size on the same GPU measured ~14,900× before this retrain
(#109), so read the latency factor as thousands of ×, not a precise value. The surrogate runs in
FP32; the CFD is FP64.

The CFD cost is per step: each dataset row is one CFD timestep, so the figure divides by the CFD's
wall-clock time per step, the median over this corpus's 27 runs, 2.14 s per step
(`scripts/cfd_seconds_per_step.py`). A wingbeat takes `1/(f*·dt)` steps, so a per-wingbeat time
scales with the frequency by construction; the per-step time is not expected to depend much on the
kinematics (the fine pilot measured 2.00–2.02 s/step across its three configs), but over these 27
runs it spans 2.10–3.30 s per step, with the slowest runs on two of the six cluster nodes, so this
corpus does not separate a node effect from a kinematic one. The median is used because it is
robust to that slow tail. That wall time includes plotfile output (field capture every 100 steps)
and solver start-up; the force-only rate measured in the fine pilot is in
[`docs/force_surrogate/fine-grid-pilot-report.md`](../../docs/force_surrogate/fine-grid-pilot-report.md)
(~2.01 s/step, on the pre-hinge-fix geometry). The sidecar's `cfd_seconds_per_wingbeat` is this
per-step cost times the 2,000 rows of the figure's representative configuration (the f* = 1.00
holdout config); it is not a cost for every configuration's wingbeat. The coarse figure's denominator is not like-for-like
with this one: it is a fixed 144 s per wingbeat, the rounded 2.4 min (146 seconds) of a single A40
run of the 70° validation deck, which also wrote plotfiles (`examples/flapping_wing/RESULTS.md`,
Performance), whereas this one is the median per-step time over the sweep's own runs.

The `docker_image` recorded in `surrogate/run_metadata.json` and `figures/run_metadata.json` is the
image that produced this corpus's CFD data (the same digest as `run_metadata.json`); training ran
in a uv environment under WSL2 on a local RTX A5000, and the figure was generated natively on the
Windows host of the same machine, neither in that container.

### Regenerating

```bash
# 1. Train (WSL2, local A5000; from a clean, committed tree; see scripts/train_surrogate.py)
export UV_PROJECT_ENVIRONMENT="$HOME/.venvs/mosquito-cfd-train"
uv sync --frozen --group train
uv run --frozen --group train python scripts/train_surrogate.py \
    --dataset examples/prelim_sweep_fine/dataset.parquet \
    --out-dir <scratch>/surrogate \
    --docker-digest "$(python -c 'import json;print(json.load(open("examples/prelim_sweep_fine/run_metadata.json"))["docker_image"])')" \
    --timestamp <iso-8601-utc> \
    --seed 1234 --sweep-seeds 1235 1236 1237 1238 \
    --epochs 2000 --n-val-configs 3 --device cuda --wandb disabled

# 2. The CFD cost per step
uv run --frozen python scripts/cfd_seconds_per_step.py --metadata-dir examples/prelim_sweep_fine

# 3. The figure (from a clean tree, after copying the surrogate in)
uv run --frozen --group viz python scripts/make_evidence_figure.py \
    --predictions examples/prelim_sweep_fine/surrogate/holdout_predictions.parquet \
    --metrics examples/prelim_sweep_fine/surrogate/metrics.json \
    --grid fine --cfd-seconds-per-step <printed by step 2> \
    --docker-digest <same digest as step 1> --timestamp <iso-8601-utc> \
    --out-dir examples/prelim_sweep_fine/figures
```

After retraining, also re-render the [comparison figures](#comparison-figures); their
committed-figure test fails until they are.

The committed surrogate was trained twice from the same commit before it was committed: the
checkpoint and predictions were byte-identical and `metrics.json` differed only in its wall-clock
inference timing (an observed outcome on that host, not a bitwise-reproducibility claim;
`reproducibility.bitwise` stays `cpu_only`).

### Three-harmonic surrogate (`surrogate_h3/`)

`surrogate_h3/` is the same MLP trained with `--phase-harmonics 3`: the phase enters as
`sin`/`cos` of 2πh·phase for h = 1, 2, 3 (9 inputs instead of 5). Everything else is the shipped
model's: trainer, 2000 epochs, seeds 1234–1238, the same 3 validation configurations per seed,
the same holdout split, this corpus's image digest. It is not the shipped model. Its harmonic
count was chosen in the exploration after holdout scores had been seen (holdout-informed), so its
result on the labelled holdouts is optimistic; the [comparison bench](#comparison-bench-f3a) reads
it on test sets without the holdouts as well. `figures_h3/` is its evidence figure, from the same
generator, `fine` profile and CFD cost as `figures/`.

Before it was committed, the full 5-seed h3 training ran twice from one clean commit
(`d577851`, on `main`; recorded branch `add-surrogate-comparison-bench-results`), into two scratch
directories with the same timestamp. The checkpoint and predictions were
byte-identical. `metrics.json` differed only in the wall-clock fields of its `inference` block,
and `run_metadata.json` only in `run_id`. This is the same gate as the shipped model's, and
likewise an observed outcome on that host, not a bitwise-reproducibility claim. The committed
copy is the first run. `figures_h3/run_metadata.json` names that run's scratch predictions file;
its sha256 is the content link to `surrogate_h3/holdout_predictions.parquet`. The figure, like
the shipped one, was drawn natively on Windows; the trainings ran under WSL2. Run B and the
comparison are not committed: the gate's outcome is recorded here and in the pull request, not in
an artifact.

## Comparison bench (F3a)

`bench/` scores six force-surrogate entries on one set of 14 splits of this corpus, so each
family's limits are recorded on the same data and metrics
([`docs/field_surrogate/roadmap.md`](../../docs/field_surrogate/roadmap.md), F3a; OpenSpec change
`add-surrogate-comparison-bench`). Every number below is from this 2-beat corpus and is to be
recomputed if the corpus is regenerated (#192 decided `stop`; the domain study in
[`examples/settling_check_domain/`](../settling_check_domain/README.md), #204, decides whether a
regeneration follows). The bench's own statement of what no result
here may claim (`BENCH_SCOPE`, also in `bench/summary.json`):

> Interpolation inside, and extrapolation to a held-out outer layer of, a 3 × 3 × 3 grid of
> configurations; second-beat data from 2-beat runs that has not settled; generic sinusoidal
> validation kinematics, not van Veen's and not a mosquito's (#142).

### Entries

- `mlp_h1`: the shipped MLP (`surrogate/`'s recipe), 5 seeds.
- `mlp_h3`: the same with three phase harmonics (`surrogate_h3/`'s recipe), 5 seeds.
- `mlp_w256d5`, `mlp_w256d5_h3`: the same two at width 256 and depth 5 (#195), 5 seeds, with the
  shipped learning rate and epochs, untuned.
- `ridge`: a Fourier × polynomial ridge reference, its harmonics, degree and strength re-selected on
  each split by leave-one-configuration-out cross-validation inside the training configurations
  (one-standard-error rule); one deterministic fit per split.
- `ridge_fixed`: the same ridge at the exploration's fixed point (16 harmonics, degree 3,
  strength 1e-6).

Holdout status: no entry is known to be clean of the 6 labelled holdouts. `mlp_h1`'s
hyperparameters have unrecorded provenance; every other entry was chosen, or its grid widened,
after holdout scores had been seen (`summary.json` `holdout_status` gives each reason). Scores on
test sets that contain the holdouts are therefore optimistic for those entries.

### Splits: what each tests

- `interpolation`: the shipped split, 21 training configurations (3 carved for validation per
  seed), the 6 labelled holdouts as the test set.
- `face:<setting>=<value>` (6): extrapolation. Every configuration on one outer face of the
  3 × 3 × 3 grid is held out (9 configurations) and the other 18 train. Five faces contain some of
  the labelled holdouts; `face:pitch_amp_deg=30` contains none.
- `control:0`–`control:5`: 18 configurations drawn at random from the 21-configuration pool,
  tested on the 6 holdouts. They show how much is lost from training on 18 configurations rather
  than 21 without moving the test set; a face also moves the test set to the edge of the grid.
- `control:e4_seed0`: the exploration's E4 18-configuration subset, on which the ridge at its
  fixed point collapsed. `ridge_fixed` against the re-selected `ridge` on it separates the subset
  from the hyperparameters.

Each split has its own phase-only baseline (the mean training waveform of that split), so skill
is compared between entries within a split, never across splits. A drop from `interpolation` to a
face is read on `rmse_frac_component_peak` (RMS error over the phase grid as a fraction of each
target's largest magnitude in the corpus).

The like-for-like view in `summary.json` (`like_for_like`) scores each face model beside the
random controls on that face's labelled holdouts; it separates "fewer training configurations"
from "a test set at the edge" only on those holdouts, which are optimistic for every
holdout-informed entry.

### Results

Skill over each split's phase-only baseline, mean over the six targets per seed; learned entries
show the range over 5 seeds, ridge entries their single fit:

<!-- bench:skill begin (generated from bench/summary.json) -->
| split | `mlp_h1` | `mlp_h3` | `mlp_w256d5` | `mlp_w256d5_h3` | `ridge` | `ridge_fixed` |
| --- | --- | --- | --- | --- | --- | --- |
| `interpolation` | 0.9861 to 0.9914 | 0.9929 to 0.9958 | 0.9951 to 0.9972 | 0.9963 to 0.9985 | 0.9958 | 0.9991 |
| `face:stroke_amp_deg=35` | -0.2134 to 0.8081 | 0.6951 to 0.8997 | 0.7338 to 0.8897 | 0.9033 to 0.9598 | 0.9698 | 0.9698 |
| `face:stroke_amp_deg=55` | -0.7519 to 0.7373 | 0.6591 to 0.9058 | 0.4670 to 0.8674 | 0.9075 to 0.9695 | 0.9574 | 0.9573 |
| `face:frequency_fstar=0.85` | 0.7949 to 0.9279 | 0.9439 to 0.9848 | 0.8700 to 0.9534 | 0.9812 to 0.9938 | 0.9987 | 0.9987 |
| `face:frequency_fstar=1.15` | 0.8335 to 0.9263 | 0.9582 to 0.9846 | 0.8597 to 0.9598 | 0.9836 to 0.9945 | 0.9988 | 0.9988 |
| `face:pitch_amp_deg=30` | 0.7262 to 0.9113 | 0.7274 to 0.8132 | 0.8683 to 0.9518 | 0.8935 to 0.9386 | 0.8504 | 0.8504 |
| `face:pitch_amp_deg=60` | 0.6348 to 0.7883 | 0.4634 to 0.6692 | 0.8273 to 0.9102 | 0.7335 to 0.8136 | 0.8101 | 0.8100 |
| `control:0` | 0.9721 to 0.9907 | 0.9792 to 0.9957 | 0.9823 to 0.9976 | 0.9911 to 0.9982 | 0.9963 | 0.9992 |
| `control:1` | 0.9589 to 0.9916 | 0.9878 to 0.9950 | 0.9855 to 0.9971 | 0.9905 to 0.9982 | 0.9957 | 0.9991 |
| `control:2` | 0.9597 to 0.9908 | 0.9889 to 0.9951 | 0.9857 to 0.9972 | 0.9933 to 0.9979 | 0.9968 | 0.9992 |
| `control:3` | 0.9447 to 0.9880 | 0.9842 to 0.9937 | 0.9808 to 0.9961 | 0.9878 to 0.9976 | 0.9949 | 0.9984 |
| `control:4` | 0.9695 to 0.9918 | 0.9813 to 0.9963 | 0.9816 to 0.9973 | 0.9904 to 0.9983 | 0.9966 | 0.9992 |
| `control:5` | 0.9684 to 0.9914 | 0.9769 to 0.9951 | 0.9850 to 0.9977 | 0.9873 to 0.9974 | 0.9965 | 0.9992 |
| `control:e4_seed0` | 0.9706 to 0.9915 | 0.9828 to 0.9951 | 0.9855 to 0.9968 | 0.9895 to 0.9980 | 0.9966 | 0.7127 |
<!-- bench:skill end -->

RMS error as a percentage of each target's peak, mean over the six targets per seed, on the
interpolation holdouts, on the same holdouts for each control, and on each face with its labelled
holdouts left out:

<!-- bench:rmse begin (generated from bench/summary.json) -->
| test set | `mlp_h1` | `mlp_h3` | `mlp_w256d5` | `mlp_w256d5_h3` | `ridge` | `ridge_fixed` |
| --- | --- | --- | --- | --- | --- | --- |
| `interpolation` (the 6 holdouts) | 1.01 % to 1.29 % | 0.71 % to 0.93 % | 0.58 % to 0.75 % | 0.43 % to 0.66 % | 0.67 % | 0.30 % |
| `face:stroke_amp_deg=35` without its 1 holdout(s) | 6.02 % to 14.15 % | 4.43 % to 6.90 % | 4.65 % to 7.18 % | 2.80 % to 4.35 % | 2.33 % | 2.33 % |
| `face:stroke_amp_deg=55` without its 2 holdout(s) | 6.55 % to 16.65 % | 3.85 % to 7.17 % | 4.71 % to 9.40 % | 2.23 % to 3.93 % | 2.36 % | 2.36 % |
| `face:frequency_fstar=0.85` without its 3 holdout(s) | 2.98 % to 4.88 % | 1.43 % to 2.56 % | 2.44 % to 4.03 % | 0.90 % to 1.48 % | 0.41 % | 0.41 % |
| `face:frequency_fstar=1.15` without its 2 holdout(s) | 3.14 % to 4.55 % | 1.45 % to 2.22 % | 2.32 % to 4.39 % | 0.83 % to 1.45 % | 0.40 % | 0.40 % |
| `face:pitch_amp_deg=30` | 5.72 % to 9.89 % | 8.23 % to 9.19 % | 3.96 % to 6.65 % | 4.64 % to 5.73 % | 7.02 % | 7.02 % |
| `face:pitch_amp_deg=60` without its 3 holdout(s) | 8.43 % to 11.76 % | 9.08 % to 11.80 % | 5.26 % to 7.83 % | 7.31 % to 8.60 % | 7.05 % | 7.05 % |
| `control:0` (the 6 holdouts) | 1.19 % to 2.03 % | 0.81 % to 1.78 % | 0.61 % to 1.60 % | 0.52 % to 1.15 % | 0.71 % | 0.34 % |
| `control:1` (the 6 holdouts) | 1.03 % to 2.21 % | 0.78 % to 1.20 % | 0.60 % to 1.31 % | 0.47 % to 1.05 % | 0.69 % | 0.31 % |
| `control:2` (the 6 holdouts) | 1.12 % to 2.31 % | 0.82 % to 1.20 % | 0.61 % to 1.37 % | 0.53 % to 0.93 % | 0.63 % | 0.31 % |
| `control:3` (the 6 holdouts) | 1.06 % to 2.23 % | 0.77 % to 1.19 % | 0.60 % to 1.29 % | 0.47 % to 1.04 % | 0.65 % | 0.36 % |
| `control:4` (the 6 holdouts) | 1.11 % to 2.09 % | 0.75 % to 1.66 % | 0.64 % to 1.63 % | 0.49 % to 1.20 % | 0.68 % | 0.33 % |
| `control:5` (the 6 holdouts) | 1.18 % to 2.26 % | 0.87 % to 1.93 % | 0.61 % to 1.51 % | 0.64 % to 1.42 % | 0.70 % | 0.32 % |
| `control:e4_seed0` (the 6 holdouts) | 1.12 % to 2.04 % | 0.84 % to 1.61 % | 0.70 % to 1.46 % | 0.53 % to 1.19 % | 0.67 % | 5.99 % |
<!-- bench:rmse end -->

How to read them, within the limits above:

- **Interpolation.** Every entry has positive skill over the phase-only baseline on every target
  and every seed.
  These are the labelled holdouts, so the scores of every holdout-informed entry are optimistic.
- **Fewer training configurations, same test set.** The control rows of the RMS table train on 18
  of the 21 pool configurations and test on the same holdouts as `interpolation`, so they show
  what the data cut alone costs; the face rows also move the test set to the edge of the grid.
- **The E4 subset.** `ridge_fixed` collapses on `control:e4_seed0`, while the re-selected `ridge`
  on the same subset does not: on this subset the collapse follows the fixed hyperparameters, not
  the subset alone.
- **Extrapolation.** For every MLP entry the RMS error (mean over the six targets) is higher on
  every face than on `interpolation`, on every seed. The interpolation side is the optimistic,
  holdout-informed score, so the rise looks larger than it is for those entries. `ridge` and
  `ridge_fixed` have the same face errors to two decimals; they differ in their interpolation
  error, so `ridge`'s face error is below its interpolation error on the frequency faces and
  `ridge_fixed`'s is slightly above. The ridge has the lowest error on the frequency faces and is
  at or near the lowest on the stroke faces. On the pitch faces `mlp_w256d5` has the lowest
  best-seed error of any entry, though its seed range overlaps `mlp_w256d5_h3` and `mlp_h1` at the
  lower pitch, and `mlp_w256d5_h3` and the ridge at the higher. With the labelled holdouts in the
  test set (the skill table), two of `mlp_h1`'s five seeds have mean skill at or below zero on
  each stroke face (one of them at −0.003); without the holdouts, one of five does. These are
  sign counts on different test sets, not a comparison of skill levels.
- **Holdout overlap.** The face rows of the RMS table leave out each face's labelled holdouts.
  `face:pitch_amp_deg=30` holds none, so it is the one face scored identically in both tables.

`bench_summary.png` draws the skill table (seed range as error bars).

### Model size and phase harmonics (2 × 2)

`mlp_h1`, `mlp_h3`, `mlp_w256d5` and `mlp_w256d5_h3` form a 2 × 2 of model size by phase
harmonics (#195). They are meant to show, descriptively, how much of a gain comes from the phase
input and how much from size. The larger size and the three harmonics were each chosen in the
exploration on the labelled holdouts, so the comparison is read from the face metrics without
the labelled holdouts. The `interpolation` row of the table repeats the exploration's own runs
and is not new evidence.

Each table cell gives the paired per-seed differences in mean skill over the targets, with seeds
paired through the validation carve they share: the count of positive differences, and the differences' range. Skill is
compared across a row, never down a column; a drop from `interpolation` to a face is read on
`rmse_frac_component_peak` in the RMS table above. A difference positive on every seed is a sign
result and reads "at least as well", never a margin. The list below the table, generated from
the same numbers, reads each contrast on the faces.

What the 2 × 2 cannot show:

- The larger entries use the shipped learning rate and epochs, untuned, at the corner of the
  exploration's size grid. Every reading of the large cells, the interaction included, is
  conditional on those settings.
- The 2 × 2 does not separate width from depth: it changes them together.
- The interaction is descriptive only. The seeds cannot resolve a contrast smaller than the seed
  ranges.

<!-- bench:contrasts begin (generated from bench/summary.json) -->
| test set | three harmonics, shipped size (`mlp_h3` − `mlp_h1`) | three harmonics, larger size (`mlp_w256d5_h3` − `mlp_w256d5`) | larger size, one harmonic (`mlp_w256d5` − `mlp_h1`) | larger size, three harmonics (`mlp_w256d5_h3` − `mlp_h3`) | larger size minus three harmonics (`mlp_w256d5` − `mlp_h3`) | interaction (descriptive) |
| --- | --- | --- | --- | --- | --- | --- |
| `interpolation` (holdout-selected; not new evidence) | 5/5 > 0; +0.0028 to +0.0094 | 5/5 > 0; +0.0006 to +0.0016 | 5/5 > 0; +0.0058 to +0.0105 | 5/5 > 0; +0.0024 to +0.0039 | 5/5 > 0; +0.0011 to +0.0030 | -0.0081 to -0.0020 |
| `face:stroke_amp_deg=35` without its 1 holdout(s) | 5/5 > 0; +0.0427 to +0.8346 | 5/5 > 0; +0.0601 to +0.1602 | 5/5 > 0; +0.0764 to +0.8682 | 5/5 > 0; +0.0038 to +0.1938 | 2/5 > 0; -0.0563 to +0.0337 | -0.6744 to +0.0198 |
| `face:stroke_amp_deg=55` without its 2 holdout(s) | 5/5 > 0; +0.0936 to +1.2141 | 5/5 > 0; +0.0865 to +0.3982 | 5/5 > 0; +0.1139 to +1.0506 | 5/5 > 0; +0.0008 to +0.2346 | 2/5 > 0; -0.1635 to +0.0330 | -0.8159 to -0.0071 |
| `face:frequency_fstar=0.85` without its 3 holdout(s) | 5/5 > 0; +0.0160 to +0.1458 | 5/5 > 0; +0.0228 to +0.0889 | 5/5 > 0; +0.0048 to +0.1273 | 4/5 > 0; -0.0022 to +0.0362 | 1/5 > 0; -0.0911 to +0.0020 | -0.1230 to +0.0182 |
| `face:frequency_fstar=1.15` without its 2 holdout(s) | 5/5 > 0; +0.0517 to +0.1313 | 5/5 > 0; +0.0208 to +0.1140 | 4/5 > 0; -0.0109 to +0.1128 | 5/5 > 0; +0.0023 to +0.0260 | 0/5 > 0; -0.1088 to -0.0049 | -0.1105 to +0.0161 |
| `face:pitch_amp_deg=30` | 1/5 > 0; -0.1508 to +0.0012 | 2/5 > 0; -0.0575 to +0.0596 | 4/5 > 0; -0.0202 to +0.2015 | 5/5 > 0; +0.1147 to +0.1938 | 5/5 > 0; +0.0552 to +0.2003 | -0.0077 to +0.1349 |
| `face:pitch_amp_deg=60` without its 3 holdout(s) | 1/5 > 0; -0.2956 to +0.0096 | 0/5 > 0; -0.1096 to -0.0094 | 5/5 > 0; +0.0328 to +0.2219 | 5/5 > 0; +0.1027 to +0.3191 | 5/5 > 0; +0.2123 to +0.3548 | -0.1191 to +0.2862 |
<!-- bench:contrasts end -->

<!-- bench:reading begin (generated from bench/summary.json) -->
- **three harmonics, shipped size** (`mlp_h3` − `mlp_h1`): at least as well on every seed on `face:stroke_amp_deg=35`, `face:stroke_amp_deg=55`, `face:frequency_fstar=0.85`, `face:frequency_fstar=1.15`; higher on 1 of 5 seeds on `face:pitch_amp_deg=30`, `face:pitch_amp_deg=60`.
- **three harmonics, larger size** (`mlp_w256d5_h3` − `mlp_w256d5`): at least as well on every seed on `face:stroke_amp_deg=35`, `face:stroke_amp_deg=55`, `face:frequency_fstar=0.85`, `face:frequency_fstar=1.15`; higher on 2 of 5 seeds on `face:pitch_amp_deg=30`; lower on every seed on `face:pitch_amp_deg=60`.
- **larger size, one harmonic** (`mlp_w256d5` − `mlp_h1`): at least as well on every seed on `face:stroke_amp_deg=35`, `face:stroke_amp_deg=55`, `face:frequency_fstar=0.85`, `face:pitch_amp_deg=60`; higher on 4 of 5 seeds on `face:frequency_fstar=1.15`, `face:pitch_amp_deg=30`.
- **larger size, three harmonics** (`mlp_w256d5_h3` − `mlp_h3`): at least as well on every seed on `face:stroke_amp_deg=35`, `face:stroke_amp_deg=55`, `face:frequency_fstar=1.15`, `face:pitch_amp_deg=30`, `face:pitch_amp_deg=60`; higher on 4 of 5 seeds on `face:frequency_fstar=0.85`.
- **larger size minus three harmonics** (`mlp_w256d5` − `mlp_h3`): higher on 2 of 5 seeds on `face:stroke_amp_deg=35`, `face:stroke_amp_deg=55`; higher on 1 of 5 seeds on `face:frequency_fstar=0.85`; lower on every seed on `face:frequency_fstar=1.15`; at least as well on every seed on `face:pitch_amp_deg=30`, `face:pitch_amp_deg=60`.
- **interaction (descriptive)**: its range includes zero on 5 of 6 faces (`face:stroke_amp_deg=35`, `face:frequency_fstar=0.85`, `face:frequency_fstar=1.15`, `face:pitch_amp_deg=30`, `face:pitch_amp_deg=60`).
- **which change scores higher** (`mlp_w256d5` − `mlp_h3`, by face): `face:stroke_amp_deg=35`: `mlp_w256d5` scores higher on 2 of 5 seeds; `face:stroke_amp_deg=55`: `mlp_w256d5` scores higher on 2 of 5 seeds; `face:frequency_fstar=0.85`: `mlp_w256d5` scores higher on 1 of 5 seeds; `face:frequency_fstar=1.15`: `mlp_w256d5` scores lower on every seed; `face:pitch_amp_deg=30`: `mlp_w256d5` scores at least as well on every seed; `face:pitch_amp_deg=60`: `mlp_w256d5` scores at least as well on every seed.
<!-- bench:reading end -->

### Provisional hover gate

The gate asks, per entry, force or moment component and yardstick, whether the model's error on
the 6 `interpolation` holdouts lies inside a measure of the CFD's own uncertainty. The worst of
the 5 seeds decides, and so does the worst holdout configuration. The margin in brackets is the
yardstick divided by that worst error: above 1 is inside. It is **provisional**: there is no
overall pass or fail. `summary.json` `gate.reasons` and `gate.holdout_statement` say why; each
applies to every entry, and each to the yardsticks it names:

- The grid band (`grid_gci`) is from one configuration outside this corpus's stroke range. It
  comes from a one-beat run, it refined grid and timestep together, at a smaller timestep and
  CFL number than the corpus's, so it does not cover the corpus's temporal error, and its boundary
  condition differs from the corpus's. It applies only to the body-frame peaks (`normal_peak`, `chord_peak`).
- `coarse_vs_fine` covers spatial error only, and bounds the fine grid's error rather than
  estimating it. `coarse_vs_fine_scaled` divides it by the Richardson factor, with the order of
  convergence borrowed from T3c.
- `beat1_vs_beat2` includes the start-up beat of runs that have not settled. A settled-beat
  yardstick (`late_beat`) needs at least 4 beats, which this corpus does not have.
- The converged beat is not periodic. The wrap jump between its first and last-but-one rows is
  about the size of the grid band. Separately, [#173](https://github.com/talmolab/mosquito-cfd/issues/173)
  records that every f\* = 0.85 configuration ends on an anomalous last row (not among
  `gate.reasons`).
- No entry is known to be holdout-clean, so an inside verdict is not an unbiased estimate of the
  error on new configurations.

On these terms the verdicts do not separate the entries much, although the margins differ widely;
the outside verdicts are listed below the table. `ridge_fixed`'s point was chosen by CV on the
pool configurations, on a grid widened after holdout scores had been seen, so its inside verdicts
on these holdouts are optimistic. The corpus's own CFD uncertainty is still to be measured after
regeneration.

<!-- bench:gate begin (generated from bench/summary.json) -->
| component | yardstick | `mlp_h1` | `mlp_h3` | `mlp_w256d5` | `mlp_w256d5_h3` | `ridge` | `ridge_fixed` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `CF_x` | `coarse_vs_fine` | inside (12.46) | inside (20.96) | inside (27.19) | inside (27.87) | inside (39.72) | inside (98.91) |
| `CF_x` | `coarse_vs_fine_scaled` | inside (2.17) | inside (3.65) | inside (4.73) | inside (4.85) | inside (6.91) | inside (17.21) |
| `CF_x` | `beat1_vs_beat2` | inside (2.13) | inside (3.66) | inside (5.00) | inside (4.61) | inside (6.32) | inside (18.02) |
| `CF_y` | `coarse_vs_fine` | inside (22.25) | inside (30.75) | inside (39.40) | inside (45.77) | inside (75.04) | inside (116.55) |
| `CF_y` | `coarse_vs_fine_scaled` | inside (3.87) | inside (5.35) | inside (6.85) | inside (7.96) | inside (13.05) | inside (20.27) |
| `CF_y` | `beat1_vs_beat2` | inside (2.64) | inside (4.25) | inside (4.32) | inside (6.70) | inside (8.46) | inside (14.92) |
| `CF_z` | `coarse_vs_fine` | inside (2.27) | inside (2.63) | inside (3.29) | inside (4.07) | inside (2.91) | inside (10.58) |
| `CF_z` | `coarse_vs_fine_scaled` | outside (0.39) | outside (0.46) | outside (0.57) | outside (0.71) | outside (0.51) | inside (1.84) |
| `CF_z` | `beat1_vs_beat2` | inside (6.09) | inside (7.99) | inside (9.66) | inside (11.18) | inside (10.68) | inside (20.37) |
| `CF_mx` | `coarse_vs_fine` | inside (1.92) | inside (2.68) | inside (3.02) | inside (4.56) | inside (3.76) | inside (8.62) |
| `CF_mx` | `coarse_vs_fine_scaled` | outside (0.33) | outside (0.47) | outside (0.52) | outside (0.79) | outside (0.65) | inside (1.50) |
| `CF_mx` | `beat1_vs_beat2` | inside (3.97) | inside (4.84) | inside (6.90) | inside (9.26) | inside (8.45) | inside (13.96) |
| `CF_my` | `coarse_vs_fine` | inside (5.54) | inside (9.14) | inside (10.21) | inside (12.70) | inside (7.42) | inside (21.86) |
| `CF_my` | `coarse_vs_fine_scaled` | outside (0.96) | inside (1.59) | inside (1.78) | inside (2.21) | inside (1.29) | inside (3.80) |
| `CF_my` | `beat1_vs_beat2` | inside (5.36) | inside (6.90) | inside (8.47) | inside (11.17) | inside (7.53) | inside (15.72) |
| `CF_mz` | `coarse_vs_fine` | inside (17.74) | inside (22.63) | inside (28.60) | inside (29.00) | inside (45.33) | inside (87.31) |
| `CF_mz` | `coarse_vs_fine_scaled` | inside (3.09) | inside (3.94) | inside (4.98) | inside (5.05) | inside (7.89) | inside (15.19) |
| `CF_mz` | `beat1_vs_beat2` | inside (2.61) | inside (3.20) | inside (4.04) | inside (4.10) | inside (6.19) | inside (13.23) |
| `normal_peak` | `grid_gci` | inside (1.16) | inside (2.11) | inside (2.36) | inside (4.14) | inside (7.98) | inside (21.54) |
| `normal_peak` | `coarse_vs_fine` | inside (7.75) | inside (14.23) | inside (15.78) | inside (26.85) | inside (51.74) | inside (146.27) |
| `normal_peak` | `coarse_vs_fine_scaled` | inside (1.35) | inside (2.47) | inside (2.74) | inside (4.67) | inside (9.00) | inside (25.44) |
| `normal_peak` | `beat1_vs_beat2` | inside (2.92) | inside (5.49) | inside (5.94) | inside (10.20) | inside (31.57) | inside (55.11) |
| `chord_peak` | `grid_gci` | inside (4.57) | inside (4.88) | inside (10.48) | inside (12.29) | inside (10.50) | inside (42.94) |
| `chord_peak` | `coarse_vs_fine` | inside (19.21) | inside (18.29) | inside (46.28) | inside (47.38) | inside (43.13) | inside (170.77) |
| `chord_peak` | `coarse_vs_fine_scaled` | inside (3.41) | inside (3.24) | inside (8.21) | inside (8.40) | inside (7.65) | inside (30.28) |
| `chord_peak` | `beat1_vs_beat2` | outside (0.09) | outside (0.10) | outside (0.12) | outside (0.12) | outside (0.11) | inside (1.22) |

`late_beat`: unavailable for every entry and component (fewer than 4 beats).

Outside verdicts:

- `CF_z` against `coarse_vs_fine_scaled`: outside for `mlp_h1`, `mlp_h3`, `mlp_w256d5`, `mlp_w256d5_h3`, `ridge`; not outside for `ridge_fixed`.
- `CF_mx` against `coarse_vs_fine_scaled`: outside for `mlp_h1`, `mlp_h3`, `mlp_w256d5`, `mlp_w256d5_h3`, `ridge`; not outside for `ridge_fixed`.
- `CF_my` against `coarse_vs_fine_scaled`: outside for `mlp_h1`; not outside for `mlp_h3`, `mlp_w256d5`, `mlp_w256d5_h3`, `ridge`, `ridge_fixed`.
- `chord_peak` against `beat1_vs_beat2`: outside for `mlp_h1`, `mlp_h3`, `mlp_w256d5`, `mlp_w256d5_h3`, `ridge`; not outside for `ridge_fixed`.
<!-- bench:gate end -->

### Regenerating the bench and the h3 surrogate

Both run under WSL2 on the shipped surrogate's host, from a clean tree at a commit on `main`, in
the environment of [Regenerating](#regenerating) step 1 (`uv sync --frozen --all-groups`; the bench
also reads the coarse corpus and needs `scipy`). Check that the GPU is idle first. The exact
`mlp_h1` regression in `tests/test_surrogate_bench_committed.py` holds only on that host, with the
recorded GPU driver, `torch` and `physicsnemo`; the bench fits `mlp_h1` / `interpolation` first
in its process for the same reason.

```bash
digest="$(python -c 'import json;print(json.load(open("examples/prelim_sweep_fine/run_metadata.json"))["docker_image"])')"

# The bench (about an hour on the A5000): all six entries, 14 splits, 5 seeds per MLP entry
uv run --frozen --all-groups python scripts/run_surrogate_bench.py \
    --dataset examples/prelim_sweep_fine/dataset.parquet \
    --coarse-dataset examples/prelim_sweep/dataset.parquet \
    --out-dir <scratch>/bench --docker-digest "$digest" --timestamp <iso-8601-utc> --device cuda

# Check it before copying it in (CPU, any host for everything but the mlp_h1 regression)
SURROGATE_BENCH_DIR=<scratch>/bench uv run --frozen pytest tests/test_surrogate_bench_committed.py

# The h3 surrogate: step 1 above with --phase-harmonics 3, twice, with the same --timestamp,
# into <scratch>/surrogate_h3_A and _B; compare them under the twice-run gate; then step 3
# with run A's outputs and --out-dir <scratch>/figures_h3.
```

After copying a new `bench/` in, rewrite the README's generated blocks with
`uv run python tests/_bench_readme.py`, then reread the prose around them;
`tests/test_surrogate_bench_readme.py` fails if a block differs from `bench/summary.json`.
`SURROGATE_BENCH_DIR` redirects only `tests/test_surrogate_bench_committed.py`.

## Field capture (CC-F1)

`ns.init_iter = 2` and `amr.plot_int = 100` are set on every deck (`field_capture` in
`sweep_provenance.json`), so this corpus writes AMReX plotfiles every 100 steps in addition to the
force CSV — the input side of the Stage-2 field-surrogate work
([`docs/field_surrogate/roadmap.md`](../../docs/field_surrogate/roadmap.md)). `ns.init_iter = 0`
is a known defect that silently zeroes the plotfile velocity field with no other symptom (forces
are unaffected, since they come from the IB-particle marker velocity, not the plotfile); every
committed deck here sets `init_iter = 2` specifically to avoid it, and the post-run acceptance
gate below requires a passing CC-F1 velocity check on a field-capture corpus before it will pass.

## The CFL fix (`ns.cfl = 0.6`)

`ns.fixed_dt = 0.0005` is a **ceiling**, not the realized timestep — `ns.cfl` is an independent
limiter that can push the actual step below it, and at this grid's resolution it does (see
`estTimeStep()`/`predict_velocity`/`computeNewDt` in IAMReX, cited in
[`openspec/project.md`](../../openspec/project.md)'s Conventions → Running Simulations, and
`design.md` D1 of the `add-fine-corpus-run-verification` OpenSpec change). A first cluster run at
`ns.cfl = 0.3` (superseded, see below) was CFL-limited on 15 of 27 configs, truncating them mid-
wingbeat. This corpus is generated with **`ns.cfl = 0.6`** — the smallest value clearing every
config's measured CFL requirement (worst case `s55_f115_p30` needs `cfl ≥ 0.490`; `design.md` D2)
with a 22% margin — so the realized step equals the validated `dt = 5e-4` everywhere. Every
config's `run_metadata_<config>.json` confirms this: `interior_dt_below_nominal: false` and
`cycles_completed ≈ 2.0` for all 27.

## Run-observed metadata (six new fields)

Every `run_metadata_<config>.json` reports what the run **did**, not just what it was asked to do
— a metadata field computable from the deck alone (e.g. the deck's declared `fixed_dt`) is not
evidence about how the run actually behaved:

| Field | Meaning |
|---|---|
| `cfl` | This config's `ns.cfl` (per-config, since it's an opt-in override — see `sweep_manifest.json`). |
| `stop_time` | This config's target simulation end time (deck-declared, needed to judge `reached_stop_time`). |
| `realized_dt` | `{min, mean, max, frac_below_nominal}` of the **interior** (non-final) per-step `DT` actually taken, parsed from `run.log`. |
| `interior_dt_below_nominal` | `true` iff any interior step's realized `dt` fell below the deck's nominal `fixed_dt` — the hard, exact CFL-limiting signal (excludes only the final, deliberately clamped step that lands on `stop_time`). |
| `cycles_completed` | Wingbeats actually completed (`final_time × frequency_fstar`), vs. the intended `n_wingbeats = 2`. |
| `reached_stop_time` | Whether the run's final CSV time is within a loose (`2×fixed_dt`) sanity tolerance of `stop_time` — a diagnostic, not itself gating. |

`stability` is derived from **both** the deck's declared intent and these observed fields (never
just an echo of `fixed_dt`) — a value of `stable_at_5e-4` means the run was confirmed stable at
that step, not merely configured to attempt it.

## Superseded prior runs

`sweep_provenance.json`'s `supersession_history` records two prior cluster runs whose raw NFS
output predates fixes in this corpus's current decks and is no longer valid:

1. `force-surrogate-sweep-vb8t5` / `force-surrogate-retry-failed-trz9k` — predated the
   `fix-force-surrogate-sweep-hinge` geometry fix.
2. `force-surrogate-sweep-pzdhl` / `force-surrogate-sweep-zpkvt` — ran at `ns.cfl = 0.3` (15/27
   configs CFL-limited, see above); landed as PR #91, since corrected by this corpus's
   `ns.cfl = 0.6` regeneration.

## Regenerating the decks

```bash
uv run python examples/prelim_sweep_fine/generate_full_corpus.py \
    --cfl 0.6 --plot-int 100 --init-iter 2 --timestamp <iso-8601>
```

All three flags are required to reproduce the committed decks exactly — the script's own bare
defaults are force-only (`plot_int=-1`, `init_iter=None`) and would silently drop field capture if
omitted. Given the same flags/timestamp, regeneration is byte-identical to the committed corpus
(`test_committed_fine_corpus_matches_regeneration`).

## Running the sweep and rebuilding the dataset

Use the [`/submit-cluster-sweep`](../../.claude/commands/submit-cluster-sweep.md) runbook — it
covers the smoke-then-full submission sequence, the mid-sweep health check, and the mandatory
post-run steps below. In short, after every config finishes:

```bash
# 1. Per-config metadata (run once per config; see generate_run_metadata.py --help)
uv run python scripts/generate_run_metadata.py --config-name <name> \
    --pod-metadata <runs>/<name>/run_metadata.json --csv <runs>/<name>/IB_Particle_1.csv \
    --run-log <runs>/<name>/run.log --manifest sweep_manifest.json \
    --deck inputs/inputs.3d.<name> --tier fine-grid-corpus-full \
    --workflow-name <argo-workflow> --output run_metadata_<name>.json

# 2. Mandatory acceptance gate over the FULL 27-config corpus -- must pass before building the parquet
uv run python scripts/check_corpus_acceptance.py \
    --manifest examples/prelim_sweep_fine/sweep_manifest.json \
    --provenance examples/prelim_sweep_fine/sweep_provenance.json \
    --csv-dir <runs-dir> --metadata-dir examples/prelim_sweep_fine

# 3. Rebuild dataset.parquet (one row per config × timestep; expect 109,656 rows total)
uv run python scripts/extract_forces.py \
    --manifest examples/prelim_sweep_fine/sweep_manifest.json --input-dir <runs-dir> \
    --docker-digest ghcr.io/talmolab/mosquito-cfd@sha256:<64hex> --timestamp <iso-8601> \
    --out examples/prelim_sweep_fine/dataset.parquet \
    --units examples/prelim_sweep_fine/dataset.units.json \
    --metadata examples/prelim_sweep_fine/run_metadata.json
```

The acceptance gate (`mosquito_cfd.force_surrogate.acceptance_gate.run_acceptance_gate`) checks,
per config: no CFL limiting (`interior_dt_below_nominal`), deduplicated row count matches the
manifest's `max_step`, a passing CC-F1 velocity result is on record, and the settled-beat force
symmetry ratio is within tolerance (catches truncation even when the other checks miss it) — plus
row-count/units/NaN checks on the parquet itself. It re-derives at least one quantity (row count)
from raw run output rather than trusting every value in the metadata it gates.
