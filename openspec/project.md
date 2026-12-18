# Mosquito Swarm CFD

## Overview

GPU-accelerated CFD simulations of mosquito flight aerodynamics using IAMReX (Immersed-boundary Adaptive Mesh Refinement). The target species is the malaria mosquito *Anopheles coluzzii*; how the simulations compare with its flight is in `docs/mosquito-flight-scale.md`. The flapping-wing forces are checked against the quasi-steady force model of van Veen et al. (2022).

**Grant history**: this project originally targeted the [ALCF APEX supercomputing proposal](https://www.alcf.anl.gov/science/apex-proposal-requirements-and-submissions-instructions) (submitted Feb 27, 2026; **denied**). The target moved to the **NVIDIA Academic Grant Program** (H100, submitted by the June 30, 2026 deadline; decision expected ~Sep 2026) — see `openspec/changes/add-apex-benchmarking/h100_resource_estimate.md`. The rescope is *targets*, not *abandonment*: the underlying validation work (sphere, ellipsoid, flapping wing) is the evidence base for either proposal and continued independent of the grant outcome — see `docs/aerodynamics_validation/roadmap.md` for the current tier-by-tier status.

**Repository**: [talmolab/mosquito-cfd](https://github.com/talmolab/mosquito-cfd)

## Goals

1. **Simulation Accuracy**: Check the CFD against (a) the literature drag of a sphere, after a confinement correction; (b) the self-consistency of a heaving ellipsoid; (c) grid convergence, which is reported and not graded; and (d) the quasi-steady force model of van Veen et al. (2022), a numerical study, evaluated on our own kinematics and graded on the normal-force peak magnitude and the closure of the force decomposition. The last is a consistency check against a model, not against measurements. Status by tier is in `docs/aerodynamics_validation/roadmap.md`
2. **GPU Performance**: Leverage NVIDIA A100 GPUs with FP64 for high-throughput simulations
3. **Reproducibility**: Capture comprehensive metadata for all simulation runs to ensure scientific reproducibility
4. **Scalability**: Design for eventual deployment on large-scale GPU allocations (H100 grant target) for large-scale mosquito swarm simulations
5. **Grant Readiness**: Develop benchmarks and scaling studies suitable for grant proposal submission (originally ALCF APEX, now the NVIDIA Academic Grant/H100)

## Architecture

### Directory Structure

```
mosquito-cfd/
├── src/mosquito_cfd/         # Python utilities
│   ├── geometry/             # Wing planform generation (parametric + vertex I/O)
│   ├── benchmarks/           # Benchmark runner, metadata capture, boundary pilot and production settling study
│   ├── force_surrogate/      # Track B force-surrogate prep (normalization, sweep, dataset, train)
│   ├── visualization/        # Video and figure builders (viz group; see "Visualization Tooling")
│   ├── field_surrogate/      # Stage-2 field reader (snapshot, corpus, DoMINO adapter)
│   ├── fly/                  # Fruit fly proving ground: data sources, inventories, sourced values (fly group);
│   │                         #   extraction.py, units.py, results.py, checks.py, registered_checks.py, findings.py
│   └── surrogate_bench/      # F3a comparison bench (splits, ridge, metrics, gate, runner; see "Surrogate Comparison Bench")
├── scripts/                  # Thin CLI drivers over the tested library (e.g. run_sweep.py, extract_forces.py)
├── docker/                   # Container infrastructure
│   ├── Dockerfile.fp64       # Primary simulation image
│   ├── Dockerfile.fp32       # Deprecated (upstream unsupported)
│   └── Dockerfile.python     # Post-processing only
├── examples/                 # Validation cases
│   ├── flow_past_sphere/     # Classic CFD validation case
│   ├── flapping_wing/        # Validated flapping-wing demo (generic sinusoidal kinematics, van Veen axis convention)
│   ├── prelim_sweep/         # Force-surrogate kinematic sweep corpus + dataset contract
│   ├── fly_data/             # Fruit fly data records: sources manifest, inventories, findings, checks.json (no downloaded data)
│   ├── mosquito_reference/   # Mosquito reference pilot: pre-registration, decks, protected files, cluster workflow (see its README)
│   ├── boundary_pilot/       # Boundary-model pilot: decks, records, report, figures and DECISION.md (#247, #248)
│   ├── production_settling/  # Production-box settling study: pre-registration, decks, pins, records, report (#204; see its README)
│   └── settling_check/       # 8-beat settling runs that set the corpus beat count (#192; see its PREREGISTRATION.md)
├── cluster/argo/             # Argo Workflows for cluster-side sweep orchestration (production)
│   ├── workflow-templates/   # Single-config WorkflowTemplate (one A40 pod = one mpirun)
│   ├── workflows/            # Fan-out sweep Workflow over the manifest configs
│   └── scripts/              # submit/monitor wrappers (WSL + KUBECONFIG)
├── .github/workflows/        # CI/CD pipelines
│   ├── ci.yml                # Lint, test, Dockerfile lint
│   └── docker.yml            # Build & publish to ghcr.io
├── openspec/                 # Specification-driven development
└── pyproject.toml            # Python project configuration
```

### Core Components

- **IAMReX Integration**: External CFD solver using immersed-boundary methods with adaptive mesh refinement
- **Wing Geometry**: Parametric planform generation (rectangular or elliptic) via `geometry/` package (`generate-wing-planform` CLI); the committed wing is an ellipse, not a digitized mosquito wing
- **Benchmarks & Metadata**: Benchmark runner and reproducibility metadata capture via `benchmarks/` package (git, docker image, hardware, timing, outputs); it also holds the boundary pilot (`boundary_pilot.py`, `boundary_pilot_report.py`) and the production-box settling study (`production_settling.py`, gated; `production_settling_report.py`), driven by `scripts/boundary_pilot.py` and `scripts/production_settling.py`
- **Docker Infrastructure**: Reproducible build environments with pinned dependency versions

## Technology Stack

### CFD Solver
- **IAMReX**: C++/CUDA with AMReX framework
- **External Dependencies** (cloned at build time):
  - [ruohai0925/amrex](https://github.com/ruohai0925/amrex) - Development branch
  - [ruohai0925/AMReX-Hydro](https://github.com/ruohai0925/AMReX-Hydro) - Main branch
  - [ruohai0925/IAMReX](https://github.com/ruohai0925/IAMReX) - Development branch

### Python Environment
- **Python**: 3.11+ (managed via `.python-version`)
- **Package Manager**: [uv](https://github.com/astral-sh/uv) (lockfile: `uv.lock`)
- **Dependencies**:
  - `numpy>=2.4.2` - Array operations, marker generation
  - `matplotlib>=3.10.8` - Visualization
  - `pandas>=3.0.0` - Data analysis
  - `yt>=4.4.2` - AMReX plot file visualization
  - `pyarrow>=18.0.0` - Parquet engine for the force-surrogate dataset
  - Three optional dependency groups exist beyond the base set above: `train` (documented only in
    `pyproject.toml`'s own comment, no dedicated section here), `viz` (`scipy`,
    `scikit-image`, `imageio-ffmpeg`; installed in CI — see "Visualization Tooling" below) and
    `fly` (`h5py`, `scipy`; reads the fruit fly data files for `mosquito_cfd.fly`; installed in CI)
  - Local install, matching CI: `uv sync --frozen --group viz --group fly`
- **Dev Dependencies**: the `dev` group under `[dependency-groups]` in `pyproject.toml`
  is the list (`uv sync` installs it). It is not copied here so it cannot go stale.
  Opt-in groups such as `train` are documented next to their definitions there.

### Build & Runtime
- **Build System**: GNU Make with CUDA 12.x
- **Runtime**: MPI (OpenMPI) + CUDA
- **Base Image**: `nvidia/cuda:12.4.1-devel-ubuntu22.04`

### Container Infrastructure
- **Registry**: `ghcr.io/talmolab/mosquito-cfd`
- **Images**:
  - `:fp64` - Primary image for all simulations and benchmarks
  - `:python` - Post-processing only (~1-2 GB)
  - `:fp32` - Deprecated (upstream does not support)
- **HPC Portability**: Apptainer/Singularity conversion supported

### CI/CD
- **Platform**: GitHub Actions
- **Pipelines**:
  - `ci.yml`: Lint (ruff), test (pytest), Dockerfile lint (hadolint)
  - `docker.yml`: Build & publish images on push to main/tags

## Constraints

### Hardware
- **Development**: NVIDIA A40 (local/Salk cluster), also RTX A5000 (local dev box)
- **Target**: NVIDIA H100 (NVIDIA Academic Grant, decision ~Sep 2026); the original ALCF APEX/A100
  target was denied — see Overview
- **CUDA**: Compute capability 8.0+ (A100) or 8.6+ (A40/H100)
- **Driver**: 550.54.14+ (for CUDA 12.4)
- **Memory**: 40+ GB GPU RAM on A100/H100

### Precision
- **FP64 Only**: All benchmarks and simulations use double precision
- **Rationale**: IAMReX maintainer [does not test single precision](https://github.com/ruohai0925/IAMReX/issues/59); FP64 ensures scientific accuracy
- **Target Hardware**: NVIDIA H100 (grant target); A100 (19.5 TFLOPS FP64) was the original
  ALCF APEX target

### Dependencies
- Requires external clones of amrex, AMReX-Hydro, and IAMReX repositories
- Pinned commits managed in `docker/build-args.env`

## Current State

### Implemented
- [x] Parametric wing planform generation (`geometry/` package)
- [x] Run metadata capture with docker/git/hardware tracking (`benchmarks/metadata`); force-surrogate
  cluster runs additionally get a fully automated `run_metadata_<config>.json` generator
  (`force_surrogate/metadata_capture.py`, `scripts/generate_run_metadata.py`) that derives
  timing/kinematics/orchestration/stability fields from existing artifacts instead of hand-typing
  them (`automate-run-metadata-capture`) — `examples/flapping_wing/run_metadata_{t3c,t3b,t2a}.json`
  and the 3 `examples/prelim_sweep_fine_pilot/run_metadata_*.json` pilot files intentionally remain
  on the older, pre-normalization hand-authored schema (not retrofitted)
- [x] Docker infrastructure with FP64 working builds
- [x] GitHub Actions CI/CD for lint/test/publish
- [x] Flow past sphere validation example (100 timesteps verified on A40)
- [x] **APEX benchmarking substance** (sphere Cd, heaving-ellipsoid self-consistency, flapping-wing
  van Veen validation) - delivered, but under separate, later OpenSpec changes (T1a-T4/T3c, see
  `docs/aerodynamics_validation/roadmap.md`) rather than under `add-apex-benchmarking` itself; that
  change's own proposal/tasks describe the pre-submission Feb 2026 state and are kept as a
  historical record of the (denied) APEX submission - see
  [add-apex-benchmarking](changes/add-apex-benchmarking/proposal.md)
- [x] **Arbitrary geometry support** - external vertex file loading + prescribed kinematics for
  flapping wing validation; archived as `add-arbitrary-geometry` once its foundational scope
  shipped and was extended by the same T2a-T4/T3c lineage
- [x] Full 27-config fine-256³ force-surrogate corpus (run on the cluster and verified in
  `add-fine-corpus-run-verification`, #100; its surrogate and figures are committed) —
  `examples/prelim_sweep_fine/generate_full_corpus.py`, committed via `add-fine-grid-corpus-full`,
  the follow-on to the 3-config `add-fine-grid-training-pilot` (GO recommendation) — reuses
  `generate_sweep()`'s default 27-point grid and `n_holdout=6`, unmodified
- [x] Fixed a wing-hinge geometry defect (root hinge collapsed to a midspan pivot in the
  git-committed base decks) dating to the 2026-07-02 axis-convention refactor; separately found and
  fixed a stale/incorrect `wing.vertex` on the coarse corpus's cluster NFS share (issue #62) that had
  been running the pre-T2a axis convention entirely; regenerated `examples/prelim_sweep/`'s decks +
  `dataset.parquet`/`surrogate/*`/`figures/*` end-to-end and `examples/prelim_sweep_fine/`'s decks
  (the fine CFD was later re-run on the corrected decks, #100); automated NFS provisioning going
  forward —
  `fix-force-surrogate-sweep-hinge`

### Not Planned
- FP32 builds - upstream IAMReX does not support; using FP64 on A100/H100 instead

### Pending
- [ ] Scaling benchmarks for the NVIDIA Academic Grant (H100) - the current grant target;
  scaling-benchmark scope originally written for APEX still applies, just against H100 hardware
- [ ] Multi-GPU / multi-node validation

## Flapping-wing boundary model

Decided (#247/#248, change `decide-boundary-model`): the production box is x [0, 8], y [-4, 8], z [0, 8], 64 × 96 × 64 cells at dx = 0.125: span isolated (not periodic), z faces open at the current positions, x faces at the current positions ([decision record](../examples/boundary_pilot/DECISION.md)); the current boundaries of every flapping-wing deck are in the [boundary model](../docs/coordinate-convention.md#boundary-model).

## Conventions

### Verification Principles

Learned from issue #92 (a 27-config cluster corpus silently truncated for 15 configs, undetected
through a full run and a green test suite):

1. **A check that reconciles an artifact only against itself cannot detect a wrong artifact.**
   No NaN, ranges sane, N configs present, coefficients consistent with forces — every one of
   these passed on the defective corpus, because they all ask "does the data agree with itself?"
   At least one check on any committed artifact must reconcile against an **external**
   reference — the manifest it was built from, or a physical invariant (e.g. a cycle-mean force
   that must be ≈0 by symmetry) — not just against its own internal consistency.
2. **A metadata field computable from the inputs alone is not evidence about a run.** `stability`
   derived solely from the deck's declared `ns.fixed_dt` asserted `stable_at_5e-4` for every
   CFL-limited config, because it never looked at what the run actually did. A field meant as
   evidence must be derived from the run's own output.
3. **A mandatory check with no recorded result is indistinguishable from one that was never
   run.** The CC-F1 field-capture check was mandatory in the submission runbook and had no
   recorded outcome anywhere in the corpus — "required" and "silently skipped" look identical
   after the fact. Every mandatory check must write its result somewhere machine-readable.
4. **Pre-register a criterion before the data that judge it exist, and say which data it
   predates.** A rule written after looking at the numbers can be bent to fit them. The settling
   check (`examples/settling_check/PREREGISTRATION.md`, #192) fixes its constants in a
   hash-pinned file merged before the runs; every run record pins that hash, and any later edit
   needs a recorded deviation. A rule tuned on earlier data predates only the new data, and the
   pre-registration says so.

### Code Style
- **Python**: Enforce with `ruff` (line-length: 88, target: py311). `E501` is ignored --
  `ruff format` owns line length, so an over-long line fails the *format* check, not the lint.
- **Rules**: E, F, I (imports), UP (pyupgrade), D (pydocstyle, **google** convention).
  `D` is enforced on `src/` and ignored under `tests/**`, so every public symbol in `src/`
  needs a google-style docstring and `D417` wants every parameter listed under `Args:`.
- **Formatting**: `ruff format`

### Commit Messages
- Use conventional commits when applicable
- Include `Co-Authored-By` for AI-assisted commits

### Docker
- Pin all dependency commits in `docker/build-args.env`
- Lint Dockerfiles with hadolint (failure-threshold: error)
- Tag format: `{precision}`, `latest-{precision}`, `{precision}-{sha}`

### Python (uv)
Use `uv` for all Python operations:
```bash
uv run python script.py
uv run pytest
uv run ruff check src/ tests/ scripts/ examples/prelim_sweep/ examples/prelim_sweep_fine_pilot/ examples/prelim_sweep_fine/ examples/settling_check/
uv run generate-wing-planform --output wing.vertex
FLY_DATA_ROOT=... uv run --frozen --group viz --group fly python -I -m mosquito_cfd.fly.checks --write  # fly loader checks -> examples/fly_data/checks.json
```

### Cluster Path Mappings
| Context | Path |
|---------|------|
| Windows (Z: drive) | `Z:\users\eberrigan\...` |
| WSL | `/mnt/hpi_dev/users/eberrigan/...` |
| Cluster | `/hpi/hpi_dev/users/eberrigan/...` |

Downloaded fruit fly data lives in the folder `fly-proving-ground` on this share, beside the
`mosquito-cfd` folder. The environment variable `FLY_DATA_ROOT` names it; it must be outside
every git work tree. Tests that read the data skip when it is unset (as in CI), and the checks
command (`python -I -m mosquito_cfd.fly.checks --write`) refuses to run without it.

`Z:` = `\\multilab-na.ad.salk.edu\hpi_dev` (mapped network drive, Salk VPN required).
Cluster data mounted on Windows via `Z:` is accessible for local Python analysis.

### Running Simulations

#### Cluster (RunAI / A40)

Use WSL with the documented pattern:
```bash
wsl -e bash -c "export KUBECONFIG=~/.kube/kubeconfig-runai-talmo-lab.yaml && /home/elizabeth/.runai/bin/runai <command>"
```
Run scripts and Argo workflow templates live in `cluster/argo/`.

#### Local Docker (A5000, skip RunAI queue)

The dev box has an **RTX A5000 (24 GB, sm_86)** with Docker Desktop GPU passthrough.
Use this for validation / convergence runs without waiting for cluster quota.

**Always use PowerShell** — git-bash (MSYS) mangles `/opt/...` paths to
`C:/Program Files/Git/opt/...`.

```powershell
docker run --rm --gpus all `
  -v "c:/repos/mosquito-cfd/examples/flapping_wing:/workspace" `
  ghcr.io/talmolab/mosquito-cfd:fp64 `
  bash /workspace/<run_script>.sh 2>&1 | tee examples/flapping_wing/sim-<label>.log
```

**A5000 arena cap** — the value of `amrex.the_arena_init_size` is in **bytes** (AMReX reads it as
a `Long`; `AMReX_Arena.cpp:419` in the pinned image). Pass `amrex.the_arena_init_size=12884901888`
(12 GiB): AMReX's default is ¾ × VRAM, about 18 GiB on a 24 GB card, which has run out of memory
here, and the fine runs' observed high-water is about 8 GB. An earlier note said "18 (value is in
GiB)", and A40 runs used "28". Those values were 18 and 28 bytes, so they set no real
preallocation.

**CFL mechanism (corrected) and the `ns.cfl` fix** — `ns.fixed_dt` is a **ceiling**, not an
enforced value: `NavierStokesBase.cpp`'s `estTimeStep()` returns `factor*fixed_dt` early
(line ~1503/1517) when `fixed_dt > 0`, but `ns.cfl` independently limits the realized step via
`predict_velocity` → `computeNewDt` (`NavierStokesBase.cpp:1114`), and can push it *below*
`fixed_dt` on a finer grid. This supersedes an earlier note in this file (and in the archived
`add-wing-fine-grid-convergence` design doc §D6) that described `ns.fixed_dt` as overriding
`ns.cfl` "regardless" — that belief is the documented root cause of issue #92 (15 of 27
fine-256³-corpus configs CFL-limited, 9 truncated mid-wingbeat, undetected through a full run and
a green test suite). See `add-fine-corpus-run-verification`'s `design.md` D1 for the full source
trace.

Two mitigations, depending on the goal:
- **Lower `ns.fixed_dt`** (e.g. `inputs.3d.convergence_fine`: `ns.fixed_dt=0.00025` +
  `max_step=4000` for a stable 1-wingbeat local run — see
  `examples/flapping_wing/t3c_run_local.sh` for the full override set). Right for a one-off local
  convergence check where the timestep itself isn't load-bearing elsewhere.
- **Raise `ns.cfl`** so the *validated* `ns.fixed_dt` binds again (the fix chosen for the
  27-config fine corpus: `0.3 → 0.6`, threaded as an opt-in per-config deck key — see
  `force_surrogate.sweep.render_inputs`'s `cfl` parameter). Right when the corpus must stay at
  the already-validated timestep, since it doesn't change what every other config already runs
  at.

**Local stability probe (de-risking a `ns.cfl`/`ns.fixed_dt` change before spending cluster GPU
time, ~25 min/case, no cluster quota):**
1. Pull the **exact image digest** the corpus of interest actually ran on (from any of its
   `run_metadata_<config>.json`'s `docker_image` field) — never the `:fp64` tag, which moves.
   Verify `docker inspect --format '{{json .Config.Labels}}'`'s
   `com.mosquito-cfd.iamrex-commit` matches `docker/build-args.env`.
2. Run a **control** first, at the corpus's committed value, on the same deck/geometry. Confirm
   it reproduces the corpus's own committed force CSV **bit-exactly** (`max |time diff| == 0`,
   identical dt series, `Fx`/`Fz` correlation `1.00000000`) before trusting anything from the
   variant run — this also confirms the CFD is bit-reproducible across GPU models (e.g. cluster
   A40 → dev A5000), which is what makes the comparison meaningful.
3. Vary the one parameter under test (e.g. `ns.cfl`) and compare: dt held at nominal (no
   CFL-reduced steps), no NaN/Inf, `|u|max` bounded (not growing), and force agreement with the
   control outside the impulsive-start transient.
4. Use the A5000 arena cap above; two cases cannot run concurrently at that cap.
5. **A local probe of the startup transient alone is not sufficient evidence for a full
   multi-day corpus decision** — it does not exercise stroke reversals, where wake-capture
   effects can produce a higher peak velocity than the impulsive start. Run at least one full
   config to completion (a small fraction of the total cost) as a mandatory precondition before
   committing to the full re-run.

**Image staleness check** — the local fp64 image must be at IAMReX commit `f93dc794`
(T2a 3D d_nn fix). Verify before a long run:
```powershell
docker run --rm ghcr.io/talmolab/mosquito-cfd:fp64 git -C /opt/cfd/IAMReX log --oneline -1
```
If stale, rebuild: `docker build -f docker/Dockerfile.fp64 -t ghcr.io/talmolab/mosquito-cfd:fp64 .`

#### Quick validation example (Docker)
```bash
# Inside container (bash)
cd /opt/cfd/IAMReX/Tutorials/FlowPastSphere
mpirun --allow-run-as-root -np 1 ./amr3d.gnu.MPI.CUDA.ex inputs.3d.flow_past_sphere max_step=100

# Output to mounted workspace
mpirun --allow-run-as-root -np 1 ./amr3d.gnu.MPI.CUDA.ex inputs.3d.flow_past_sphere \
  amr.plot_file=/workspace/plt \
  amr.check_file=/workspace/chk \
  max_step=100
```

### Field Surrogate Reader (Stage 2)

`src/mosquito_cfd/field_surrogate/` turns AMReX plotfiles into training input for the future
Stage-2 encoder (`docs/field_surrogate/roadmap.md`, row F2). `snapshot.py` holds the
repository's **single Eulerian-box covering-grid read path**, `read_field_snapshot`, returning
an immutable `FieldSnapshot` -- arrays are non-writable **and own their data**, since marking a
view read-only would leave its base reachable and writable -- (dense FP64 arrays in code units, cell-center coords, `dx`, the
plotfile's physical `time`, plus `source`/`max_level` provenance and, for corpus snapshots,
`config_id`/`step`/`git_commit`/`docker_image`) with a `PointCloud` view for
point-cloud encoders. `corpus.py` addresses plotfiles by `(config_id, step)` against a
caller-supplied root -- the real corpus lives on cluster NFS, not in the repo -- and
`domino_adapter.py` emits DoMINO's volume-half keys.

Conventions that are load-bearing rather than stylistic:

- **`yt` is imported inside the reader, never at module scope**, and
  `field_surrogate/__init__.py` imports none of its submodules. An eager re-export of
  `FieldCorpus` would pull `pandas` into every `benchmarks.stress_integral` import and arm a
  `benchmarks -> field_surrogate -> force_surrogate -> benchmarks` cycle. Import submodules
  directly.
- **`benchmarks.stress_integral.extract_eulerian_box` stays the entry point for every in-repo
  caller** and is not to be bypassed (the `force-surrogate` spec's CC-F1 requires it, and tests
  replace it as a module global). It is a thin wrapper over `read_field_snapshot`, so it inherits
  the reader's region rule and argument validation (`add-field-surrogate-reader` design.md D1),
  including its `lo > hi` rejection (`harden-field-corpus-requests` D1).
- **Multi-level plotfiles are refused**, naming the still-open CC-F3 AMR decision. Reading
  level 0 alone would silently return coarse data and discard the refined patches.
- **A corpus snapshot is identified by `(config_id, step, run_id)`, not by `source`.**
  - `FieldCorpus.snapshot` copies `run_id`, `git.commit` and the `<repo>@sha256:` `docker_image`
    from the `run_metadata.json` the pod wrote into the run directory. It validates them strictly,
    before reading the plotfile, and never fabricates them.
  - `git_commit` is the mosquito-cfd repository commit the pod recorded. The solver build is pinned
    by the image digest.
  - A run without a valid `run_metadata.json` cannot produce a corpus snapshot. That includes a run
    whose `status` is not `completed` and one built from a dirty tree. A record with no `git.dirty`
    is accepted only in the exact baked-commit shape `{commit, source: "docker-image-build-arg"}`
    (#234).
  - Every tracked `*run_metadata*.json` has a pinned verdict in `EXPECTED_VERDICTS`
    (`tests/test_provenance_missing_dirty.py`). Committing a new run record means adding its row
    there; the test fails until it has one.
  - `source` is `Path(...).absolute().as_posix()`, a per-host locator only: the same bytes are
    spelled differently from Windows, WSL and the cluster.
  - `FieldCorpus.snapshot` and `to_domino_volume` refuse zero-cell snapshots;
    `read_field_snapshot` still returns them.
- **Snapshots pickle**, so a `DataLoader` worker can return one. Their arrays are re-frozen and
  own their data on receipt.
  - The receiver briefly holds about 2× the snapshot's field bytes: 768 MiB of arrays for a full
    256x128x256 six-field domain. For full-domain training, send tensors or point clouds from the
    worker instead.
  - A non-`float64` array, which only a hand-built snapshot can hold, cannot be pickled.
  - With `batch_size >= 1`, torch's `default_collate` cannot batch snapshots, so pass a
    `collate_fn`.
  See OpenSpec change `harden-field-reader-pre-f3`.

The DoMINO adapter is deliberately partial: stock DoMINO is a geometry->fields surrogate, so
`volume_fields` is a training *target*, and the geometry-half keys (`geometry_coordinates`,
`sdf_*`, `surface_mesh_*`) are absent rather than zero-filled -- they are F3's work. See
OpenSpec change `add-field-surrogate-reader` (`design.md` D4, D6, D10).

### Surrogate Comparison Bench (F3a)

`src/mosquito_cfd/surrogate_bench/` scores force-surrogate families on one shared set of 14 splits
over the fine 3×3×3 corpus. The splits are interpolation (the shipped 21 + 6), the 6 grid faces, 6
random-18-configuration controls and `control:e4_seed0`. Every MLP entry runs the 5 seeds in
`BENCH_SEEDS`. The six entries are:

- `mlp_h1`, the shipped Track B MLP;
- `mlp_h3`, the same MLP with three phase harmonics (`train_surrogate.py --phase-harmonics`; the
  default of 1 leaves the shipped model unchanged);
- `mlp_w256d5` and `mlp_w256d5_h3`, the same two at width 256 and depth 5 (#195). With `mlp_h1` and
  `mlp_h3` they form a 2 × 2 of model size by phase harmonics, meant to show, descriptively, how
  much of a gain comes from the phase input and how much from size. They are bench-only and use
  the shipped learning rate untuned; the bench spec defines them and design D8 says what the
  2 × 2 can and cannot show;
- `ridge`, a Fourier × polynomial ridge reference whose `(H, d, α)` is picked by leave-one-out CV
  under the one-standard-error rule;
- `ridge_fixed`, the same ridge at `(16, 3, 1e-6)`.

The ridge is bench-only, not a shipped surrogate. Results are skill over each split's phase-only
baseline, which is not compared across splits, plus a provisional per-component hover-gate verdict
against measured CFD yardsticks. Claims are limited to interpolation and extrapolation to a held-out
outer layer of the grid, on the unsettled 2-beat corpus with generic sinusoidal kinematics (#142).

`scripts/run_surrogate_bench.py` is the driver. It takes the flags `--dataset`, `--coarse-dataset`,
`--out-dir`, `--docker-digest` (`<repo>@sha256:<64 hex>`), `--timestamp` (required),
`--device`, `--entries`, `--epochs` and `--allow-dirty`.

- `--allow-dirty` is bench-specific: without it, a dirty tree, or one whose state git cannot report,
  is refused. With it, the metadata records `dirty: true`.
- Every refusal exits non-zero before anything is written, and every check that depends only
  on the data runs before the first fit. The five artifacts are written atomically.
- `--docker-digest` must match the `docker_image` recorded by the `run_metadata.json` beside the
  fine dataset; `run_metadata.json` also records the coarse corpus's sha256 and image.
- The MLP entries need the `train` group; on Windows they run under WSL2, as the shipped surrogate's
  training did. The figure needs `viz`.
- `--entries ridge,ridge_fixed` needs no torch, so a ridge-only run works on CPU anywhere.
- Entries run in the order listed above whatever order `--entries` gives. `run_metadata.json`
  records `mlp_hyperparameters`: the `hidden`, `num_layers`, `lr` and `phase_harmonics` passed to the
  trainer for each MLP entry that ran, and `mlp_architecture`: the MLP class and the pinned
  `MLP_ARCHITECTURE` arguments every entry shares (`null` for a ridge-only run; #199).

The committed results are in `examples/prelim_sweep_fine/bench/`, beside a three-harmonic surrogate
in `surrogate_h3/` and its evidence figure in `figures_h3/`; the fine README's bench section reads
them. `tests/test_surrogate_bench_committed.py` recomputes the summary from `results.parquet` and
the splits and ridge rows from the dataset on CPU (`SURROGATE_BENCH_DIR` points it at a scratch
run instead). Its exact `mlp_h1` / `interpolation` regression against the shipped `metrics.json`
holds only on the shipped run's host (talmo-lab-02 under WSL2), with the same GPU driver, `torch`
and `physicsnemo` versions, and with `mlp_h1` / `interpolation` fitted first in the process; the
test asserts the recorded host, driver and versions first. See OpenSpec change
`add-surrogate-comparison-bench`.

### Visualization Tooling

`src/mosquito_cfd/visualization/` (`wing_render.py` shared marker/outline transform helpers,
`flow_video.py` generalized CFD-field video builder, `kinematics_video.py` cluster-free
kinematics preview) plus `src/mosquito_cfd/force_surrogate/comparison_figure.py`
(the real-data coarse-vs-fine force-surrogate figures). All rendering/figure
functions install via the optional `viz` dependency group (`scipy`, `scikit-image`,
`imageio-ffmpeg`) — CI installs it (`uv sync --frozen --group viz --group fly`); a local dev-host checkout
needs the same flag to import these modules. Thin `argparse` CLI drivers live in `scripts/`.

See OpenSpec change `add-visualization-tooling` (`design.md` D3) for the two documented
hinge-caveat cases (as-run vs. corrected-for-display) that `make_flow_video.py`/
`make_kinematics_video.py` accept via `--hinge`/`--center` overrides.

```bash
# One CFD-field video (wake-slice | combined-3d | lev-3d | zvelocity-3d)
uv run python scripts/make_flow_video.py \
    --plotfile-dir Z:/users/eberrigan/mosquito-cfd/examples/flapping_wing/t3c-fine \
    --field-mode wake-slice \
    --center 4.0 2.0 4.0 --hinge 4.0 0.5 4.0 \
    --stroke-amp-deg 70.0 --pitch-amp-deg 45.0 --frequency-fstar 1.0 \
    --label t3c-fine \
    --out-dir examples/prelim_sweep_fine/figures \
    --docker-digest ghcr.io/talmolab/mosquito-cfd@sha256:<64hex> \
    --timestamp 2026-08-12T00:00:00+00:00

# Cluster-free kinematics preview (no plotfile, no CFD run)
uv run python scripts/make_kinematics_video.py \
    --config s45_f115_p60 --corpus-dir examples/prelim_sweep_fine \
    --hinge 4.0 0.5 4.0 \
    --label s45_f115_p60 \
    --out-dir examples/prelim_sweep_fine/figures \
    --docker-digest ghcr.io/talmolab/mosquito-cfd@sha256:<64hex> \
    --timestamp 2026-08-12T00:00:00+00:00

# Coarse-vs-fine force-surrogate figures (skill_ranges | error_histograms |
# cycle_mean_r2_diagnostic), one per call: the regeneration recipe is in
# examples/prelim_sweep_fine/README.md, "Comparison figures" (render into a scratch dir,
# then copy the files in).
uv run python scripts/make_coarse_vs_fine_figures.py --help
```

**Mid-sweep partial-corpus check and the full submission runbook now live in
`.claude/commands/submit-cluster-sweep.md`** (Steps 0–5, plus "After the Sweep Completes"'s
mandatory post-run acceptance gate) — this note previously duplicated that procedure and drifted
out of sync with it (its own `stability == "stable_at_5e-4"` check was unfalsifiable at 256³ once
`ns.cfl` could CFL-limit a run below the deck's declared `ns.fixed_dt`; see
`add-fine-corpus-run-verification` #93). Do not re-duplicate the procedure here; consult the
runbook directly. Before submitting at all, also cluster-freely check wing geometry itself with
`scripts/make_wing_phase_diagnostic.py` (no cluster run needed) as an even earlier, zero-cost gate.

**Weekly subgroup report:** `/weekly-report` (`.claude/commands/weekly-report.md`) drafts the
Monday report and builds its PowerPoint deck in the vault, with tested helpers in
`src/mosquito_cfd/weekly_report.py`, `src/mosquito_cfd/weekly_report_deck.py` and
`scripts/weekly_report.py`. These write the slide plan `deck.json`; the vault's house-style
helper (`<vault root>/deck-style/`, a Node package) draws the deck from it, and PowerPoint checks
the deck against the plan. The procedure lives in the command file only.

## References

### Scientific
- van Veen, W.G., et al. (2022). "The unsteady aerodynamics of insect wings with rotational stroke accelerations." *Journal of Fluid Mechanics*, 936, A3. [DOI:10.1017/jfm.2022.31](https://doi.org/10.1017/jfm.2022.31)

### Technical
- [IAMReX GitHub](https://github.com/ruohai0925/IAMReX)
- [AMReX Documentation](https://amrex-codes.github.io/amrex/)
- [ALCF APEX Proposal Requirements](https://www.alcf.anl.gov/science/apex-proposal-requirements-and-submissions-instructions)

### Issue Tracking
- [IAMReX #59: FP32 compilation bug](https://github.com/ruohai0925/IAMReX/issues/59) - maintainer confirms no single precision testing