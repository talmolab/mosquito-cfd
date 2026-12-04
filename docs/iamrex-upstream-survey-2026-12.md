# IAMReX upstream survey, 2026-12-02

A dated snapshot of how our IAMReX fork relates to upstream IAMReX. It was written to inform the fix for [#142](https://github.com/talmolab/mosquito-cfd/issues/142) (prescribed wing kinematics). It is not kept current: check the commits below against the repositories before relying on it.

Method: read-only. Everything here comes from `git` history of the fork and of upstream, the files at the cited commits, and the public GitHub pages of `ruohai0925/IAMReX`, `ruohai0925/amrex` and `ruohai0925/AMReX-Hydro`. Nothing was built or run. Where a statement is an inference from reading code, it says so. "Not found" means a search found nothing, not that the thing does not exist. One item (section 8, time level) was checked on 2026-12-03 against the output of a run that already existed. Paths that start with `docker/`, `examples/` or `src/` are in this repository; other source paths are in IAMReX.

Commits referred to throughout:

| Name | Commit | Date |
|---|---|---|
| Our fork (pinned) | `f93dc794` on `feature/arbitrary-geometry` of `talmolab/IAMReX` | 2026-07-01 |
| Merge-base with upstream `development` | `bbd155ef` | 2026-02-19 |
| Upstream `development` tip | `3f2797ec` | 2026-12-01 |
| Upstream latest release | `v1.4` (`22d89172`, on a release branch; same tree as `development` commit `c199d6fa`) | 2026-11-04 |

---

## Summary

### What upstream offers that is relevant to #142

[#142](https://github.com/talmolab/mosquito-cfd/issues/142) concerns our fork's own kinematics. Upstream has no equivalent feature, and nothing upstream conflicts with a fix in our fork.

- Upstream's prescribed rigid-body motion is constant in time. A rigid body moves with a constant velocity and constant angular velocity read from the inputs file (`velocity_*`, `omega_*`, with `TL*`/`RL*` flags), and it rotates about its own centre. There is no hinge, no user-defined function, no tabulated input and no Fourier-series input.
- Upstream added time-varying prescribed deforming surfaces in v1.3: two "fin" types, `geometry_type = 3` (twisting fin) and `geometry_type = 4` (transverse travelling wave), each a single sinusoid (upstream PR 86, commit `1d1b2915`). The twisting fin rotates about its root edge about one axis; neither type expresses rotation about more than one axis, a pitch offset, a general planform or a multi-harmonic waveform.
- The fins are an open thin surface with prescribed analytic marker motion, which makes them the closest upstream feature to our wing.
- Upstream numbers its fins `geometry_type = 3` and `4`. Our fork uses `geometry_type = 4` for the vertex-file wing. The two live in different source files, so nothing breaks today.

### How far our fork has drifted

- Our fork is 12 commits ahead of the merge-base (789 lines added, 37 removed, 5 files). Upstream is 113 commits ahead (301 files).
- Textually the drift is small. A dry-run merge gives one conflicting file, `Source/DiffusedIB.cpp`, with two small mechanical hunks.
- Structurally the drift is larger. IAMReX has two immersed-boundary implementations: a serial one (`DiffusedIB.cpp`) and a parallel one (`DiffusedIB_Parallel.cpp`, selected with `PARTICLE_PARALLEL = TRUE`). Our fork changes only the serial one, and our Docker build compiles the serial one. Since the merge-base, upstream's immersed-boundary (IB) feature work has gone into the parallel one (1,526 lines changed); the serial one has 115 lines changed, 15 ignoring whitespace. Fins, quaternion orientation, the RKPM (reproducing kernel particle method) path and the GPU optimization exist only in the parallel variant. The RKPM marker-file reader predates the merge-base; the RKPM tutorial and tool, and its support for translation and rotation, are new since it.
- Our pinned AMReX and AMReX-Hydro commits still exist. They are 885 and 28 commits behind the tips of `ruohai0925/amrex` and `ruohai0925/AMReX-Hydro`.
- By reading the code (nothing run), the two variants use the same forcing algorithm for a single body. They differ in the default delta kernel (matchable with `delta_type = 0`), the time level of the body, how marker velocities and marker weights are computed, and whether the level-set pass runs, so results would not be bit-comparable (section 8). The parallel variant has no vertex-file geometry type, so this compares our wing with upstream's fins.

---

## 1. What changed upstream since the fork diverged

### Merge-bases

`git merge-base f93dc794 upstream/<branch>`:

| Upstream branch | Tip | Merge-base | Upstream ahead | Fork ahead |
|---|---|---|---|---|
| `development` | `3f2797ec` 2026-12-01 | `bbd155ef` 2026-02-19 | 113 | 12 |
| `release/v1.4` | `45db9f1c` 2026-11-04 | `bbd155ef` | 95 | 12 |
| `chore/citation-v1.4` | `8a6b1ab7` 2026-11-04 | `bbd155ef` | 96 | 12 |
| `feature/oss-health`, `feature/zenodo-doi` | 2026-11-04 | `bbd155ef` | 93 | 12 |
| `docs/ls2d-crosscheck`, `feature/massfix-band-and-phase-volume`, `fix/mass-fix-delta-support` | 2026-08-25 | `bbd155ef` | 48–52 | 12 |

Housekeeping branches and one branch last updated in 2025 are left out of the table. Several of the listed branches are a few commits ahead of `development` by ancestry. Those commits are earlier copies of changes that `development` holds under other hashes after squash merges; by content, none carries IB or kinematics work that `development` lacks. The `development` branch of `talmolab/IAMReX` sits exactly at the merge-base `bbd155ef`.

The merge-base commit is "fix some compilation issues using floating numbers on gpus", the fix for the FP32 issue we reported upstream (issue 59 on `ruohai0925/IAMReX`).

Overall upstream diff `bbd155ef..3f2797ec`: 301 files, +112,304 / −1,374. Most of the volume is data and tools (`Tools/ls2d-crosscheck/out_archive/`, RKPM fixtures, `Transolver_v2/`). `Source/` is about 11% of changed files.

Releases since the merge-base: v1.1 (2026-08-02), v1.2 (2026-08-07), v1.3 (release published 2026-10-30; the tag points at the 2026-10-26 commit `fe3951b7`), v1.4 (2026-11-04). See `RELEASE_NOTES`.

### Immersed boundary (DiffusedIB and particles)

Commits are grouped by topic across the tables below; whitespace-only and some refactoring commits are not listed. Dates are author dates. Several of the commits below arrived together in upstream PR 101 ("Add RKPM support for single-particle translation and rotation", merged 2026-11-22).

Parallel variant, `Source/DiffusedIB_Parallel.cpp` (1,526 lines changed):

| Commit | Date | Message |
|---|---|---|
| `ec3ddff7` | 2026-03-14 | Remove incorrect Vcell factor from RKPM Euler force spreading |
| `7f771a1d` | 2026-03-11 | trying to fix the unsymmetrical coefficient bug |
| `2d4c513f` | 2026-06-09 | trying to fix the non-zero CT issue |
| `2c419bb4` | 2026-08-07 | Rename DiffusedIB_Parallel.h to DiffusedIB_Parallel.H (upstream PR 71) |
| `a182a3ea` | 2026-08-07 | Phi calculation only for sphere particles (upstream PR 69) |
| `93ea51ac` | 2026-08-16 | fix wrong force data in csv (upstream PR 76) |
| `c1d7a7fb` | 2026-09-25 | fix id out of bound (upstream PR 85) |
| `4b153c52` | 2026-10-11 | fix 2 bugs (upstream PR 88, "fix redistribution bug") |
| `71f47f58` | 2026-11-10 | fix Vp calculation for ellipsoid (upstream PR 98) |
| `c900d112` | 2026-09-28 | update RKPM for particle translation |
| `03458087` | 2026-10-23 | add rotation with RKPM |
| `6bcde881` | 2026-11-19 | add non-uniform eulerian cell volume calculation |
| `c941a18a` | 2026-11-19 | add orientation initialization |
| `26f99f11` | 2026-11-20 | unify uhlmann and non-uhlmann particle motion update |
| `d7d8e08d` | 2026-11-20 | restore orientation when restart |
| `2e2ef2c7` | 2026-11-23 | fix AMR sum_u and sum_t sync (upstream PR 102) |

Serial `DiffusedIB.cpp` (115 lines changed), in most rows together with the parallel file. Of the two IB files, `840ffee1` touches only the serial pair:

| Commit | Date | Message |
|---|---|---|
| `90dbfaf9` | 2026-03-07 | Fix codespell and style CI failures: tabs, trailing whitespace, and spelling |
| `f9cc8c8f` | 2026-08-07 | Validate ellipsoid semi-axes in calculate_phi_nodal (upstream PR 72) |
| `c3fc53b9` | 2026-08-07 | Bound the ellipsoid level set denominator so the centre survives FP32 (upstream PR 73) |
| `e6cf60a8` | 2026-08-08 | Reject unsupported geometry_type instead of silently ignoring it (upstream PR 75) |
| `e62f4040` | 2026-08-07 | Correct the calculate_phi_nodal comment |
| `840ffee1` | 2026-11-04 | Bump copyright year to 2026 in SPDX headers |

`e6cf60a8` describes the two files as "the serial and PARTICLE_PARALLEL variants, which are near-duplicates of the same immersed boundary code." The variant is chosen in `Source/Make.package:46-53` and `Exec/Make.IAMR:44-45`.

### Moving or prescribed body motion; kinematics input

| Commit | Date | Message |
|---|---|---|
| `1d1b2915` | 2026-09-16 | Add prescribed 3D fins to parallel IBM |
| `9753f129` | 2026-10-02 | Merge upstream development and adapt prescribed 3D fins |
| `fe3951b7` | 2026-10-26 | Merge of upstream PR 86 |
| `d56334c3` | 2026-10-22 | add prescribed velocity mode for non-spheres |
| `70895dd0` | 2026-11-04 | Document prescribed traveling-wave fin kinematics (geometry_type 3/4) |

`d56334c3` adds a quaternion `orientation` per body, rotates the ellipsoid level set and RKPM markers by it, and integrates it from the (constant) angular velocity.

### Geometry input

- `geometry_type` in upstream: 1 = sphere, 2 = ellipsoid in both variants; 3 and 4 = fins in the parallel variant only. The serial variant aborts on anything other than 1 or 2 (`Source/DiffusedIB.cpp:192-193` at `3f2797ec`; `Source/DiffusedIB.H:69` comment "any other value aborts").
- RKPM marker files (parallel variant, `RKPM = 1`; the reader predates the merge-base): marker positions and interpolation weights are read from `rkpm_mappings.id` and `rkpm_mappings.lag` (`DiffusedIB_Parallel.cpp:671-676`, readers at `:2104` and `:2156`). The files come from a Python tool, `Tools/RKPM_weight/main.py`, which takes "the Lagrange point distribution file you provide" (`Tutorials/RKPM/README.md`). The RKPM path currently supports one body (`DiffusedIB_Parallel.cpp:839`, "RKPM translation currently supports exactly one particle").
- Marker generators (`e8fcd9f8`, `c0c84854`, upstream PR 101) and a marker-area fix (`13143cae`, upstream PR 103) in `Tools/RKPM_weight/`.

### GPU / performance

| Commit | Date | Message |
|---|---|---|
| `dccf1ae9` | 2026-07-19 | add BL_PROFILE lines |
| `b81bedfc`, `5dc4f742` | 2026-08-07, 08-09 | tmp: optimize particle reduce method / reduce particle by atomic |
| `1d1d08cf` | 2026-09-24 | Merge of upstream PR 83, "GPU weak scaling optimization" |
| `8de203f7` | 2026-09-13 | fix device function access control by nvcc |

All in the parallel variant except `8de203f7`, which changes `Source/NavierStokes.cpp` and so is also compiled into a serial build. New keys `reduce_method`, `pvf_method`, `sync_diag` (`DiffusedIB_Parallel.cpp:2650-2652`).

### Build system and CI

| Commit | Date | Message |
|---|---|---|
| `5b9a897a` | 2026-03-07 | Simplify CI tests: reduce from 9 to 3 cases for faster runs |
| `cf51d3cf` | 2026-08-02 | Remove dead GCC, CUDA, HIP and SYCL workflows |
| `19df197f` | 2026-08-02 | Speed up test_IAMReX and stop Draft PDF failing on tags |
| `9fd7b8d3` | 2026-09-24 | Fix CI failures: codespell false positive and non-MPI build error (upstream PR 82, "Make MPI support optional with AMREX_USE_MPI guards") |
| `3624b444` | 2026-10-22 | add semicoarsening param (upstream PR 89) |

### Tests, tutorials, tools, docs

- Tutorials added: `Tutorials/RKPM/` (`4c87287c`), `Tutorials/Jang_E2830Re03p65/` (`2d4c513f`), `Tutorials/fin3d/` and `Tutorials/fin3d_pure_wave/` (`1d1b2915`). A shear-flow initial condition was added in `Source/prob/prob_init.cpp` (`121da06b`).
- Tools added: `Tools/RKPM_weight/` (`4c87287c`; refactoring, unit tests and vectorization in `205796ef`, `d93f08ad`, `9e5c8350`), ML weight backend and MPMD transport (`3dc4e38e`, upstream PR 81), `Tools/multiFabConverter/` (`2ed4d4f0`), `Tools/ls2d-crosscheck/` (`57f82576`), `Transolver_v2/`.
- Level set: `e857ae2f` (mass_fix delta support), `08d2f972` (`ns.epsilon_massfix`).
- LES: `7e7eba92` "Fix LES strain-rate contraction and SGS density scaling" (upstream PR 87).
- Project health (2026-11-04): `a94c5022` (LICENSE, CODE_OF_CONDUCT, SECURITY, templates; upstream PR 91), `52b4b6a7` (Zenodo DOI), `c199d6fa` (release notes), `38bc9e87` (CITATION.cff v1.4).

---

## 2. Does upstream now cover what we added?

Our fork's changes (`git diff bbd155ef f93dc794`): `Source/DiffusedIB.cpp` (+260/−37), `Source/DiffusedIB.H` (+2), and three new files, `Source/ExternalGeometry.H` (202 lines), `Source/VertexFileReader.H` (128), `Source/WingKinematics.H` (197). All in the serial variant.

| Our feature | Upstream status | Detail |
|---|---|---|
| Arbitrary geometry from vertex files | **Partial, different approach** | Upstream has no vertex-file reader in the direct-forcing path (no match in any case for `vertex` or `geometry_file`, and no STL reader, in `Source/DiffusedIB*` at `3f2797ec`). The only user-supplied marker cloud is the RKPM path: parallel variant, one body, weights precomputed by a Python tool. Fins are generated analytically from `fin_length`, `fin_span`, `fin_n_chord`, `fin_n_span`, not read from a file. |
| Prescribed flapping/pitching kinematics | **Nothing equivalent** | Upstream has constant rigid-body velocity/rotation about the body centre, and two analytic fin waves. No stroke/pitch/deviation Euler-angle motion. |
| Force output (IB_Particle CSV) | **Same in serial; diverged in parallel** | Serial header is unchanged from the merge-base: 29 columns (`DiffusedIB.cpp:1045` at `3f2797ec`, `:1250` at `f93dc794`). Parallel header gained `qw,qx,qy,qz`, 33 columns (`DiffusedIB_Parallel.cpp:2316`). Fins write a separate `IB_Fin_<id>.csv` with `step,time,phase,Fx,Fy,Fz,Mx,My,Mz` (`:2282-2307`). Our fork did not change the CSV writer. |
| Hinge / moment handling | **Nothing equivalent** | No match for `hinge` or `pivot` in upstream `Source/DiffusedIB*` or the docs. Upstream rotates about the body centre `location` (`DiffusedIB_Parallel.cpp:1246-1249`). In our fork the `hinge_x/y/z` keys set the kinematic pivot (`ExternalGeometry.H:37`; read at `DiffusedIB.cpp:1496-1498`, copied at `:499-503` and used as the pivot in `WingKinematics.H:113-133`); the moment arm in the force sum is marker minus `kernel.location` (`DiffusedIB.cpp:804` at `f93dc794`), code our fork did not change. |
| DiffusedIB 3D d_nn fix | **Nothing equivalent; conceptually parallel for fins** | Our fork sets `dv = h · d_nn²` (`2e9a851c`), with d_nn the mean nearest-neighbour distance over a sample of up to 200 markers, made three-dimensional in `98d46a62` (`DiffusedIB.cpp:533-565`). Upstream has no `d_nn` (no match in `Source/`). For fins, upstream uses the same idea from known spacing: `dv = h · (fin_length/(n_chord−1)) · (fin_span/(n_span−1))` with half weights on edges (`DiffusedIB_Parallel.cpp:780-782`, `:113-118`). |

Other fork commits with no upstream counterpart: pinned-memory marker storage (`656602b1`), `Gpu::copy` and `phi_nodal` for type 4 (`1658f566`), wing surface velocity in the force computation (`69ac6354`), clearing `g_external_geometries` before AMReX finalize (`7ece065d`).

**Same value, different meaning:** `geometry_type = 4`. Ours: vertex-file geometry (serial variant, `DiffusedIB.cpp:190, 495, 614`). Upstream's: transverse travelling-wave fin (parallel variant, `DiffusedIB_Parallel.cpp:134-149`; `DiffusedIBM.rst:121-144`).

---

## 3. Kinematics specifically

### What upstream supports

1. **Rigid-body prescribed motion** (both variants). Per-body constant `velocity_x/y/z` and angular velocity `omega_x/y/z` (Ω below), with flags `TLX/TLY/TLZ` and `RLX/RLY/RLZ`: 0 = held at zero, 1 = prescribed (value kept), 2 = free (`DiffusedIB_Parallel.cpp:1706-1747`). Target marker velocity is `U + Ω × (X − X_centre)` (`:1246-1252`; docs `DiffusedIBM.rst:104-119`). At the tip, the parallel variant also tracks a quaternion orientation, initial value from the `orientation` key (`:2655`), advanced from Ω each step (`:886-935`, `:1748`). No code makes velocity or Ω a function of time: time enters a `sin`/`cos` only in the fin evaluator.
2. **Prescribed fins** (parallel variant only; `DiffusedIBM.rst:121-144`; `DiffusedIB_Parallel.cpp:104-151`). In the formulas below s is the position along the fin, L its length, A the amplitude, f the frequency, λ the wavelength, n the wave number and ψ the fin's phase offset. The keys are as documented in `DiffusedIBM.rst:121-144`:
   - `geometry_type = 3`, twisting fin: twist(s,t) = A sin(2πft − 2πs/λ + ψ). Keys `fin_amplitude_deg`, `fin_frequency`, `fin_wavelength`, `fin_phase`.
   - `geometry_type = 4`, transverse wave: y = A sin(2πns/L − 2πft + ψ). Keys `fin_wave_amplitude`, `fin_wave_number`, `fin_frequency`, `fin_wave_phase_deg` (per fin) or `fin_phase`.
   - Geometry keys `fin_length`, `fin_span`, `fin_n_chord`, `fin_n_span`. Example: `Tutorials/fin3d/inputs.3d.fin:83-123`.
   - Marker positions and velocities are analytic. Fins are excluded from the six-degree-of-freedom (6-DOF) solve, the particle volume fraction, collisions and RKPM (RKPM `:664-669`; 6-DOF `:1672`; volume fraction `:1571-1575` and `:1812`; collisions `:851-858`). Docs: "Both kinematics are incompatible with RKPM markers, the free-motion solve below, and the rigid-body collision model, since an open surface has no enclosed volume" (`DiffusedIBM.rst:144`).

### Configuration

- Inputs: the block named by `particle.input` (`DiffusedIB_Parallel.cpp:2612-2655`).

### Could upstream express what #142 needs?

- **Pitch passing through vertical at reversal:** not available. Rigid bodies have constant Ω about their centre; the fins move about one axis. Not found: any offset, reversal or Euler-angle sequence.
- **A measured wingbeat as Fourier coefficients:** not available. Each fin wave is one sinusoid with one amplitude, frequency and phase. Not found: any coefficient array, table reader or user-function hook for body motion. Upstream issue 95 proposes a ParmParse switch for user-supplied *fluid body forcing* in `NS_getForce.cpp`; it is unrelated to body kinematics.
- **Rotation about a hinge:** the twisting fin rotates about its root edge about one axis. Rotation about a hinge about more than one axis, for a general planform, is not available (section 2).

### Our fork today, for comparison

- Waveform hard-coded in `WingKinematics.H:58-75`, with ω = 2πf the wingbeat angular frequency: φ = φ₀ sin(ωt), α = α₀ cos(ωt), θ = θ₀ sin(2ωt), rotation `Rz(φ)·Ry(α)·Rx(θ)` about the hinge (`:86-133`).
- Keys read: `kinematics_frequency`, `kinematics_stroke_amp`, `kinematics_pitch_amp`, `hinge_x/y/z`, `do_prescribed_motion`, `geometry_file` (`DiffusedIB.cpp:1495-1502`). The keys `kinematics_deviation_amp` and `kinematics_phase_lead` are read only by a function that nothing calls (`ExternalGeometry.H:89-90`), as [#142](https://github.com/talmolab/mosquito-cfd/issues/142) notes; the phase lead would have no effect anyway, because `ComputeEulerAngles` uses `cos(ωt)` directly (`WingKinematics.H:71`).
- There is no pitch-offset key. By reading the code, a constant pitch offset could come only from a vertex file pre-rotated about the span axis through the hinge, which works only while deviation is zero.
- Marker velocities are central finite differences of positions (`WingKinematics.H:174-193`), evaluated on the host each step (`ExternalGeometry.H:146-185`), not analytic like upstream's fins.

---

## 4. Dry-run merge

Run with `git merge-tree --write-tree` (no checkout; it writes unreferenced tree objects only). The first row is `git merge-tree --write-tree upstream/development f93dc794`, typed exactly so (with a remote named `upstream`), and the others follow the same pattern. The result-tree hashes depend on the ref names used, because the conflict-marker labels are part of the merged file.

| Merge | Result tree | Conflicts |
|---|---|---|
| `f93dc794` into `upstream/development` (`3f2797ec`) | `1e137d73` | `Source/DiffusedIB.cpp` only |
| `upstream/development` into `f93dc794` | `58d3cad0` | `Source/DiffusedIB.cpp` only |
| `f93dc794` into `v1.4` | `37557ffe` | `Source/DiffusedIB.cpp` only |

`Source/DiffusedIB.H` auto-merges. The three new files do not exist upstream, so they carry over untouched.

The two conflict hunks in `Source/DiffusedIB.cpp` (line numbers in the merged file):

1. **Lines 199–228, `calculate_phi_nodal` dispatch.** Upstream (`e6cf60a8`) changed `} else if (geometry_type > 2) {` to a plain `} else {` so every unsupported value aborts. Our fork inserted an `else if (geometry_type == 4)` branch just before that line. Resolution: keep our branch, then upstream's plain `else`. Mechanical.
2. **Lines 611–626, marker initialization in `InitParticles`.** Our fork moved the sphere `phiK/thetaK` loop into an `else` branch (for non-vertex bodies). Upstream (`90dbfaf9`) removed trailing whitespace inside the same loop. Resolution: keep our structure with upstream's whitespace. Mechanical.

What the dry run does not show:

- **It was not compiled.** Upstream changed `Source/NavierStokes.cpp` (109 lines) and `Source/NavierStokesBase.cpp` (58 lines), which call into the IB code. Ignoring whitespace, none of those changes is at a serial IB call site. Whether the serial variant with our changes still builds and behaves the same against the tip is not established.

---

## 5. AMReX and AMReX-Hydro drift

| Pin | Still exists? | Position |
|---|---|---|
| AMReX `2e4b667c` ("Respect NoSync region in FabArray::Copy and setBndry (#4955)", 2026-02-19) | Yes, on `ruohai0925/amrex` | Reachable from `development`; 885 commits behind its tip `77a35ff4` (2026-11-22) |
| AMReX-Hydro `75da770e` ("Convert _OPENMP to AMREX_USE_OMP (#170)", 2026-01-14) | Yes, on `ruohai0925/AMReX-Hydro` | Reachable from `main`; 28 commits behind its tip `eb193356` (2026-11-22) |

- `ruohai0925/amrex` is a fork of `AMReX-Codes/amrex`; our pin is reachable from its `development` branch. `ruohai0925/AMReX-Hydro` is a fork of `AMReX-Fluids/AMReX-Hydro`; our pin is reachable from its `main` branch. Both were last pushed 2026-11-22/23.
- The docs direct users to `ruohai0925/amrex` and `ruohai0925/AMReX-Hydro` (`Docs/IAMReX_documentation/source/Getting_Started.rst:20-43`).
- **Does the IAMReX tip require newer AMReX than our pins?** Not determined. It would need a build, which this survey did not do.

---

## 6. Upstream's published contribution guidelines

From upstream's `CONTRIBUTING.md`, `README.md:91-97` and `.github/PULL_REQUEST_TEMPLATE.md`:

- Pull requests go from a fork to the `development` branch. The guide says commits are in general squashed on merge.
- Small, targeted pull requests are asked for. For a large feature the guidance is to submit helper functionality first, or to open a discussion about the plan.
- Contributions grant "a non-exclusive, royalty-free perpetual license" (`CONTRIBUTING.md:22-27`).
- The pull-request checklist asks for: target `development`; codespell and style checks passing; `Docs/` and `RELEASE_NOTES` updated for user-facing changes; a "How was this tested?" section.
- Style (`CONTRIBUTING.md:226-239`): 4 spaces, no tabs, braces on single statements, a space before the parameter list, an `m_` prefix on member variables.
- Questions go to GitHub Discussions and bugs to Issues.

CI (`.github/workflows/`): `test_IAMReX` builds and runs three CPU cases (LidDrivenCavity, RSV, DraftingKissingTumbling; `test_IAMReX.yml:33`), alongside style, codespell and docs builds.

License: BSD-3-Clause for files new to IAMReX; `LicenseRef-OpenSource` (the original IAMR license) for files inherited from IAMR and their modifications (`README.md:150-157`, `LICENSE`, `LICENSES/`). `README.md:152` states REUSE compliance.

---

## 7. FP64 and GPU

- **FP32 (upstream issue 59):** closed 2026-02-23. The thread states that the solver is tested in double precision. One later FP32-motivated change: `c3fc53b9` "Bound the ellipsoid level set denominator so the centre survives FP32" (upstream PR 73, 2026-08-07), which touches the ellipsoid level set only. Not found: any statement that FP32 is now supported.
- **GPU:** upstream's docs describe GPU builds (`USE_CUDA=TRUE`, and `CUDA_ARCH`, with 80 given as the example for Ampere; `Getting_Started.rst:60-67`). They also report a comparison of CPU and GPU drag coefficients on `Tutorials/FlowPastSphere`, with and without AMR (`Getting_Started.rst:496-513`, added in `d42bab00`, 2025-10-17, before the merge-base). That tutorial builds the serial variant, and it is the directory our image builds in. Source changes for GPU since the merge-base are in the parallel variant (upstream PR 83), plus `8de203f7` in `Source/NavierStokes.cpp`.
- **Our build targets (CUDA 12.4, `CUDA_ARCH=86`, A40):** upstream names no CUDA toolkit version and no GPU model.
- **Serial variant on GPU:** our build compiles the serial variant with `USE_CUDA=TRUE` from `Tutorials/FlowPastSphere` (`docker/Dockerfile.fp64:85-112`; that GNUmakefile does not set `PARTICLE_PARALLEL`).

---

## 8. Serial and parallel IB variants for a single wing

By reading the code; nothing built or run, except the time-level note, which uses an existing run's output. Serial = our fork's `Source/DiffusedIB.cpp` at `f93dc794`; parallel = upstream's `Source/DiffusedIB_Parallel.cpp` at `3f2797ec`. Line numbers refer to those two files unless a file is named.

### Why the fork uses the serial variant

No record of a decision was found. It looks inherited.

- At the merge-base `bbd155ef` the parallel file existed (added in `e024d61e`, 2025-07-15) but compiles only with `PARTICLE_PARALLEL = TRUE` (`Exec/Make.IAMR:44-45`, `Source/Make.package:47`). No tutorial makefile set that flag at the merge-base and no doc mentioned it.
- Our image builds in `Tutorials/FlowPastSphere` without the flag (`docker/Dockerfile.fp64:85-112`).
- The first fork commits (`e4df323f`, `d70a5a4d`, 2026-02-24) added the vertex-file geometry to the file the build already compiled. None of the 12 fork commit messages mention serial or parallel.
- `PARTICLE_PARALLEL` and `DiffusedIB_Parallel` did not appear anywhere in this repository before this page.
- At the upstream tip three tutorials set the flag: `RKPM`, `fin3d`, `fin3d_pure_wave`.

### What is the same for one wing

- The IB loop: interpolate, force `(U_target - U_fluid)/dt`, spread, correct, repeated `LOOP_NS` times (serial `:350-399`; parallel `:519-568`).
- Delta functions, `dv` scaling of the marker force, moment about `kernel.location` (serial `:773-826`; parallel `:1263-1316`).
- Both run these loops in GPU `ParallelFor`. "Serial" is not a CPU path.
- Our runs use `mpirun -np 1` (`examples/flapping_wing/run.sh:69`).

### What differs for one wing

| | Serial (`DiffusedIB.cpp` at `f93dc794`) | Parallel (`DiffusedIB_Parallel.cpp` at `3f2797ec`) |
|---|---|---|
| Delta kernel | Always four-point: the call site passes no type (`NavierStokes.cpp:2694`, default in `DiffusedIB.H:146`) | Defaults to three-point (`delta_type{1}`, `:62`); `delta_type = 0` matches ours |
| Level-set and volume-fraction pass | Every step: nearest-marker distance at every node against every marker (`:190-211`), then the particle volume fraction (pvf), a copy of it and four whole-domain sums (`:1022-1066`; once per step with the default `LOOP_SOLID = 1`) | Skipped for open surfaces (`:1571-1575`, `:1812`) |
| Wing time level | `UpdateExternalGeometryPositions(ext_data, time, dt)` runs at the end of the step with the start-of-step `time` (`:1007-1011`, `NavierStokes.cpp:2745`); the pose is used by `InteractWithEuler` in the next step. Velocity by central finite difference (`WingKinematics.H:174-193`) | Fins evaluated analytically at `time + dt` (`:529-532`, `:2006`, `:104-151`) |
| Wing data | Matched to the body by marker count (`:617`) | Each marker carries its body id (`M_ID`, `:2432`) |
| Force CSV | 29 columns | 33 columns (adds quaternion); fins write `IB_Fin_<id>.csv` |

Notes on the table:

- **Level-set pass.** For a prescribed wing its outputs feed the `SumU`/`SumT` CSV columns and the tracer plot field (`NavierStokesBase.cpp:2753-2758` at `f93dc794`); the 6-DOF branch does nothing with them when `TL*/RL*` are 1 and the velocities are zero. This repository reads `SumUx`, `SumUy` and `SumUz` for the term it calls added mass, `rho_f·SumU` (`src/mosquito_cfd/benchmarks/flapping_wing.py:107` and `:624-631`), so the pass is in use. Its cost has not been measured.
- **Time level.** Our fork evaluates the wing pose two steps before the new fluid time, and one step before the `time` column of `IB_Particle_1.csv`. This is the lag recorded in [#166](https://github.com/talmolab/mosquito-cfd/issues/166): measured there on a corpus plotfile, and again on 2026-12-03 on an existing run whose IAMReX commit was not recorded. From the second step on, with a constant dt, it is a fixed shift of 2 dt, which is 0.1% of a wingbeat at dt = 5e-4 and f* = 1. Its effect on the forces has not been measured.
