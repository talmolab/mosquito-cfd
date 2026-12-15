# force-surrogate Specification

## Purpose
TBD - created by archiving change add-force-surrogate-foundation. Update Purpose after archive.
## Requirements
### Requirement: Single-source force normalization

The force-surrogate module SHALL be the single, parameterized source for aerodynamic force
normalization and force-coefficient computation, using the **van Veen (2022) convention**: the
reference force SHALL be `F_ref = ½·ρ·ω_peak²·S_yy` (van Veen eq 1.1), where
`ω_peak = 2π·f_star·radians(phi_amp_deg)` is the peak stroke rate and `S_yy = ∫c(y)·y² dy` is the
spanwise **second moment of area**. Equivalently `F_ref = ½·ρ·u_ref²·area` with
`u_ref = ω_peak·r_gyr`, the speed at the **radius of gyration** `r_gyr = sqrt(S_yy/area)`, and
`area = π/4·span·chord`. The reference normalization SHALL be a pure function of its kinematic and
geometric inputs (no hardcoded amplitude/frequency, no I/O) and SHALL reproduce the validated
reference values. No other module SHALL re-derive `F_ref` inline, and **no post-hoc correction
factor** (e.g. "~2.4×"/"~2.64×") SHALL be applied to coefficients.

#### Scenario: Reference normalization at the validated point

- **Given** `f_star = 1.0`, `phi_amp_deg = 70.0`, `r_gyr = R_GYRATION` (≈ 1.6985), `span = 3.0`, `chord = 1.0`, `rho = 1.0`
- **When** `compute_force_reference` is called
- **Then** it returns `u_ref ≈ 13.04`, `q_ref ≈ 85.0`, `area ≈ 2.3562`, `f_ref ≈ 200.27` (each within 0.1%, `rtol=1e-3`)
- **And** `f_ref` equals `½·rho·ω_peak²·S_yy` with `S_yy = r_gyr²·area ≈ 6.797`

#### Scenario: Radius of gyration is traced to the committed wing geometry

- **Given** the committed `examples/flapping_wing/wing.vertex` markers
- **When** the radius of gyration is re-derived as `sqrt(mean(r²))` over the markers (`r` = hinge-distance along the span, using the documented hinge offset `r = z_local + (R_TIP − max z_local)`)
- **Then** it equals `R_GYRATION ≈ 1.6985` within `rtol=1e-3`, confirming the normalization arm is the wing's radius of gyration (van Veen `S_yy`), not a magic constant
- **And** it is strictly less than the tip arm `r_tip = 3.0` (the load is tip-weighted, so `r_gyr` sits outboard of the geometric midspan `1.5`)

#### Scenario: Parameterization, not hardcoded

- **Given** the validated inputs with `phi_amp_deg` reduced from 70° to 35°
- **When** `compute_force_reference` is called
- **Then** both `u_ref` and `f_ref` are strictly smaller than at 70°
- **And** doubling `f_star` doubles `u_ref`

#### Scenario: Force coefficients

- **Given** force component arrays `Fx, Fy, Fz` and a nonzero reference `F_ref`
- **When** `compute_force_coefficients` is called
- **Then** it returns `cf_x = Fx / F_ref`, `cf_y = Fy / F_ref`, `cf_z = Fz / F_ref` element-wise, preserving input shape (scalar input → scalar output)

#### Scenario: Non-positive reference rejected

- **Given** `F_ref <= 0` (zero — reachable when `f_star = 0` or `phi_amp_deg = 0`; or negative — e.g. a non-physical `rho < 0`)
- **When** `compute_force_coefficients` is called
- **Then** it raises `ValueError` rather than returning inf/NaN or sign-flipped coefficients

#### Scenario: Mismatched force shapes rejected

- **Given** `fx`, `fy`, `fz` that do not all share the same shape (e.g. a truncated column)
- **When** `compute_force_coefficients` is called
- **Then** it raises `ValueError` rather than silently returning misaligned coefficient vectors

#### Scenario: Empty and NaN forces

- **Given** an empty force array, or a force array containing NaN, with a nonzero `F_ref`
- **When** `compute_force_coefficients` is called
- **Then** an empty input yields empty outputs without error, and a NaN force propagates to a NaN coefficient (no exception)

#### Scenario: Inline normalization is replaced by the shared helper

- **Given** the flapping-wing figure script `examples/flapping_wing/generate_all_figures.py`
- **When** it computes the force reference
- **Then** it calls `compute_force_reference` from this module rather than re-deriving `F_ref` inline, and reports `f_ref ≈ 200.27`

### Requirement: Dimensionless units sidecar

The force-surrogate module SHALL emit and parse a `units.json` sidecar declaring the unit of every
data column, validated **on both write and read** against a documented dimensionless units
vocabulary (dimensionless coefficients/forces, angles in degrees, dimensionless frequency/time).
The pipeline is dimensionless by design; `openspec/project.md` is silent on a units convention, so
this establishes one for surrogate data (a physical SI mapping, if ever needed, is a downstream
concern).

#### Scenario: Units sidecar round-trip

- **Given** a units mapping over surrogate columns (e.g. `{"cf_x": "dimensionless", "stroke_amp": "deg", "frequency": "dimensionless (f*)"}`)
- **When** it is written with `write_units_sidecar` and read back with `read_units_sidecar`
- **Then** the parsed mapping equals the original, and the file is UTF-8 JSON

#### Scenario: Unknown unit rejected on write

- **Given** a units mapping with a column unit not in the vocabulary (e.g. `{"force": "newtons"}`)
- **When** `write_units_sidecar` is called
- **Then** it raises `ValueError` naming the offending column and unit

#### Scenario: Non-string column or unit rejected

- **Given** a units mapping whose column key or unit value is not a string (e.g. `{1: "dimensionless"}` or `{"cf_x": 2.0}`)
- **When** `write_units_sidecar` is called
- **Then** it raises `ValueError` (non-string keys would be silently coerced by JSON and not round-trip)

#### Scenario: Invalid sidecar rejected on read

- **Given** a `units.json` on disk that is malformed (not a JSON object) or carries a unit outside the vocabulary
- **When** `read_units_sidecar` is called
- **Then** it raises `ValueError` (read enforces the same vocabulary as write)

### Requirement: Run provenance with caller-supplied timestamp and container digest

The force-surrogate module SHALL capture run provenance by reusing the existing benchmarks metadata
capture. It SHALL (a) require a digest-pinned Docker image **reference**, not merely a tag and not a
bare digest with no repository, and (b) accept a **caller-supplied timestamp**, so artifacts are
reproducible rather than stamped with wall-clock time at runtime (CC-1).

`validate_image_digest(value)` SHALL accept exactly the values for which
`mosquito_cfd._provenance.is_pinned_image_ref(value)` is true. That rule is defined in the
`field-surrogate` capability, "Corpus snapshots carry run identity and digest-pinned provenance".
`validate_image_digest` SHALL return the value **unchanged**, with no whitespace stripping. It SHALL
raise `ValueError` for every other value, whatever its type. The message SHALL contain the substrings
`content-addressable`, `sha256` and `digest`, SHALL name the expected
`<repo>@sha256:<64 hex>` form, and SHALL end with the `repr` of the offending value.
`capture_surrogate_run_metadata` SHALL record the unchanged value under `docker_image`.

**BREAKING:** a bare digest, a tag with a digest appended, text around a digest, and surrounding
whitespace were accepted before (whitespace was stripped). They are now refused.

#### Scenario: Run provenance includes container digest

- **Given** a digest-pinned image reference, an existing inputs file, and a caller-supplied ISO timestamp
- **When** `capture_surrogate_run_metadata` is called
- **Then** the returned metadata records the git commit, the supplied image reference unchanged (under `docker_image`), and the inputs hash

#### Scenario: Caller-supplied timestamp recorded

- **Given** a caller-supplied ISO-8601 timestamp string
- **When** `capture_surrogate_run_metadata` is called
- **Then** the returned metadata's `timestamp` equals the supplied value verbatim (an ISO-8601 string), not the runtime wall clock

#### Scenario: Missing digest rejected

- **Given** an empty or missing Docker image digest
- **When** `capture_surrogate_run_metadata` is called
- **Then** it raises `ValueError` rather than recording provenance without a pinned image

#### Scenario: Mutable tag rejected

- **Given** a mutable image tag (e.g. `ghcr.io/talmolab/mosquito-cfd:latest`) with no `sha256:` digest
- **When** `capture_surrogate_run_metadata` is called
- **Then** it raises `ValueError` — only a digest-pinned `<repo>@sha256:<64 hex>` reference is accepted

#### Scenario: Loosely formed or wrongly typed image values are rejected, not normalized

- **Given** each of the following in turn:
  - a bare `"sha256:" + "a" * 64`;
  - `"ghcr.io/x:latest #sha256:" + "a" * 64`;
  - `"garbage sha256:" + "a" * 64 + " junk"`;
  - a valid reference with a leading space, a trailing space, or a trailing newline;
  - `"repo@sha256:" + "a" * 65`;
  - `5`, `None`, `b"ghcr.io/x@sha256:" + b"a" * 64`, and `["ghcr.io/x@sha256:" + "a" * 64]`
- **When** `validate_image_digest` is called on each
- **Then** each raises exactly `ValueError` (`type(e) is ValueError`, never `TypeError` or
  `AttributeError`) whose message contains `content-addressable`, `sha256`, `digest` and the
  value's `repr`

#### Scenario: A valid reference is returned exactly as given

- **Given** `"ghcr.io/talmolab/mosquito-cfd@sha256:" + "a" * 64` and the tag-plus-digest form
  `"ghcr.io/talmolab/mosquito-cfd:fp64@sha256:" + "a" * 64`
- **When** `validate_image_digest` is called on each, and `capture_surrogate_run_metadata` is called with each
- **Then** each is returned, and recorded under `docker_image`, as the identical string

### Requirement: Cluster-free test fixtures

The repository SHALL provide committed synthetic fixtures that allow force-surrogate tests to run
without the RunAI cluster, a GPU, or AMReX plotfiles.

#### Scenario: Synthetic fixture is usable cluster-free

- **Given** the committed `tests/fixtures/synthetic_ib_particle.csv`
- **When** it is loaded in a test with no cluster/GPU available
- **Then** it parses (name-based, not positional), mirrors the real IB-particle schema in column order (`iStep,time,X,Y,Z,Vx,Vy,Vz,Rx,Ry,Rz,Fx,Fy,Fz,Mx,My,Mz,Fcp{x,y,z},Tcp{x,y,z},SumU{x,y,z},SumT{x,y,z}` — `Fx,Fy,Fz` at their real positions), and its forces yield the exact known coefficients when normalized by the fixture's round reference `F_ref`

### Requirement: Reynolds policy holds ν\* fixed across the sweep

The module SHALL hold the dimensionless viscosity ν\* (`ns.vel_visc_coef`) **fixed** at the
validated `0.115` for every generated configuration, so that the Reynolds number varies as a
deterministic function of the swept stroke amplitude and frequency. `compute_reynolds` SHALL use
the **midspan arm `r_mid = 1.5`** (the viscous-scaling arm), NOT the force-normalization tip arm
`R_TIP = 3.0`, computing `Re = 2π · f* · radians(φ) · r_mid / ν*`. The per-configuration Reynolds
number SHALL be recorded in the sweep manifest.

#### Scenario: Reynolds reproduces the validated point

- **Given** `stroke_amp_deg = 70.0`, `frequency_fstar = 1.0`, `nu_star = 0.115`
- **When** `compute_reynolds` is called
- **Then** it returns approximately 100 (within 1%), matching the `inputs.3d.validation` header (`V_tip* ≈ 11.5`, `ν* = 11.5 / 100`)

#### Scenario: Reynolds uses the midspan arm, not the tip arm

- **Given** identical kinematics and ν\*
- **When** `compute_reynolds` (which uses `r_mid = 1.5`) is compared against the same formula evaluated with `R_TIP = 3.0`
- **Then** the two differ by the factor `R_TIP / r_mid = 2`, confirming the midspan arm is used

#### Scenario: ν\* identical across all generated files

- **Given** the default 27-config sweep is generated
- **When** each generated input file is parsed
- **Then** every file has `ns.vel_visc_coef = 0.115` (the viscosity is not perturbed per config)
- **And** the manifest records each config's `nu_star = 0.115` and a `reynolds` value equal to `compute_reynolds` for that config's kinematics

#### Scenario: Non-positive viscosity rejected

- **Given** `nu_star <= 0` (a degenerate or non-physical viscosity)
- **When** `compute_reynolds` is called
- **Then** it raises `ValueError` rather than returning `inf`/`NaN` or a sign-flipped Reynolds number (parity with the PR1 `compute_force_coefficients` non-positive-reference guard)

### Requirement: Run duration scaled to whole wingbeats

The module SHALL set each configuration's run duration to cover a fixed, configurable number of
**complete wingbeats** (default 2) at the validated fixed timestep `dt = 5e-4`, via
`stop_time = n_wingbeats / f*` and `max_step = round(stop_time / dt)`. This guarantees every
configuration — including low-frequency ones where a fixed `stop_time = 1.0` would cover less than
one beat — captures whole periodic cycles. `dt` SHALL NOT be changed from the validated value.

This guarantee holds **only while `ns.fixed_dt` is the binding timestep constraint.** `ns.cfl` is an
independent limiter that can reduce the realized step below `ns.fixed_dt`; when it does, the run
exhausts `max_step` before reaching `stop_time` and terminates mid-wingbeat, silently. A corpus
SHALL therefore be generated with an `ns.cfl` value high enough that `ns.fixed_dt` binds for every
configuration at that corpus's grid resolution and kinematic range, and the resulting runs SHALL be
verified to have held their nominal timestep (see the run-metadata capability's observed-timestep
fields and the post-run acceptance gate below).

#### Scenario: Duration matches the per-frequency formula

- **Given** `frequency_fstar = 0.85`, `n_wingbeats = 2`, `dt = 5e-4`
- **When** `derive_run_duration` is called
- **Then** `stop_time ≈ 2.3529` (= 2 / 0.85) and `max_step = 4706` (= round(2.3529 / 5e-4))

#### Scenario: Every config covers at least the requested whole wingbeats

- **Given** the default 27-config sweep with `n_wingbeats = 2`
- **When** each generated input file is parsed
- **Then** for every config `stop_time * frequency_fstar ≥ 2` (at least two complete beats)
- **And** every config retains the validated `ns.fixed_dt = 0.0005`

#### Scenario: The requested wingbeats are actually completed, not merely requested

- **Given** a completed corpus whose decks request `n_wingbeats = 2`
- **When** each configuration's observed run output is inspected
- **Then** every configuration's `cycles_completed` reaches `n_wingbeats` to within the writer's
  one-step-short convention, and no configuration terminated on `max_step` with a CFL-reduced
  interior timestep

### Requirement: Force-only input generation with minimal diff

The module SHALL generate each IAMReX input file from the validated base file
(`examples/flapping_wing/inputs.3d.validation`) by rewriting **only** the swept kinematic keys
(`particle_inputs.kinematics_stroke_amp`, `particle_inputs.kinematics_frequency`,
`particle_inputs.kinematics_pitch_amp`) and the derived run-control keys (`max_step`, `stop_time`,
`amr.plot_int`), matching each key on its **full name** (not a prefix), preserving all comments,
blank lines, ordering, and unrelated keys. `amr.plot_int` SHALL default to **-1** (force-only: no
field plotfiles) but SHALL be overridable via an explicit caller-supplied parameter, for corpora
that intentionally enable field-capture output. `ns.init_iter` SHALL be an additional, optional
targeted key: when the caller does not supply a value, it is left untouched (pass-through from the
base deck, matching every other non-targeted key's behavior) — it is never rewritten by default,
distinct from `amr.plot_int`'s "rewritten to a default" behavior.

`ns.cfl` SHALL be a further additional, optional targeted key with exactly the same pass-through
semantics as `ns.init_iter`: untouched unless the caller supplies a value. It is threaded through the
generator rather than edited in a base deck so that the fine corpus's base deck remains an exact copy
of the frozen coarse base deck except for `amr.n_cell`, preserving the deck-invariance guarantee.

Neither `amr.plot_int`, `ns.init_iter`, nor `ns.cfl` overrides are bounds-validated by this
requirement (e.g. `0` or a negative value other than `-1` are accepted and written verbatim) —
validating the physical sense of a supplied value is out of scope; a targeted key absent from the
base SHALL raise rather than be silently skipped, generated files SHALL use **LF (`\n`) line
endings** regardless of host platform, and numeric values SHALL be written with a **deterministic,
platform-independent formatter** so the corpus is byte-reproducible.

#### Scenario: Generated file differs from base only in the swept and derived keys

- **Given** a generated input file (no field-capture override) and the base `inputs.3d.validation`
- **When** both are parsed into key→value maps
- **Then** the keys whose values differ are exactly `{particle_inputs.kinematics_stroke_amp, particle_inputs.kinematics_frequency, particle_inputs.kinematics_pitch_amp, max_step, stop_time, amr.plot_int}`
- **And** all other keys (e.g. `geometry_type`, `geometry_file`, `hinge_*`, `ns.vel_visc_coef`, `ns.init_iter`, `ns.cfl`, projection tolerances) are unchanged
- **And** `particle_inputs.kinematics_deviation_amp` (a prefix-sibling of the swept stroke/pitch keys, present in the base) is byte-unchanged — the rewrite matches full keys, not the `kinematics_` prefix

#### Scenario: Plot output disabled by default

- **Given** the default 27-config sweep is generated with no field-capture override
- **When** each generated input file is parsed
- **Then** every file has `amr.plot_int = -1`

#### Scenario: Plot output enabled via an explicit override, independent of `init_iter`

- **Given** the sweep is generated with an explicit `plot_int` override (e.g. `100`) and `init_iter`
  left at its default (omitted)
- **When** each generated input file is parsed
- **Then** every file has `amr.plot_int` equal to the supplied override value, and `ns.init_iter` is
  unchanged from the base — overriding one parameter does not implicitly affect the other

#### Scenario: `init_iter` enabled via an explicit override, independent of `plot_int`

- **Given** the sweep is generated with an explicit `init_iter` override (e.g. `2`) and `plot_int`
  left at its default (omitted)
- **When** each generated input file is parsed
- **Then** every file has `ns.init_iter` equal to the supplied override value, and `amr.plot_int`
  is unchanged from its own default (`-1`) — overriding one parameter does not implicitly affect
  the other

#### Scenario: `cfl` set via an explicit override, independent of the other overrides

- **Given** the sweep is generated with an explicit `cfl` override (e.g. `0.6`) and `plot_int` /
  `init_iter` left at their defaults
- **When** each generated input file is parsed
- **Then** every file has `ns.cfl` equal to the supplied override value, `amr.plot_int` is unchanged
  from its own default (`-1`), and `ns.init_iter` is unchanged from the base

#### Scenario: Omitting the field-capture override preserves today's exact behavior

- **Given** the sweep is generated with `plot_int`/`init_iter`/`cfl` all omitted (or explicitly
  `None`)
- **When** the output is compared against a generation from before this change existed
- **Then** the output is byte-identical — this change is purely additive for every caller that
  doesn't opt in, including the coarse corpus's own generation

#### Scenario: Missing target key is rejected

- **Given** a base inputs text that lacks one of the targeted keys (e.g. `amr.plot_int`, or
  `ns.init_iter`/`ns.cfl` when that override is actually supplied)
- **When** `render_inputs` is called
- **Then** it raises `ValueError` naming the missing key rather than producing a file without the
  requested value

#### Scenario: LF newlines and deterministic numeric formatting

- **Given** a sweep is generated to disk (and, separately, `render_inputs` is called on a base text)
- **When** a written input file is read back as raw bytes and a representative config's rendered text is inspected
- **Then** the file on disk contains no `\r` byte (LF-only, regardless of host platform — the write uses `newline=""`), and the config renders the exact, platform-independent value strings (e.g. `particle_inputs.kinematics_frequency = 0.85`, `max_step = 4706` as a bare integer) so two regenerations on different platforms are byte-identical

### Requirement: Held-out configuration split is seeded, non-corner, and label-only

The module SHALL designate a fixed, configurable number of **held-out configurations** (default 6)
for the eventual predicted-vs-CFD figure, selected deterministically from a seed
(`numpy.random.default_rng`) and drawn only from grid **non-corner** configurations (a corner has
all three parameters at an extreme level). The held-out designation SHALL be a training-exclusion
**label only**: all configurations (held-out included) are still generated and recorded, since the
held-out set is the CFD ground truth. The seed and the resulting split SHALL be recorded in the
manifest.

#### Scenario: Six non-corner held-out configs, deterministic by seed

- **Given** the default 27-config grid and a fixed seed
- **When** `select_holdout` is called
- **Then** it returns exactly 6 configuration indices, none of which is a grid corner (a corner has all three parameters at an extreme level: 8 corners, 19 eligible non-corners)
- **And** calling it again with the same seed returns the identical set (selection samples a deterministically ordered eligible list, not a hash-ordered set)

#### Scenario: Holdout larger than the eligible set is rejected

- **Given** a config list whose non-corner eligible count is smaller than the requested `n_holdout` (e.g. the 2-config micro-sweep with `n_holdout = 6`)
- **When** `select_holdout` is called
- **Then** it raises `ValueError` rather than sampling with replacement or looping indefinitely

#### Scenario: All configs generated regardless of split

- **Given** the default sweep with 6 held-out configs
- **When** the sweep is generated
- **Then** 27 input files are written (held-out configs are generated too)
- **And** the manifest marks exactly 6 configs `split = "holdout"` and 21 `split = "train"`

### Requirement: Reproducible sweep manifest with units sidecar

The module SHALL emit a **deterministic** `sweep_manifest.json` recording, per configuration, the
kinematic parameters, `nu_star`, `reynolds`, derived `max_step`/`stop_time`, `plot_int`, an optional
`init_iter` field, an optional `cfl` field, the train/holdout `split`, and the input-file path; plus
top-level grid levels, the resolved Reynolds policy, and the holdout seed. `init_iter` SHALL be
present with the caller's supplied value when a field-capture `init_iter` override was requested, and
SHALL be omitted entirely (not recorded as `null`) when the caller left it at its default
pass-through — mirroring `ns.init_iter`'s own pass-through-by-default behavior in the generated deck.
`cfl` SHALL follow exactly the same omit-not-null convention. It SHALL emit a
`sweep_manifest.units.json` via the PR1 `write_units_sidecar` helper declaring the unit of each
measured column. It SHALL emit a separate `sweep_provenance.json` carrying environmental
provenance — git commit, base-inputs SHA256, and a **caller-supplied** timestamp, and **no** Docker
image digest (PR2 runs no container). When the caller requests a field-capture override (a
non-default `plot_int` and/or `init_iter`), `sweep_provenance.json` SHALL additionally carry a
top-level `field_capture` block recording the resolved policy (`plot_int`, a one-line rationale, a
pointer to CC-F1/CC-F3, and `init_iter` when it was itself overridden — omitted, not recorded as
`null`, when only `plot_int` was overridden, mirroring the manifest's own omit-not-null convention
for `init_iter` rather than introducing a second, differently-encoded "not requested" representation);
when no override is requested at all, no `field_capture` block is present. When a `cfl` override is
requested, `sweep_provenance.json` SHALL carry a top-level `timestep_policy` block recording the
resolved `cfl`, the nominal `fixed_dt` it is chosen to protect, and a one-line rationale; when no
`cfl` override is requested, no `timestep_policy` block is present. Provenance is kept out
of the manifest so the manifest stays byte-reproducible: the
`git_commit` is inherently non-reproducible across checkouts, so it must not contaminate the
byte-identity guarantee. Regenerating the sweep with the recorded seed and timestamp SHALL produce
byte-identical input files and a byte-identical manifest + units sidecar, for the force-only
default, an explicit field-capture override, or an explicit `cfl` override.

`sweep_provenance.json`'s record of superseded cluster runs SHALL be a **list-valued supersession
history**, each entry naming the superseded workflow(s) and the reason, so a corpus that is
superseded more than once does not require rewriting or discarding the earlier record.

#### Scenario: Manifest records the resolved Reynolds policy and per-config Re

- **Given** a generated sweep
- **When** `sweep_manifest.json` is read
- **Then** it records `reynolds_policy = "nu_star_fixed"`, `nu_star = 0.115`, and for each config a `reynolds` value exactly equal (round-trip) to `compute_reynolds` for that config's kinematics, serialized with canonical (non-truncated) float formatting

#### Scenario: Configs recorded in a canonical, stable order

- **Given** a generated sweep
- **When** the `configs[]` list and the input-file names are inspected
- **Then** the configs appear in a single documented, stable order (stroke × frequency × pitch nested enumeration), each config's `index` equals its position, and the input-file naming sorts consistently with that order — so a downstream consumer that globs filenames and one that reads `configs[]` see the same configuration sequence

#### Scenario: Provenance records git + base hash + caller timestamp, and no digest

- **Given** a generated sweep with a caller-supplied ISO-8601 timestamp
- **When** the `sweep_provenance.json` sidecar is read
- **Then** it records the git commit, the base-inputs SHA256 (equal to `hash_file(inputs.3d.validation)`), and `generated_at` equal to the supplied timestamp verbatim
- **And** it contains no Docker image digest field (the pinned-digest run metadata is emitted by the cluster-run stage, not config generation), and `git_commit` lives here rather than in `sweep_manifest.json` so the manifest stays byte-reproducible

#### Scenario: Units sidecar validates against the dimensionless vocabulary

- **Given** the emitted `sweep_manifest.units.json`
- **When** it is read with `read_units_sidecar`
- **Then** it parses without error and maps `stroke_amp_deg → "deg"`, `pitch_amp_deg → "deg"`, `frequency_fstar → "dimensionless (f*)"`, and `nu_star`/`reynolds`/`stop_time → "dimensionless"`

#### Scenario: Byte-identical regeneration

- **Given** the committed sweep artifacts and the seed + timestamp recorded in their manifest
- **When** the sweep is regenerated into a clean directory with that seed and timestamp
- **Then** each regenerated input file is byte-identical to its committed counterpart
- **And** the regenerated `sweep_manifest.json` and `sweep_manifest.units.json` are byte-identical to their committed counterparts (deterministic key order, float formatting, and config list order)

#### Scenario: Field-capture override is recorded in the manifest and provenance, force-only omits both

- **Given** a sweep generated with an explicit `init_iter` override
- **When** `sweep_manifest.json` is read
- **Then** every config's record includes `"init_iter"` set to the supplied value
- **And** `sweep_provenance.json` includes a top-level `field_capture` block recording `plot_int`/`init_iter` and a rationale pointer to CC-F1/CC-F3

#### Scenario: Default (force-only) generation omits the field-capture fields entirely

- **Given** a sweep generated with `plot_int`/`init_iter` both left at their defaults
- **When** `sweep_manifest.json` and `sweep_provenance.json` are read
- **Then** no config record has an `"init_iter"` key at all (not `null`), and `sweep_provenance.json` has no `field_capture` block — this change is purely additive for every caller that doesn't opt in

#### Scenario: A cfl override is recorded in the manifest and provenance, default omits both

- **Given** a sweep generated with an explicit `cfl` override
- **When** `sweep_manifest.json` and `sweep_provenance.json` are read
- **Then** every config's record includes `"cfl"` set to the supplied value, and provenance includes
  a top-level `timestep_policy` block recording the resolved `cfl`, the nominal `fixed_dt`, and a
  rationale
- **And** a sweep generated without a `cfl` override has no `"cfl"` key on any config record (not
  `null`) and no `timestep_policy` block

#### Scenario: Supersession history accumulates rather than being overwritten

- **Given** a corpus whose provenance already records one superseded cluster run
- **When** a second, later run supersedes it
- **Then** the supersession history contains both entries in chronological order, each naming its
  workflow(s) and reason, and the earlier entry is unmodified

### Requirement: Single-source moment normalization

The force-surrogate module SHALL be the single, parameterized source for aerodynamic **moment**
normalization and moment-coefficient computation, sibling to the published force normalization. The
reference moment SHALL be `M_ref = q_ref · area · L` with the moment length scale **`L = chord`**,
where `q_ref` and `area` are computed by the **same formulas** as the force reference (no second
copy; `q_ref = ½·ρ·u_ref²` at the radius of gyration). It SHALL be a pure function of its kinematic and
geometric inputs (no hardcoded amplitude/frequency, no I/O), SHALL reproduce the validated reference
value, and SHALL NOT be re-derived inline by any other module.

The module SHALL name the **reference point** its moments are taken about — the wing hinge — by
cross-referencing the canonical definition in `docs/coordinate-convention.md` rather than
restating its justification or citation. It SHALL NOT describe the reference point as "the body
center", and SHALL NOT claim the moments are in van Veen's wing frame: they are lab-frame
components about the hinge origin.

Reference-frame changes SHALL be applied to the raw moments **before** normalization; the
coefficient helpers normalize a moment that is already in the intended frame. (This constrains
the pipeline order, not the module a shift helper lives in.)

#### Scenario: Moment reference at the validated point

- **Given** `f_star = 1.0`, `phi_amp_deg = 70.0`, `r_gyr = R_GYRATION` (≈ 1.6985), `span = 3.0`, `chord = 1.0`, `rho = 1.0`
- **When** `compute_moment_reference` is called
- **Then** it returns `m_ref ≈ 200.27` (within 0.1%, i.e. `rtol=1e-3`), equal to `q_ref · area · chord` and — because `chord = 1.0` — numerically equal to the force reference `f_ref` at the same point, while remaining a distinct, chord-parameterized quantity
- **And** the returned `length` field equals the supplied `chord`

#### Scenario: Moment reference scales with the chord length scale and reuses the force reference

- **Given** the validated inputs evaluated once with `chord = 1.0` and once with `chord = 2.0`
- **When** `compute_moment_reference` is called for each
- **Then** the second `m_ref` is exactly **four** times the first — because `chord` enters `m_ref` **twice**, once through the area (`S = π/4·span·chord`) and once through the explicit moment length scale `L = chord`, so `m_ref` scales **quadratically** with chord — confirming the helper is genuinely parameterized on chord rather than hardcoding `L = 1.0`
- **And** at a **non-unit** chord (e.g. `chord = 2.0`) `m_ref` equals `compute_force_reference(same kinematics/geometry).f_ref · chord` exactly — proving the moment helper reuses the force reference's `q_ref`/`area` (CC-3, single source) rather than carrying a divergent second copy of the formula (an equality that would hold trivially at `chord = 1.0` and hide a copy)

#### Scenario: Moment coefficients

- **Given** moment component arrays `Mx, My, Mz` and a nonzero reference `M_ref`
- **When** `compute_moment_coefficient` is called
- **Then** it returns `cf_mx = Mx / M_ref`, `cf_my = My / M_ref`, `cf_mz = Mz / M_ref` element-wise, preserving input shape (scalar input → scalar output)

#### Scenario: Non-positive moment reference rejected

- **Given** `M_ref <= 0` (degenerate or non-physical)
- **When** `compute_moment_coefficient` is called
- **Then** it raises `ValueError` rather than returning inf/NaN or sign-flipped coefficients (parity with `compute_force_coefficients`)

#### Scenario: Mismatched moment shapes rejected

- **Given** `mx`, `my`, `mz` that do not all share the same shape
- **When** `compute_moment_coefficient` is called
- **Then** it raises `ValueError` rather than silently returning misaligned coefficient vectors

#### Scenario: Empty and NaN moments

- **Given** an empty moment array, or a moment array containing NaN, with a nonzero `M_ref`
- **When** `compute_moment_coefficient` is called
- **Then** an empty input yields empty outputs without error, and a NaN moment propagates to a NaN coefficient (no exception)

#### Scenario: Reference point is named, not implied

- **Given** the `MomentCoefficients` documentation
- **When** it is read
- **Then** it names the wing hinge as the reference point, points at `docs/coordinate-convention.md` for the definition, and does not describe the moments as "about the body center"
- **And** it states that the axes remain lab axes, so a reader cannot conclude the moments are van Veen wing-frame moments

### Requirement: Tidy force-coefficient dataset extraction

The force-surrogate module SHALL build a tidy dataset that maps each sweep configuration's
kinematics (plus per-timestep phase) to normalized force and moment coefficients, reading forces
**only** from the IB-particle CSV. It SHALL read the CSV **name-based** against the documented 29-column
schema (never positional), join each configuration's kinematics, `reynolds`, and train/holdout
`split` from `sweep_manifest.json`, resolve each configuration's **deck** from the manifest's
`input_file` entry in order to read its hinge, compute the **per-configuration** `F_ref`/`M_ref` via the
single-source normalization helpers (with `f_star = frequency_fstar`, `phi_amp_deg = stroke_amp_deg`,
and the geometry's `r_gyr`/`span`/`chord`), and emit **one row per (configuration × timestep)**. Raw
force/moment columns SHALL be carried through unchanged; only the derived coefficient columns reflect
the convention — including the hinge moment reference point and the **sign**: coefficients are the
IB force and moment **on the wing**, the negation of the solver's on-fluid `ib_force`/`ib_moment` (see
"Wing coefficients report the IB force and moment on the wing"). The build SHALL return the
dataframe, the list of any configurations dropped
under `allow_missing`, and a per-configuration record of the moment origin, hinge and offset it
applied and the deck and CSV it consumed — `(frame, dropped, provenance)` — so the caller can record
the drop and the frame in run metadata (the dataframe alone provides no channel for either).

**BREAKING**: `build_dataset` returns three elements where it returned two.

**BREAKING** (`fix-wing-force-sign-convention`, #109): every `CF_*` value is the exact negation of
the value a corpus extracted before that change carries; raw `Fx..Mz` columns are unchanged.

**BREAKING**: because `ns.init_iter = N` causes the solver to write `1 + N` rows at `iStep = 0` — the
first with all-zero forces and the remainder being initial-pressure iterations — the extractor SHALL
deduplicate rows on `iStep`, retaining the **last** row for each step value. A field-capture corpus
extracted before this change therefore has `init_iter` more rows per configuration than one extracted
after it, and its `time` column is non-monotonic. Deduplication restores the one-row-per-timestep
contract and yields `len(df) == max_step` per configuration.

Deduplication SHALL retain the last row, never the first: the first `iStep = 0` row carries all-zero
forces and retaining it would place a non-physical zero-force sample at `phase = 0` in every
configuration.

Deduplication SHALL be a no-op for a corpus generated without `init_iter` (which writes exactly one
row per step), so a corpus extracted before this capability existed re-extracts with byte-identical raw columns
and an identical row set, and the frozen coarse corpus's raw columns are unaffected.

Apart from duplicate-step removal, every timestep SHALL be retained: there is no startup-transient
masking at the dataset layer.

#### Scenario: One row per configuration and timestep

- **Given** a manifest with `N` configurations, each mapped to an IB-particle CSV with `T` distinct `iStep` values
- **When** `build_dataset` is called
- **Then** the returned dataframe has exactly `N × T` rows, one per (configuration, timestep)

#### Scenario: Duplicate initialization rows are removed, keeping the converged row

- **Given** a configuration whose CSV was written with `ns.init_iter = 2`, so three rows carry `iStep = 0`, the first with all-zero forces
- **When** the configuration is extracted
- **Then** exactly one row with `iStep = 0` is retained, and it is the last of the three (non-zero forces), not the all-zero first row
- **And** the configuration's row count equals its manifest `max_step`

#### Scenario: Time is strictly increasing within every configuration

- **Given** an extracted dataset
- **When** each configuration's `time` column is inspected
- **Then** it is strictly increasing, with no duplicated timestamps

#### Scenario: Deduplication is a no-op without init_iter

- **Given** a corpus generated with no `init_iter` (one row per step)
- **When** it is extracted
- **Then** the resulting dataframe is identical to extraction without deduplication, and the committed coarse corpus's raw force columns are byte-unchanged

#### Scenario: Columns are the documented schema

- **Given** a built dataset
- **When** its columns are inspected
- **Then** they are exactly `config_name, index, time, phase, wingbeat, stroke_amp_deg, frequency_fstar, pitch_amp_deg, reynolds, split, Fx, Fy, Fz, Mx, My, Mz, CF_x, CF_y, CF_z, CF_mx, CF_my, CF_mz` — carrying all three force coefficients, all three moment coefficients, and the raw forces and moments

#### Scenario: Coefficients use the single-source per-config normalization

- **Given** the committed `synthetic_ib_particle.csv` mapped to a **synthetic single-config manifest** at the validated point (`stroke_amp_deg = 70.0`, `frequency_fstar = 1.0`, `pitch_amp_deg = 45.0`) — chosen because no committed-corpus config is at φ=70°, and so the per-config `f_ref` is the regression-locked `≈ 200.27`
- **When** `build_dataset` is called
- **Then** each `CF_x` equals `−Fx / compute_force_reference(f_star=1.0, phi_amp_deg=70.0, r_gyr=R_GYRATION, span=SPAN, chord=CHORD, rho=RHO).f_ref` and each `CF_mx` equals `−(Mx + (r_origin − r_hinge) × F)_x / compute_moment_reference(...).m_ref` (and likewise for y/z) — **ratio** equality, not round literals (the validated `f_ref ≈ 200.27` is not round, so `CF_x = −50/200.27 ≈ −0.250`, etc.), confirming the extractor reuses the helpers rather than re-deriving a reference inline (CC-3)
- **And** for a fixture whose deck hinge coincides with the particle origin the shift is zero and the moment ratio reduces to `−Mx / m_ref`, so the pre-existing round-number relationship is preserved (up to the sign) for the degenerate case
- **And** `CF_x` is **not** `allclose` to `+Fx / f_ref`, so a build that omits the sign fails this scenario rather than passing it vacuously
- **And** a separate config whose reference is the round `f_ref = m_ref = 100` (e.g. via the helper unit tests) is where the fixture's round forces/moments give exact-decimal coefficients — the dataset path asserts the (negated) **ratio**, the helper path asserts the **exact decimals** of the sign-free normalization

#### Scenario: Phase and wingbeat tag every timestep, no rows dropped

- **Given** a configuration with `frequency_fstar = 1.0` mapped to the committed fixture (whose `time` column is `0, 0.25, 0.5, 0.75, 1.0`), so `time · f*` reaches exactly `1.0` at the last row and crosses into the second wingbeat
- **When** `build_dataset` is called
- **Then** every timestep is retained (no startup-transient masking), each row's `phase` equals `(time · f*) mod 1` and lies in the half-open interval `[0, 1)`, and each row's `wingbeat` equals `floor(time · f*)` (integer cycle index, 0 for the first beat) — for this config `phase = [0, 0.25, 0.5, 0.75, 0.0]` and `wingbeat = [0, 0, 0, 0, 1]`
- **And** at the cycle boundary where `time · f* = 1.0` exactly, `phase = 0.0` (the boundary opens the next cycle; `phase` is never `1.0`) and `wingbeat = 1` — pinning the half-open-interval edge that an off-by-one would hide. (`frequency_fstar = 1.0` is required for the fixture's `time = 1.0` row to land on the boundary; at e.g. `f* = 0.85` no row would.)

#### Scenario: Empty force CSV yields no rows for that configuration

- **Given** a configuration whose IB-particle CSV has the header but **zero** data rows
- **When** `build_dataset` is called
- **Then** that configuration contributes zero rows (no error, no fabricated row), and the dataset comprises the rows of the remaining configurations — an empty contribution is explicit, not silently treated as a missing CSV

#### Scenario: Name-based parse is robust to column order

- **Given** an IB-particle CSV whose columns are present but reordered from the canonical schema
- **When** `build_dataset` is called
- **Then** it reads each column by name and produces the same coefficients as the canonically-ordered CSV (never positional)

#### Scenario: Held-out configuration split is carried through

- **Given** a manifest in which some configurations are labelled `split = "holdout"`
- **When** `build_dataset` is called
- **Then** every row carries its configuration's `split` value verbatim from the manifest (CC-4: the held-out **configuration** label is propagated, not re-derived)

#### Scenario: Complete build reports no drops

- **Given** a manifest in which every configuration has a present, non-empty CSV
- **When** `build_dataset` is called (default `allow_missing=False`)
- **Then** the returned `dropped` list is empty (`[]`) — the second tuple element's baseline is normative, not incidental

#### Scenario: Missing configuration CSV is rejected by default

- **Given** a manifest configuration whose IB-particle CSV **path does not exist on disk** (distinct from a present-but-header-only CSV, which yields zero rows per the prior scenario — the two are distinguished by **path existence**, not row count)
- **When** `build_dataset` is called with the default `allow_missing=False`
- **Then** it raises `ValueError` naming the missing configuration rather than silently emitting a short dataset

#### Scenario: Opt-in allow_missing skips and records the drop

- **Given** the same missing-CSV configuration
- **When** `build_dataset` is called with `allow_missing=True`
- **Then** it skips that configuration with a logged warning, emits the rows for the present configurations, and **returns the dropped configuration name(s) as the second element of its `(frame, dropped, provenance)` return** so the truncation can be recorded in run metadata (no silent caps)

### Requirement: Dataset units sidecar

The force-surrogate module SHALL emit a `dataset.units.json` sidecar for the extracted dataset via
the PR1 `write_units_sidecar` helper, declaring the unit of every **measured** column against the
existing dimensionless units vocabulary, and SHALL NOT introduce a new unit (every dataset quantity
is already expressible as `dimensionless`, `deg`, or `dimensionless (f*)`).

#### Scenario: Units sidecar validates against the dimensionless vocabulary

- **Given** an emitted `dataset.units.json`
- **When** it is read with `read_units_sidecar`
- **Then** it parses without error and maps `CF_x/CF_y/CF_z/CF_mx/CF_my/CF_mz`, `phase`, `time`, the raw forces/moments `Fx..Mz`, and `reynolds` → `"dimensionless"`; `stroke_amp_deg`/`pitch_amp_deg` → `"deg"`; `frequency_fstar` → `"dimensionless (f*)"`

#### Scenario: Non-measured columns are omitted

- **Given** an emitted `dataset.units.json`
- **When** its keys are inspected
- **Then** the string columns `config_name`/`split` and the bookkeeping counts `index`/`wingbeat` are absent (only measured columns are declared, mirroring the sweep-manifest units convention)

### Requirement: Dataset build provenance

The dataset build SHALL capture run provenance via the PR1 `capture_surrogate_run_metadata` helper,
requiring a pinned container **digest** (the dataset is downstream of the container CFD run) and a
**caller-supplied** timestamp, and SHALL record any configurations dropped under `allow_missing` so a
truncated corpus is auditable.

The provenance SHALL additionally record the **moment reference point** and the per-configuration
origin-to-hinge offset applied, so the frame travels with the corpus and the correction is
re-derivable from the committed parquet alone. This is provenance, not a unit declaration, and
SHALL NOT be added to `dataset.units.json`, whose closed vocabulary admits only unit strings.

The provenance SHALL likewise record the coefficients' **force sign convention**, under a third
top-level key `force_sign_convention` (see "Wing coefficients report the IB force and moment on the wing"). It is provenance, not a unit, and is likewise absent from `dataset.units.json`.

For a re-extraction that does **not** re-run the CFD, the recorded digest SHALL remain the digest of
the image that produced the underlying CFD data, not that of whatever host performed the
extraction — a corpus's provenance names what produced its measurements.

#### Scenario: Provenance records digest and caller timestamp

- **Given** a container image digest containing `sha256:` and a caller-supplied ISO-8601 timestamp
- **When** the dataset-build provenance is captured
- **Then** the metadata records the git commit, the supplied digest under `docker_image`, and the `timestamp` equal to the supplied value verbatim

#### Scenario: Dropped configurations are recorded under allow_missing

- **Given** a build run with `allow_missing=True` that skipped one or more configurations
- **When** the dropped names returned by `build_dataset` are passed to `capture_surrogate_run_metadata(..., extra={"dropped_configs": [...]})` and the metadata is written
- **Then** the dropped configuration names appear at the **top level** of the metadata under the `dropped_configs` key (because `capture_run_metadata` merges `extra` via `dict.update`, it is **not** nested under an `extra` sub-key), so the short corpus is never silent

#### Scenario: Mutable tag rejected

- **Given** a mutable image tag (e.g. `ghcr.io/talmolab/mosquito-cfd:latest`) with no `sha256:` digest
- **When** the dataset-build provenance is captured
- **Then** it raises `ValueError` (inherited from `capture_surrogate_run_metadata`) rather than recording provenance without a pinned image

#### Scenario: Moment reference point travels with the corpus

- **Given** a corpus extracted from decks whose hinge is 1.5 span-units inboard of the particle origin
- **When** its dataset-build provenance is read
- **Then** it names the wing hinge as the reference point for `CF_mx/CF_my/CF_mz`, records the applied offset `(0, 1.5, 0)`, and states that the raw `Mx/My/Mz` columns remain about the solver's own origin
- **And** these live under two top-level keys of the corpus `run_metadata.json`, fixed here so writer and guard are not specified independently:
  - `moment_reference`: `point` (`"wing_hinge"`), `definition` (`"docs/coordinate-convention.md#moments"`), `axes` (`"lab"`), `offset` (`"r_origin - r_hinge"`), `applies_to` (`["CF_mx", "CF_my", "CF_mz"]`), `raw_moments_about` (`"particle_origin"`), and `configs.<name>` with `origin`, `hinge`, `offset` (3-lists), `deck` (the manifest `input_file`), `deck_sha256`, and `deck_sha256_verified_against` (the anchoring metadata file's path, in posix form and not resolved, or `null`)
  - `extraction_inputs`: `input_dir` (the `--input-dir` exactly as given, posix separators — **not** resolved, since resolving a mapped drive records a machine-specific network path; `csv_sha256` is the inputs' identity and the directory only a locator), `csv_name`, and `csv_sha256.<name>` — the sha256 of the exact bytes of each consumed IB-particle CSV
- **And** the per-configuration values are the ones extraction **applied**, returned by `build_dataset` alongside the frame, not re-derived by the driver
- **And** `dataset.units.json` is unchanged in shape — still a flat column-to-unit map over exactly the measured columns

#### Scenario: Re-extraction preserves the CFD digest

- **Given** a committed corpus whose provenance records the digest of the image its CFD ran under
- **When** the corpus is re-extracted from the same raw outputs without re-running the CFD
- **Then** the regenerated provenance records the **same** digest, not the digest of any image used to perform the re-extraction

#### Scenario: A failed write leaves the previous outputs in place

- **Given** an extraction whose dataset, units sidecar or provenance cannot be written
- **When** `extract_forces.py` runs
- **Then** every output is first written in full to a temporary beside its target, and nothing is moved into place until all writes succeeded, so a failure **while writing** leaves every previous output unchanged
- **And** the dataset parquet is moved into place **last**, after its units sidecar and provenance, because three renames cannot be atomic
- **And** a failure **while moving** raises an error naming the outputs already replaced, and keeps the temporaries not yet moved, rather than silently leaving a new parquet beside stale provenance
- **And** duplicate output paths and directory targets are rejected before anything is written

#### Scenario: Force sign convention travels with the corpus

- **Given** a corpus extracted after `fix-wing-force-sign-convention`
- **When** its `run_metadata.json` is read
- **Then** it carries `force_sign_convention` equal to `{"coefficients": "on_wing", "raw_columns": "on_fluid", "raw_source": "IAMReX kernel.ib_force / kernel.ib_moment", "applies_to": ["CF_x", "CF_y", "CF_z", "CF_mx", "CF_my", "CF_mz"], "definition": "docs/coordinate-convention.md#force-and-moment-sign"}`, written by the extraction driver and checked against **both committed corpora** by a CI test
- **And** each committed `dataset.units.json` equals its pinned key/value literal (the sign is not declared there)

### Requirement: Force-only dataset scope guard

The dataset extractor SHALL derive all forces and moments from the IB-particle CSV alone and SHALL
NOT read AMReX plotfiles or velocity/pressure fields (CC-6). The force-only path keeps the dataset
build cluster-free and sidesteps the velocity-field-in-plotfiles issue entirely.

The per-configuration **deck** named by the manifest's `input_file` entry is an additional
permitted input, read solely for its declared moment reference point (`particle_inputs.hinge_*`
and `particle_inputs.{x,y,z}`). Decks are committed text files, so this preserves the cluster-free
property; it does not relax the plotfile/field prohibition.

#### Scenario: Extraction consumes only the CSV, manifest and decks

- **Given** the dataset-build inputs
- **When** `build_dataset` is called
- **Then** it requires only the IB-particle CSV(s), `sweep_manifest.json`, and the per-configuration decks that manifest's `input_file` entries name — it neither accepts nor requires a plotfile/field path — and runs with no cluster, GPU, or AMReX plotfile present

### Requirement: Per-configuration cluster run command construction

The force-surrogate module SHALL build, as a **pure function** of a sweep configuration, the
RunAI `workspace exec` command that runs one configuration's force-only CFD through the pinned
container. The command SHALL wrap the validated IAMReX launch
(`mpirun --allow-run-as-root -np 1 <iamrex_binary> <deck>`) with the per-configuration container
run directory `<container_workspace>/<runs_subdir>/<name>` as the working directory (so IAMReX
writes its IB-particle CSV there), SHALL stage `wing.vertex` into that working directory (the
deck's `particle_inputs.geometry_file = wing.vertex` is resolved relative to the working
directory), and SHALL reference the deck by its `input_file` path under the container workspace.
Command construction SHALL perform no I/O and SHALL NOT import `subprocess` or any cluster client.

#### Scenario: Command targets the per-config run directory and deck

- **Given** a config `{name: "s35_f085_p30", input_file: "inputs/inputs.3d.s35_f085_p30", max_step: 4706}` and `workspace = "sweep-runner"`
- **When** `build_run_command` is called with the default container workspace `/workspace`
- **Then** it returns `["runai", "workspace", "exec", "sweep-runner", "--", "sh", "-c", <inner>]`
- **And** `<inner>` sets the working directory to `/workspace/runs/s35_f085_p30`, copies the staged `wing.vertex` into that directory, and runs `mpirun --allow-run-as-root -np 1 <iamrex_binary> /workspace/inputs/inputs.3d.s35_f085_p30`

#### Scenario: Every corpus configuration yields a distinct, correctly-targeted command

- **Given** the committed `examples/prelim_sweep/sweep_manifest.json` (27 configs)
- **When** `build_run_command` is called for each config
- **Then** it produces 27 commands, each whose run directory ends in that config's `name` and whose deck path ends in that config's `input_file`, with no two commands sharing a run directory

#### Scenario: Command construction is pure (no cluster, no I/O)

- **Given** a single config dict
- **When** `build_run_command` is called with no cluster, GPU, or container present
- **Then** it returns the command list without reading or writing any file and without invoking RunAI

### Requirement: Per-configuration output layout matches the dataset driver contract

The runner SHALL write each configuration's IB-particle force CSV to
`<output-root>/<name>/<csv-name>` — the **exact** path that the merged dataset driver
(`scripts/extract_forces.py`) resolves from its `--input-dir <output-root>`. This guarantees the
PR4 extractor consumes the runner's output with no glue. The CSV filename SHALL default to the
IAMReX per-run name `IB_Particle_1.csv`, which is **verified** against real IAMReX output on the A40
corpus (PR #18, issue #19), and SHALL remain **operator-overridable** (a `csv_name` parameter /
`--csv-name` flag, mirroring `extract_forces.py`) as a defensive escape hatch in case a future solver
build writes forces under a different name. Live source comments SHALL NOT describe the name as
assumed or unverified.

#### Scenario: Runner output is the path the extractor reads

- **Given** an `output-root` and a config named `s45_f100_p45`
- **When** the runner completes that config
- **Then** its CSV is at `<output-root>/s45_f100_p45/IB_Particle_1.csv`
- **And** this equals the path `scripts/extract_forces.py` resolves for that config from `--input-dir <output-root>` (`<input-dir>/<name>/IB_Particle_1.csv`)

#### Scenario: The CSV name is operator-overridable

- **Given** a `csv_name` of `forces.csv` (the solver wrote forces under a different name than the default)
- **When** the runner completes a config named `a`
- **Then** it verifies and records `<output-root>/a/forces.csv` (not the default `IB_Particle_1.csv`), and the run metadata's `ib_particle_csv` is `a/forces.csv` — so a wrong default costs a flag, not a re-run of the corpus

#### Scenario: Live comments state the CSV name as verified

- **Given** `force_surrogate/runner.py`, `force_surrogate/run_one_config.py` and `cluster/argo/workflow-templates/force-surrogate-single-config.yaml`
- **When** each whole file is read
- **Then** none contains `assum` or `not yet verified` anywhere (case-insensitive; these are the only hits today), and each file contains the phrase `verified against the A40 corpus (PR #18)`

### Requirement: Per-run cluster provenance with pinned digest

Each completed configuration run SHALL emit a `run_metadata.json` via the force-surrogate
provenance helper `capture_surrogate_run_metadata`, requiring a pinned container **digest**
(containing `sha256:`) and a **caller-supplied** timestamp (CC-1). The metadata SHALL record the
digest, the timestamp verbatim, and portable provenance (the configuration name, the deck's
manifest-relative path — its `input_file`, the same portable identifier PR4 uses — and its SHA256,
and the exact logical command), and SHALL NOT record absolute host mount paths. A missing or mutable-tag digest SHALL be rejected **before** any
container run is launched.

#### Scenario: Provenance records the pinned digest and caller timestamp

- **Given** a container image reference containing `sha256:` and a caller-supplied ISO-8601 timestamp
- **When** a configuration run completes
- **Then** its `<output-root>/<name>/run_metadata.json` records the digest under `docker_image`, the `timestamp` equal to the supplied value verbatim, the config name, and the deck's SHA256

#### Scenario: Mutable tag rejected up front

- **Given** a mutable image tag (e.g. `ghcr.io/talmolab/mosquito-cfd:latest`) with no `sha256:` digest
- **When** `run_sweep` is called
- **Then** it raises `ValueError` (inherited from `capture_surrogate_run_metadata`) before any configuration's run command is issued to the executor

#### Scenario: Recorded provenance is portable

- **Given** a completed run's `run_metadata.json`
- **When** every nested string value is inspected
- **Then** no value is an absolute host mount path (none matches a `^[A-Za-z]:\\` drive-letter path nor starts with `/hpi/`); the **deck** is identified by its manifest-relative path (`deck`, the config's `input_file`) plus its SHA256 (`deck_sha256`), while the recorded **command** embeds portable container (`/workspace/...`) paths — two intentionally different fields
- **And** the metadata has no `inputs.file` key (the deck id is supplied via `extra=`, not via `inputs_file=`, because the base capture records an absolute `inputs.file` path when given `inputs_file=`)

### Requirement: Run completion verification

The runner SHALL verify each configuration's IB-particle CSV is complete: the file SHALL exist,
its header SHALL equal the documented 29-column IB-particle schema (`IB_PARTICLE_COLUMNS`, reused
from the dataset module — not re-listed), and its data-row count SHALL be at least
`max_step · threshold` (default threshold 0.99, configurable). A missing, empty (header-only), or
short CSV SHALL be flagged incomplete with a distinguishing reason; a full-length CSV SHALL pass.

#### Scenario: Full-length CSV passes

- **Given** an IB-particle CSV with the correct 29-column header and `max_step` data rows
- **When** `check_completion` is called with that config's `max_step`
- **Then** it reports complete with `rows == max_step` and `reason == "ok"`

#### Scenario: Empty and short CSVs are flagged incomplete

- **Given** a header-only CSV (zero data rows), and separately a CSV with fewer than `max_step · threshold` data rows
- **When** `check_completion` is called
- **Then** the header-only CSV is incomplete with `reason == "empty"` and the short CSV is incomplete with `reason == "short"`

#### Scenario: Missing CSV and wrong header are distinguished

- **Given** a config whose CSV **path does not exist**, and separately a CSV whose first line is not the 29-column schema
- **When** `check_completion` is called
- **Then** the missing path is incomplete with `reason == "missing"` (not an error — this is the resume signal) and the mis-headed CSV is incomplete with `reason == "bad_header"`

#### Scenario: Row-count threshold boundary is exact

- **Given** a `max_step` and `threshold` whose product is non-integer (e.g. `max_step = 4706`, `threshold = 0.99` → `ceil(max_step · threshold) = 4659`)
- **When** `check_completion` is called on a CSV with exactly `ceil(max_step · threshold)` data rows, and separately on one with exactly one fewer
- **Then** the first is complete (`reason == "ok"`) and the second is incomplete (`reason == "short"`) — the boundary is `rows >= ceil(max_step · threshold)`, pinning the off-by-one
- **And** the data-row count is correct whether or not the CSV ends in a trailing newline, and whether its line ending is `\n` or `\r\n` (a trailing newline is not counted as an extra data row)

### Requirement: Idempotent resume of a partial corpus

The runner SHALL skip any configuration whose IB-particle CSV already passes the completion check,
so that re-running over a partially-completed corpus resumes rather than recomputes (the A40
allocation is preemptible). The skip SHALL be logged and reported, never silent, and SHALL pair
with the dataset extractor's `allow_missing` so a still-incomplete corpus is auditable downstream.
Resume SHALL be enabled by default and disable-able by the caller.

#### Scenario: Already-complete configuration is skipped, the rest run

- **Given** an `output-root` in which one config's `IB_Particle_1.csv` already passes the completion check and the others are absent, with `resume=True`
- **When** `run_sweep` is called
- **Then** the already-complete config has `status == "skipped"` and **no** run command is issued to the executor for it
- **And** every other config has a run command issued and (on a successful executor) `status == "completed"`

#### Scenario: Resume can be disabled

- **Given** the same already-complete config with resume disabled
- **When** `run_sweep` is called
- **Then** a run command **is** issued for that config (it is re-run, not skipped)

#### Scenario: A partial (short) CSV is re-run, not skipped

- **Given** an `output-root` where one config's `IB_Particle_1.csv` exists but has fewer than `max_step · threshold` rows (a preempted run), with `resume=True`
- **When** `run_sweep` is called
- **Then** that config is **re-run** (a command is issued, `status != "skipped"`) — resume skips only configs that pass the completion check, never configs whose CSV is merely present, so a preempted partial run is correctly resumed rather than mistaken for complete

### Requirement: Cluster-free injected executor seam (force-only)

The runner SHALL take the container launch as an **injected executor** so all of its logic is
testable without RunAI, a GPU, or a container (CC-2). The executor SHALL be a callable
`executor(command, *, cwd) -> ExecResult`; the tested library SHALL NOT import `subprocess` or a
cluster client (those live only in the thin driver's real executor). This runner (the local/dev
`runai exec` fallback path, `examples/prelim_sweep/sweep_manifest.json`-scoped) SHALL operate
**force-only** (CC-6): it launches only the force-only decks (`amr.plot_int = -1`) and reads/writes
only the IB-particle CSV — it neither accepts nor requires any plotfile or velocity/pressure-field
path. This scope is specific to this runner module and the coarse corpus it is documented against;
it does not constrain what deck content the separate cluster-side Argo orchestration (a different
requirement, below) submits for a different corpus.

#### Scenario: Full sweep runs against an injected fake executor

- **Given** a fake executor that records each command and writes a synthetic full-length `IB_Particle_1.csv` into the per-config directory
- **When** `run_sweep` is called over a manifest with no cluster, GPU, or container present
- **Then** it completes, the recorded commands match `build_run_command` for each config, and each config's CSV + `run_metadata.json` are written under `<output-root>/<name>/`

#### Scenario: No plotfile or field path is consumed or produced

- **Given** the runner inputs
- **When** `run_sweep` is called
- **Then** it requires only the manifest, the output root, and the executor — it neither accepts nor requires a plotfile/field path — and the constructed commands reference only the force-only deck and the IB-particle CSV (no plotfile output)

### Requirement: Sweep input validation is fail-fast

The runner SHALL validate the sweep before launching any container run, so a malformed corpus
never wastes A40 time or surfaces a bare `KeyError` deep in the loop. `run_sweep` SHALL return one
`RunOutcome` per configuration, SHALL reject a configuration missing the keys it consumes
(`input_file`, `max_step`) with a clear `ValueError` naming the configuration and the missing key
(the published manifest validator does not require these keys), SHALL reject a **non-positive
`max_step`** (which could never satisfy the completion check), SHALL reject duplicate configuration
names (which would collide on the same `<output-root>/<name>/` directory), and SHALL handle an empty
manifest without error. All such validation SHALL occur **before** any run command is issued to the
executor.

#### Scenario: One outcome per configuration

- **Given** a manifest with `N` configurations and a successful executor
- **When** `run_sweep` is called
- **Then** it returns exactly `N` `RunOutcome`s, one per configuration in manifest order

#### Scenario: Configuration missing a consumed key is rejected before any run

- **Given** a manifest configuration lacking `input_file` (or lacking `max_step`)
- **When** `run_sweep` is called
- **Then** it raises `ValueError` naming the configuration and the missing key, and **no** run command is issued to the executor (a bare `KeyError` is never surfaced, because the published `load_manifest_configs` validator does not require `input_file`/`max_step`)

#### Scenario: Non-positive max_step is rejected before any run

- **Given** a manifest configuration with `max_step <= 0`
- **When** `run_sweep` is called
- **Then** it raises `ValueError` naming the configuration before any run command is issued (a non-positive `max_step` can never satisfy `rows >= ceil(max_step · threshold)` and would burn an A40 slot that can never be marked complete)

#### Scenario: Duplicate configuration names are rejected before any run

- **Given** a manifest with two configurations sharing a `name`
- **When** `run_sweep` is called
- **Then** it raises `ValueError` (inherited from `load_manifest_configs`) before any run command is issued — two configs with the same name would otherwise collide on `<output-root>/<name>/`

#### Scenario: Empty manifest yields no outcomes

- **Given** a manifest whose `configs` list is empty
- **When** `run_sweep` is called
- **Then** it returns `[]` without error and issues no run command

### Requirement: Failed runs are isolated and surfaced

The runner SHALL record a configuration whose run does not produce a complete CSV — the executor
returns a nonzero `returncode`, **the executor raises an exception**, or the executor returns zero
but the post-run completion check still reports incomplete (short/empty CSV) — with
`status == "failed"`. It SHALL log every failure (never silent) and SHALL NOT abort the remaining
configurations (so one bad config — including a transient cluster/WSL error that raises — does not
lose the 65-minute corpus; resume retries it on a later run). The post-run completion check SHALL be
authoritative over the executor return code. The thin driver SHALL exit non-zero if any
configuration's outcome is `failed`.

#### Scenario: Nonzero executor return is recorded as failed and the sweep continues

- **Given** a fake executor that returns `ExecResult(returncode=1)` for one configuration and succeeds for the rest
- **When** `run_sweep` is called
- **Then** that configuration's outcome is `status == "failed"`, the failure is logged, every other configuration still runs, and `run_sweep` returns one outcome per configuration

#### Scenario: A run that completes but leaves a short CSV is failed

- **Given** a fake executor that returns `ExecResult(returncode=0)` but writes a header-only (or short) `IB_Particle_1.csv`
- **When** `run_sweep` is called
- **Then** that configuration's outcome is `status == "failed"` — the post-run completion re-check is authoritative, not the return code — and its failure is logged

#### Scenario: An executor that raises is isolated as failed

- **Given** a fake executor that **raises** an exception (e.g. an `OSError`, as the real WSL/`subprocess` executor would on a transient cluster error or missing `wsl`) for one configuration and succeeds for the rest
- **When** `run_sweep` is called
- **Then** that configuration's outcome is `status == "failed"` (the exception is caught, logged, and recorded), every other configuration still runs, and the corpus is not aborted

#### Scenario: Driver exits non-zero when any configuration failed

- **Given** a run in which at least one configuration's outcome is `failed`
- **When** the thin driver `scripts/run_sweep.py` `main()` returns
- **Then** its exit code is non-zero, so an operator's unattended corpus run surfaces the incomplete corpus rather than reporting success

### Requirement: Per-run solver output is captured to a log

Each configuration whose run is launched (i.e. not skipped by resume) SHALL have the executor's
captured stdout and stderr written to a per-run log file `<output-root>/<name>/run.log`, so a
failed or anomalous run on an unattended corpus is diagnosable from the solver's own output rather
than from `status` alone. The log SHALL be written for both completed and failed runs — including a
run whose executor **raised**, whose exception is recorded in the log — and the per-run
`run_metadata.json` SHALL reference the log by its relative path.

#### Scenario: Completed run writes the solver output to run.log

- **Given** a fake executor that returns stdout `"…max.abs.u …"` (and possibly stderr)
- **When** `run_sweep` completes a configuration
- **Then** `<output-root>/<name>/run.log` exists and contains the captured stdout (and stderr), and the run metadata's `log` field is `<name>/run.log`

#### Scenario: A failed run's diagnostics are captured

- **Given** a configuration whose executor fails — a nonzero return carrying stderr (e.g. `"IAMReX error: …"`), or an executor that raises (whose exception is recorded as the run's stderr)
- **When** `run_sweep` is called
- **Then** that configuration's `run.log` contains the failure diagnostics (the stderr text, or the raised exception's representation), so the failure is debuggable without re-running — while the corpus still continues

#### Scenario: A skipped run does not overwrite its log

- **Given** a configuration already complete (resume skips it)
- **When** `run_sweep` is called with `resume=True`
- **Then** no executor runs for it and no new `run.log` is written for it (its prior run artifacts are untouched, parity with its metadata)

### Requirement: Per-run provenance records the compute node's hardware

The per-run provenance SHALL record the hardware that actually ran the CFD — the **compute node
inside the container** (the cluster GPU) — and SHALL NOT present the **driver host** (the machine
that orchestrates the run) as the simulation hardware. Because the runner executes locally and
launches the simulation remotely via the injected executor, the base metadata capture's *local*
hardware probe is misleading. The runner SHALL capture the compute node's GPU via the executor (an
`nvidia-smi` query in the container) and record it under `hardware`. If the probe fails — a nonzero
return or a raised exception — the runner SHALL record an explicit *unavailable* marker rather than
the driver host's hardware, and SHALL NOT abort the sweep. The probe SHALL be **lazy**: it runs only
when a configuration is about to run, so a fully-resumed (already-complete) corpus issues no probe.

#### Scenario: Recorded hardware is the compute node, not the driver host

- **Given** an executor whose in-container `nvidia-smi` probe reports a cluster GPU (e.g. `NVIDIA A40`)
- **When** `run_sweep` completes a configuration
- **Then** that run's `run_metadata.json` `hardware` records the **compute** GPU (its `gpus` list carries the A40's model/memory/driver, and a `source` of `"container"`), and does **not** present the driver host's GPU as the simulation hardware

#### Scenario: A failed hardware probe is recorded honestly, not as the driver host

- **Given** an executor whose `nvidia-smi` probe fails (returns nonzero, or raises)
- **When** `run_sweep` runs a configuration
- **Then** the run's `hardware` records an explicit `"unavailable"` marker naming the workspace, the driver host's GPU is **not** recorded as the compute hardware, and the sweep still completes the configuration (the probe failure is logged, never silent, and never fatal)

#### Scenario: The hardware probe is lazy

- **Given** a corpus in which every configuration already passes the completion check (resume skips all)
- **When** `run_sweep` is called with `resume=True`
- **Then** **no** executor command is issued at all — including no hardware probe — so a fully-complete corpus remains a no-op (the probe is captured only on the first configuration that actually runs)

#### Scenario: The probe command is pure and force-only

- **Given** a workspace name
- **When** `build_probe_command` is called
- **Then** it returns a `runai workspace exec … nvidia-smi --query-gpu=… --format=csv,noheader,nounits` command without performing any I/O, and the command reads only GPU metadata — no plotfile, field, or simulation side effect

### Requirement: Single-configuration pod run

The force-surrogate module SHALL provide a per-configuration run entrypoint suitable for a
container whose **main process is the CFD run itself** (so the orchestrator manages its lifecycle,
with no remote exec stream to drop and no orphaned GPU process). For one sweep configuration it SHALL
stage `wing.vertex` into the run directory, invoke `mpirun` through an **injected runner seam** (so
the logic is unit-tested cluster-free, CC-2), write the run's captured output to `run.log`, verify
completion via the published `check_completion` (29-column header + rows ≥ `ceil(max_step · threshold)`),
and write a per-run `run_metadata.json` via `capture_surrogate_run_metadata` recording the pinned
container **digest**, the deck's manifest-relative path and SHA256, a **caller-supplied** timestamp,
and the orchestrator provenance (workflow uid, pod, node, retry attempt). The entrypoint SHALL signal
**non-zero on an incomplete run** so the orchestrator retries, and the per-run output path SHALL match
PR4's `<output-root>/<name>/IB_Particle_1.csv` driver contract. For this pod transport the hardware
provenance is captured **natively** (the base local probe), **superseding** the PR3 laptop driver's
exec-probe `source: "container"` path (the pod runs *on* the compute GPU, so no probe is needed).

#### Scenario: Completed run writes the checked output and provenance

- **Given** a config and an injected runner that writes a full-length `IB_Particle_1.csv` into the run directory
- **When** `run_config` is called
- **Then** the run's status is `"completed"`, `<output-root>/<name>/IB_Particle_1.csv` passes `check_completion`, `run.log` holds the runner's output, and `<output-root>/<name>/run_metadata.json` records the `sha256:` digest under `docker_image`, the deck SHA256, the timestamp verbatim, the `mpirun` command, and the supplied orchestrator provenance (workflow uid / pod / node / retry)

#### Scenario: Wing geometry is staged into the run directory

- **Given** a config and an injected runner that writes a full-length `IB_Particle_1.csv`
- **When** `run_config` is called
- **Then** the wing geometry (`wing.vertex`) is present in the run directory (`<output-root>/<name>/wing.vertex`) and byte-identical to the source vertex file — the CFD deck resolves its geometry relative to the run directory, so an unstaged geometry would be a silent solver failure rather than a `check_completion` failure

#### Scenario: Incomplete run signals retry

- **Given** an injected runner that returns success but writes a short (or empty) CSV, or returns non-zero
- **When** `run_config` is called and then the `main()` entrypoint returns
- **Then** the run's status is `"failed"`, a `run_metadata.json` is still written (the attempt is auditable, `status = "failed"`), and `main()` returns a **non-zero** exit code so the orchestrator retries the configuration on a fresh pod

#### Scenario: Native compute hardware is recorded (no exec probe)

- **Given** `run_config` running inside the pod that executes the CFD on the GPU
- **When** the run metadata is captured
- **Then** the `hardware` block is the base local capture (`get_hardware_info`: `hostname` present; the override-only keys `source`/`workspace` **absent**), since the pod runs on the compute node itself — it does **not** use an in-container exec probe (which the laptop driver needed) and does not record a different host. This is provable **cluster-free, with no GPU**: the entrypoint does **not** import `capture_compute_hardware`/`build_probe_command` and `run_config` takes no `hardware`/`compute_hardware`/`executor` parameter (asserted structurally via AST + signature), and the output-shape assertion never requires `gpus` to be non-empty (CI has no GPU)

#### Scenario: Mutable tag rejected

- **Given** a mutable image tag (no `sha256:` digest)
- **When** `run_config` writes its provenance
- **Then** it raises `ValueError` (inherited from `capture_surrogate_run_metadata`) rather than recording an unpinned image

#### Scenario: Malformed configuration fails fast (no wasted A40 retries)

- **Given** a non-positive `max_step` (or an empty `input_file`/`name`) passed to `run_config`, or a missing/non-integer `--max-step` on the `main()` CLI
- **When** `run_config` / `main()` is invoked
- **Then** `run_config` raises a clear `ValueError` naming the configuration and the offending field, and `main()`'s argparse rejects a missing/non-integer flag with a non-zero exit — the published `load_manifest_configs` validator does **not** require `input_file`/`max_step`, so a hopeless config is rejected **once**, not retried five times on the A40

#### Scenario: A raised runner is a clean failure, not a crash

- **Given** an injected `mpi_runner` that **raises** (e.g. the real subprocess hitting a missing binary or a transient `OSError`)
- **When** `run_config` is called
- **Then** it records `status == "failed"` with the exception captured in `run.log`, still writes the `run_metadata.json` (`status="failed"`), and `main()` returns a non-zero exit code — a **clean** pod failure the orchestrator retries, not an uncaught traceback

#### Scenario: Provenance is portable

- **Given** a completed run's `run_metadata.json`
- **When** every nested string is inspected
- **Then** no value is an absolute host mount path (no `^[A-Za-z]:\\` drive-letter path, none starting with `/hpi/`); the deck is identified by its manifest-relative path plus SHA256, and the recorded command uses container (`/workspace/...`) paths

### Requirement: Cluster-side Argo orchestration of the corpus

The repository SHALL provide Argo Workflows artifacts that run the committed 27-config corpus
robustly on the cluster as the production path, **superseding** the laptop `runai exec` driver (which
is retained as a documented local/dev fallback). Each configuration SHALL run as its own pod whose
main process is the CFD run, with a full-GPU request, run-as-root for `mpirun`, and automatic retries;
the workflow SHALL fan out over the configurations declared in `sweep_manifest.json` under a bounded
concurrency, and SHALL gate overall success on every configuration's CSV passing the completion check.
The workflow itself SHALL be agnostic to whatever `amr.plot_int`/`ns.init_iter`/`ns.cfl` values the
configs' decks actually contain — it neither inspects nor constrains those values, since its own steps
(`validate`, the fan-out, `verify-complete`) only ever read/write the IB-particle CSV, regardless
of whether the submitted corpus is force-only or field-capture-enabled.

The committed default `activeDeadlineSeconds` SHALL be at least the value the submission script's own
auto-scale formula computes for the full corpus at the committed `parallelism`, and SHALL additionally
accommodate the retry headroom that the configured `retryPolicy` makes reachable, so that submitting
with committed defaults cannot under-provision the deadline. The same default SHALL be applied to
every committed workflow that carries one, including the smoke workflow, whose value no command-line
flag can patch.

#### Scenario: Each config gets a dedicated GPU, runs as root, and is retried

- **Given** the `force-surrogate-single-config` WorkflowTemplate
- **When** a configuration runs under it
- **Then** each config gets a **dedicated full A40** (the template declares `resources.limits` `nvidia.com/gpu: 1` — no fractional sharing, so IAMReX's ~34 GB never collides), runs **as root** for `mpirun` (`securityContext` `runAsUser: 0`), and a dropped/preempted run is **retried on a fresh pod** (`retryStrategy` with a limit + backoff); it is annotated `runai/preemptible: "true"`, sets `serviceAccountName: default` in namespace `runai-talmo-lab`, and invokes `mosquito_cfd.force_surrogate.run_one_config`. These load-bearing fields are verified **cluster-free** by asserting them in the manifest (each in its correct block — `nvidia.com/gpu: 1` under `limits:`, `runAsUser: 0` under `securityContext`); **`argo lint` is the authoritative structural validator**.

#### Scenario: Workflow fans out over the manifest configs (not a hardcoded list)

- **Given** the `force-surrogate-sweep` Workflow
- **When** a sweep runs
- **Then** its per-config tasks are **derived from `sweep_manifest.json`** (an `extract-configs` step using `load_manifest_configs` feeds a `withParam` fan-out — there is no hardcoded list of the 27 `s*_f*_p*` config names), under a bounded `parallelism` parameter (default 3), with the container image pinned by an `@sha256:` parameter at submit time, the prelim_sweep workspace mounted, and `serviceAccountName: default`

#### Scenario: Concurrency and total runtime are bounded

- **Given** the `force-surrogate-sweep` Workflow
- **When** it is submitted
- **Then** concurrent GPU pods are capped by the workflow's spec-level `parallelism` (default 3 — the limited A40 quota, not an unbounded 27-way burst; a literal, since Argo's `parallelism` is an `int` field that takes no `{{...}}` parameter) and the run is bounded by `activeDeadlineSeconds`, so a wedged run is killed rather than holding the quota indefinitely; per-pod `retryStrategy` backoff (not the deadline) handles transient failures

#### Scenario: The committed deadline is not below the script's own formula

- **Given** the committed `parallelism` and the full corpus's configuration count
- **When** the submission script's auto-scale formula is evaluated for them
- **Then** the committed `activeDeadlineSeconds` is greater than or equal to the computed value
- **And** it additionally accommodates at least two preemption retries of the longest configuration at
  the documented per-config cost

#### Scenario: The smoke workflow carries the same committed deadline

- **Given** the committed smoke workflow
- **When** its `activeDeadlineSeconds` is inspected
- **Then** it equals the same committed default as the sweep workflow, not a smaller,
  workflow-specific value
- **And** no `--parallelism` or `--active-deadline-seconds` flag passed to a smoke submission can
  override it

#### Scenario: A stale or mismatched image is caught before any GPU pod

- **Given** the workflow's `validate` step, which runs the pinned image **before** the fan-out
- **When** the pinned image does not contain `run_one_config` (a digest pinned before the module shipped), or the recorded `docker-digest` is a mutable tag, or `image != docker-digest` (a half-override that would record a digest the container was not built from), or `sweep_manifest.json`/`wing.vertex` is unmounted, or a config lacks `input_file`/`max_step`
- **Then** `validate` **fails the workflow immediately** — before any GPU pod is scheduled — so the mistake costs seconds, not 27 configs × 5 retries of A40 time (it imports the module, runs `validate_image_digest(docker-digest)`, asserts `image == docker-digest`, and preflights the mounted manifest, geometry, and per-config keys)

#### Scenario: Completion is gated by check_completion, not assumed

- **Given** the workflow's final `verify-complete` step
- **When** the fan-out finishes
- **Then** that step runs **`check_completion`** over **every** configuration's `IB_Particle_1.csv` and **fails the workflow** if any configuration is incomplete — overall success means a complete corpus, not merely that pods exited

#### Scenario: Dataset extraction is not in scope of the workflow

- **Given** the sweep workflow
- **When** its steps are inspected
- **Then** it produces the per-config IB-particle CSV corpus and gates completeness, but contains **no** dataset-build step (no `extract_forces`/`dataset.parquet`) and **no** plotfile/field-reading step (PR4's `extract_forces.py` remains the downstream local step, and never reads plotfiles regardless of whether the submitted corpus is force-only or field-capture-enabled)

### Requirement: Held-out-configuration train/validation/test split

The force-surrogate trainer SHALL evaluate on **held-out configurations**, not held-out timesteps
within a run (CC-4). The 6 configurations labelled `split == "holdout"` in the dataset (carried
verbatim from `sweep_manifest.json`) SHALL be the **test** set and SHALL NOT be used for training or
model selection. A **configuration-level validation** set SHALL be carved from the 21 training
configurations by a seeded selection for early-stopping / model selection. The three configuration
sets (train, validation, test) SHALL be mutually disjoint, and the assignment SHALL be reproducible
from the seed. (This is the **model-side** split that *consumes* the `split` label; it is distinct
from the sweep-generation requirement *Held-out configuration split is seeded, non-corner, and
label-only*, which *assigns* that label at sweep-generation time.) A dataset missing the `split`
column, with no `holdout` configurations, or whose seeded validation carve would be empty SHALL
raise a clear `ValueError` rather than silently producing an empty test or validation set.

#### Scenario: Holdout configs are exactly the dataset holdout label

- **Given** the committed dataset whose 6 `split == "holdout"` configurations are `s35_f085_p45, s45_f085_p60, s45_f100_p60, s45_f115_p60, s55_f085_p45, s55_f115_p45`
- **When** `make_config_splits` is called
- **Then** the **test** configuration set equals exactly those 6 names, taken from the `split` column (never re-derived), and no holdout configuration appears in the train or validation sets

#### Scenario: Validation is carved at the configuration level from the training configs

- **Given** the 21 `split == "train"` configurations
- **When** `make_config_splits` is called with a fixed seed
- **Then** a non-empty validation set of **whole configurations** is selected from those 21 (every row of a validation configuration is a validation row — no configuration is split across train and validation), the train and validation configuration sets are disjoint and together cover all 21 training configurations, and neither contains any holdout configuration

#### Scenario: Split is seed-reproducible and seed-sensitive

- **Given** the same dataset
- **When** `make_config_splits` is called twice with the same seed, then once with a different seed
- **Then** the two same-seed calls produce identical train/validation/test configuration sets, and the different-seed call leaves the **test** set unchanged (it is always the 6 holdout configs) while it MAY change which training configs are held for validation — proving the holdout set is fixed by the label and only the validation carve is seeded
- **And** the seeded validation carve selects configurations from the **sorted** unique config-name list (`sorted(unique(config_name))`) before sampling, so the selection is reproducible across pandas versions (not dependent on groupby/unique row order)

#### Scenario: Malformed split raises rather than silently emptying a set

- **Given** a dataset that is missing the `split` column, has zero `split == "holdout"` configurations, or is so small that the seeded validation carve would select zero configurations
- **When** `make_config_splits` is called
- **Then** it raises a clear `ValueError` naming the problem (no `split` column / no holdout configs / empty validation carve) rather than returning an empty test or validation set that would silently train on a malformed corpus

### Requirement: Surrogate input and target construction

The trainer SHALL build inputs and targets from the dataset without re-deriving any coefficient math
(CC-3 — it consumes the dataset's already-normalized `CF_*` columns). By default inputs SHALL be
`[stroke_amp_deg, frequency_fstar, pitch_amp_deg, sin(2π·phase), cos(2π·phase)]` (cyclic phase
encoding; **Reynolds is excluded** because it is a deterministic function of `(φ, f*)` under the
ν\*-fixed policy and carries no independent information). An optional integer `phase_harmonics = H`
(default `1`, `H ≥ 1`) SHALL append, after those five columns, `sin(2π·h·phase)` and
`cos(2π·h·phase)` for `h = 2..H`, named `phase_sin_h{h}` and `phase_cos_h{h}` in that order, giving
`3 + 2H` columns. At the default the matrix, its column names, the checkpoint's `feature_names` and
every `metrics.json` key SHALL be bitwise identical to the behaviour before this option existed. The
harmonic count SHALL be recoverable from the feature names alone (`phase_harmonics_from_features`),
so a checkpoint needs no new key. Targets SHALL be the six coefficients
`CF_x, CF_y, CF_z, CF_mx, CF_my, CF_mz`. The trainer SHALL filter to the **converged beat**
(`wingbeat ≥ 1`) before training and evaluation. Feature and target standardization statistics SHALL
be fit on **training rows only** (no validation/holdout leakage).

#### Scenario: Feature columns are the kinematics knobs plus cyclic phase

- **Given** a dataset slice
- **When** `build_features` is called with the default `phase_harmonics`
- **Then** the returned feature matrix has exactly five columns named `stroke_amp_deg, frequency_fstar, pitch_amp_deg, phase_sin, phase_cos`, where `phase_sin = sin(2π·phase)` and `phase_cos = cos(2π·phase)`, and **no** `reynolds` column is present

#### Scenario: Default harmonics are bitwise identical to the pre-option features

- **Given** the committed fine `dataset.parquet` filtered to the converged beat
- **When** `build_features(df)` and `build_features(df, phase_harmonics=1)` are called
- **Then** both matrices are bitwise equal (`np.array_equal` on the raw bytes) to a frozen copy of the pre-change five-column construction `[stroke, f*, pitch, sin(2.0*np.pi*phase), cos(2.0*np.pi*phase)]`, and the names equal `FEATURE_COLUMNS`

#### Scenario: Extra harmonics are appended in a fixed order and recoverable from names

- **Given** rows with known phases
- **When** `build_features(df, phase_harmonics=3)` is called
- **Then** the matrix has 9 columns, the first five equal the default matrix, columns 6–9 are `phase_sin_h2, phase_cos_h2, phase_sin_h3, phase_cos_h3` with values `sin/cos(2π·h·phase)`, and `phase_harmonics_from_features(names)` returns 3 (and 1 for `FEATURE_COLUMNS`)

#### Scenario: Invalid harmonic counts and malformed names are rejected

- **Given** `phase_harmonics` of 0, −1, 2.5, `True` or `"3"`, or a feature-name list with a gap (`phase_sin_h3` without `h2`), a duplicate, or an unknown phase column
- **When** `build_features` or `phase_harmonics_from_features` is called
- **Then** 0 and −1 raise `ValueError`, 2.5, `True` and `"3"` raise `TypeError`, each malformed name list raises `ValueError` naming the problem, and `np.int64(3)` is accepted as 3

#### Scenario: Cyclic phase encoding is continuous across the wrap

- **Given** two rows with `phase = 0.999` and `phase = 0.001` (adjacent in the cycle)
- **When** their `(phase_sin, phase_cos)` features are computed
- **Then** the two feature pairs are numerically close (Euclidean distance small), whereas their raw `phase` scalars differ by ≈ 0.998 — confirming the encoding removes the 0/1 boundary discontinuity

#### Scenario: Only the converged beat is used

- **Given** the dataset with `wingbeat ∈ {0, 1}`
- **When** `filter_converged_beat` is applied
- **Then** every retained row has `wingbeat ≥ 1`, no `wingbeat == 0` (startup-transient) row remains, and the drop is explicit (the count of retained rows equals the count of `wingbeat == 1` rows) — not a silent mask

#### Scenario: Standardization is fit on training rows only

- **Given** train, validation, and holdout row partitions
- **When** the `Standardizer` is fit
- **Then** the feature/target means and standard deviations are computed from the **training rows only**; recomputing them from the full dataset yields different values (proving no validation/holdout rows entered the fit), and transforming the training features yields per-column mean ≈ 0 and std ≈ 1

#### Scenario: Targets round-trip through standardization

- **Given** the six target columns and a `Standardizer` fit on the training targets
- **When** targets are standardized and then inverse-transformed
- **Then** the inverse-transformed values equal the originals within floating tolerance, so metrics computed after inverse-transform are in physical coefficient units

### Requirement: PhysicsNeMo force-coefficient regressor

The trainer SHALL learn the kinematics(+phase) → six-coefficient map with a **PhysicsNeMo** model
(its fully-connected/MLP architecture) and SHALL NOT ship a second (e.g. plain-PyTorch) model as a
fallback. A **bench-only reference model** (the comparison bench's ridge regression, see the
`surrogate-comparison-bench` capability) is not a shipped model: it is never written as a checkpoint,
never loaded by the trainer, and never presented as the Track B surrogate. Model construction and the
training loop SHALL be seeded. The model and training functions SHALL import `torch`/`physicsnemo`
lazily so the surrounding module imports without the optional `train` dependency-group installed.

The model SHALL be `physicsnemo.models.mlp.FullyConnected`, and `build_model` SHALL pass it every
constructor argument explicitly, so no part of the architecture rests on an upstream default. The
shape arguments are `in_features = n_in`, `out_features = n_out`, `num_layers` and
`layer_size = hidden`. The others are the module constant `MLP_ARCHITECTURE` in
`force_surrogate/train.py`, read-only and importable without `torch`: `activation_fn = "silu"`,
`skip_connections = False`, `adaptive_activations = False`, `weight_norm = False` and
`weight_fact = False`. These equal `FullyConnected`'s defaults in the locked `nvidia-physicsnemo`
2.1.1, so every model built by `build_model` under 2.1.1 before this requirement (every committed
surrogate) has this architecture. A module function
`model_architecture(n_in, n_out, *, hidden, num_layers)` SHALL return a new plain `dict`: the class's
dotted path under `class` together with every keyword argument `build_model` passes for those
values. `build_model` SHALL construct the model from that function's arguments, so the record and
the construction cannot differ. The output layer is linear (`FullyConnected` applies no activation
after it). A cluster-free test SHALL fail when `uv.lock` pins an `nvidia-physicsnemo` version other
than 2.1.1, so a dependency bump forces these defaults to be re-checked on the torch tier before
the version is updated.

The trainer SHALL accept `phase_harmonics` (default `1`), validated before any file is read or
written, and pass it explicitly (also at the default) to every per-seed fit, which passes it to
`build_features` and builds the model with `n_in = 3 + 2H`; the CLI SHALL expose it as
`--phase-harmonics` (default `1`). Two public seams SHALL serve callers that need another split:

- `fit_seed(df, split, *, seed, phase_harmonics, ...)` fits one seed on a caller-supplied
  `SplitAssignment`, used verbatim. The per-seed fit with no split calls
  `make_config_splits(df, seed=seed, n_val_configs=...)` exactly once, as before, so the default
  path's inputs, RNG consumption and outputs are unchanged. With an explicit split it SHALL NOT
  call `make_config_splits`. An invalid split (an empty train, validation or test list, overlapping
  lists, or configurations absent from the frame) SHALL raise `ValueError` before any `torch` import;
  an empty validation list is rejected because it would silently skip the best-validation restore.
- `predict_frame(fit, frame)` builds features for arbitrary rows with the fit's own harmonic count
  (from its `feature_names`) and standardisers and returns predictions in coefficient units.

#### Scenario: Module imports without the training dependency-group

- **Given** an environment where `torch`/`nvidia-physicsnemo` are **not** installed (the CI runner)
- **When** `mosquito_cfd.force_surrogate.train` is imported and its pure helpers (`build_features`, `filter_converged_beat`, `make_config_splits`, `Standardizer`, `compute_metrics`) are called
- **Then** the import succeeds and the helpers run — no `torch`/`physicsnemo` import is triggered until a model/training function is invoked

#### Scenario: Model constructs with the right shape (GPU tier)

- **Given** the optional `train` group installed and a CUDA device available
- **When** `build_model(n_in=5, n_out=6, seed=...)` and `build_model(n_in=9, n_out=6, seed=...)` are called and a batch of matching-width inputs is passed through each
- **Then** a PhysicsNeMo model is constructed each time and the forward pass returns a 6-wide output per input row

#### Scenario: build_model passes every constructor argument (CPU tier, no train group)

- **Given** `set_seeds` replaced by a no-op and a stand-in `physicsnemo.models.mlp` module whose `FullyConnected` records its keyword arguments
- **When** `build_model(n_in, 6, seed=0, hidden=h, num_layers=d)` is called for each `MLP_ENTRIES` row of the comparison bench (`n_in = 3 + 2H`)
- **Then** the recorded keyword arguments equal `model_architecture(n_in, 6, hidden=h, num_layers=d)` without its `class` key, and no positional argument is passed
- **And** `model_architecture(5, 6, hidden=64, num_layers=3)` equals the literal `{"class": "physicsnemo.models.mlp.FullyConnected", "in_features": 5, "out_features": 6, "num_layers": 3, "layer_size": 64, "activation_fn": "silu", "skip_connections": False, "adaptive_activations": False, "weight_norm": False, "weight_fact": False}`, its `json.dumps(..., sort_keys=True)` equals the literal JSON text (so `0`/`1` cannot stand in for `False`/`True`), and each boolean value `is False`
- **And** two calls return distinct objects, `MLP_ARCHITECTURE` raises `TypeError` on item assignment, and in a subprocess with `sys.modules["torch"] = None` the module imports and `model_architecture` runs

#### Scenario: The locked PhysicsNeMo version is the one whose defaults were checked (CPU tier)

- **Given** the committed `uv.lock`
- **When** its `nvidia-physicsnemo` package entry is read
- **Then** its version is `2.1.1`, and the test fails on a copy of the lock text with the version changed

#### Scenario: Pinned arguments equal the installed defaults (torch tier)

- **Given** the `train` group installed (skipped cleanly through `pytest.importorskip("physicsnemo")`, not a `gpu` marker, where `physicsnemo` is not importable)
- **When** the installed version and the signature of `FullyConnected.__init__` are inspected
- **Then** the installed `nvidia-physicsnemo` version equals the version `uv.lock` pins, its parameter names are exactly `self`, the four shape arguments and the five keys of `MLP_ARCHITECTURE`, and each of those five defaults equals the `MLP_ARCHITECTURE` value, so a new constructor argument or a changed default fails the test

#### Scenario: Pinning is bit-identical to the implicit defaults (torch tier, CPU)

- **Given** the `train` group installed (skipped cleanly otherwise) and the CPU torch device
- **When** for each `MLP_ENTRIES` row and each of seeds 1234 and 0, a model is built with `build_model(seed=s)` and another by a frozen copy of the pre-change construction (`set_seeds(s)` then `FullyConnected` with only the four shape arguments as keywords), and a fixed seeded float32 input batch is passed through both
- **Then** the two `state_dict`s have the same keys and every tensor is equal (`torch.equal`), and the two forward outputs are equal (`torch.equal`); the forward comparison is required because a changed activation or skip setting alters no `state_dict` entry
- **And** the model's final layer applies no activation: its `activation_fn` returns a tensor with negative and positive entries unchanged (`torch.equal`)

#### Scenario: Committed checkpoints load into the pinned model (torch tier)

- **Given** the committed `surrogate.pt` in `examples/prelim_sweep/surrogate/`, `examples/prelim_sweep_fine/surrogate/` and `examples/prelim_sweep_fine/surrogate_h3/`
- **When** each `state_dict` is loaded with `strict=True` into `build_model(len(feature_names), 6, seed=0, hidden=64, num_layers=3)`, using the checkpoint's own `feature_names`
- **Then** every load succeeds, which also confirms from the weights that each committed surrogate has 3 hidden layers of 64

#### Scenario: The fine README states the architecture from the code (CPU tier)

- **Given** the committed `examples/prelim_sweep_fine/README.md` and its "Model architecture" subsection
- **When** the README test finds the subsection with the README guards' section helper and parses its two tables by their header rows
- **Then** the argument table maps each `MLP_ARCHITECTURE` key, in backticks, to its value in backticks (`` `"silu"` ``, `` `False` ``), equal to `dict(MLP_ARCHITECTURE)` with no extra rows, and the subsection text contains `FullyConnected` and "linear output"
- **And** the entry table has exactly one row per comparison-bench `MLP_ENTRIES` entry, first cell the entry name, whose inputs equal `3 + 2H`, hidden width and hidden-layer count equal that entry's values, and outputs equal 6
- **And** after collapsing whitespace, the README contains neither "is not set by the trainer" nor "pinning it is #199"

#### Scenario: Seeded training reduces loss (GPU/torch tier)

- **Given** the model and a small standardized training batch
- **When** `train_model` runs for a handful of seeded steps
- **Then** the final training loss is strictly less than the initial loss (the loop learns) — the CPU-device determinism of this loop is asserted separately under the reproducibility requirement, not here

#### Scenario: The harmonic count reaches every seed

- **Given** `run_training` with `_fit_one_seed` replaced by a recorder (torch-free)
- **When** it is called with `phase_harmonics=3`, and again with no `phase_harmonics`
- **Then** every seed's recorded call carries `phase_harmonics=3` in the first case and `phase_harmonics=1` in the second, the second run's other recorded arguments and `metrics.json` keys equal those of the pre-change trainer, and `scripts/train_surrogate.py` parses `--phase-harmonics 3` to 3 and defaults to 1

#### Scenario: Invalid harmonic counts fail before any I/O

- **Given** `phase_harmonics` of 0, `True` or 2.5
- **When** `run_training` is called with an output directory that does not exist
- **Then** it raises before reading the dataset, and the output directory is still absent

#### Scenario: The per-seed seams are torch-free up to the model

- **Given** `build_model`, `train_model` and `predict` replaced by recorders (CPU tier) and the committed fine dataset after `filter_converged_beat`
- **When** the per-seed fit runs with no split; `fit_seed` runs with `make_config_splits(df, seed=s, n_val_configs=3)` and `phase_harmonics=1`; `fit_seed` runs with a face split and `phase_harmonics=3`; and `fit_seed` runs with an invalid split
- **Then** the first calls `make_config_splits` once and passes `build_model` `n_in = 5` and training inputs byte-identical to a frozen copy of the pre-change construction; the second, for each seed 1234–1238, passes `build_model`, `train_model` and `predict` arrays byte-identical to the first's; the third calls `make_config_splits` zero times, uses the given lists verbatim, fits the standardisers on that split's training rows and passes `n_in = 9`; the fourth raises `ValueError` before any recorder is called and without importing `torch`

#### Scenario: predict_frame builds the fit's own features (CPU tier)

- **Given** a fit object with a 9-name `feature_names` list and known standardisers, and `predict` replaced by a recorder
- **When** `predict_frame` is called on a frame, and on a frame missing a kinematics column
- **Then** the recorder receives the standardised 9-column matrix, the output is the inverse-transformed recorder output, and the second call raises `ValueError` naming the missing column

#### Scenario: predict_frame reproduces the fit's own predictions (GPU tier)

- **Given** fitted `phase_harmonics = 1` and `phase_harmonics = 3` seeds
- **When** `predict_frame` is called on each seed's test rows in one batch
- **Then** its output equals the fit's own test predictions bitwise

#### Scenario: The bench path trains like run_training (GPU tier)

- **Given** the committed fine dataset and a short epoch count
- **When** the default per-seed fit runs first in a fresh subprocess, and, in another process, an unrelated fit, a `predict_frame` call on the 256-phase grid and a timing loop run before `fit_seed` on the interpolation split for the same seed
- **Then** the two fits' test predictions are bitwise equal; a difference halts the change, because it would mean fit order changes results

### Requirement: Held-out evaluation metrics

The trainer SHALL evaluate the trained model on the **holdout configurations** (converged beat) and
emit a `metrics.json` reporting, for each of the six coefficients, the RMSE, MAE, and R²; an
aggregate across targets; a **per-configuration** breakdown over the 6 holdout configs; and an
inference latency/throughput measurement (for the downstream >1,000× inference-vs-CFD speedup
annotation). Metric computation SHALL be pure **numpy** (no scipy/sklearn — they are not project
dependencies and would break the CPU CI tier) and SHALL operate on inverse-transformed
(physical-coefficient) predictions. For a target with (near-)zero variance, R² SHALL be a documented
sentinel (NaN, serialized as `null`) rather than an unhandled `0/0`, and the `aggregate` block SHALL
be NaN-aware (it skips a sentinel R² rather than propagating it, so one constant target does not
poison the aggregate).

#### Scenario: Metrics math is correct on known arrays

- **Given** target and prediction arrays with an analytically known RMSE, MAE, and R²
- **When** `compute_metrics` is called
- **Then** the returned RMSE, MAE, and R² equal the known values within floating tolerance, for each target independently

#### Scenario: Constant-target R² is a defined sentinel, not an unhandled divide-by-zero

- **Given** a target column whose true values have (near-)zero variance — as `CF_y` and the off-axis moments may be by symmetry (design D4)
- **When** `compute_metrics` is called
- **Then** that target's R² is the documented sentinel (NaN, serialized as `null` in `metrics.json`) rather than an unhandled `0/0`, while its RMSE and MAE remain finite — so `metrics.json` serializes without a crash, and the `aggregate` R² skips the sentinel (NaN-aware) so it is not silently NaN-poisoned

#### Scenario: metrics.json carries per-target, aggregate, per-config, and inference keys

- **Given** a completed evaluation on the holdout configs
- **When** `metrics.json` is written and re-read
- **Then** it contains a `per_target` block keyed by `CF_x, CF_y, CF_z, CF_mx, CF_my, CF_mz` (each with `rmse`, `mae`, `r2`), an `aggregate` block, a `per_config` block keyed by the 6 holdout configuration names, an `inference` block with a `latency_ms` field (single-row forward-pass latency in milliseconds) and a `throughput_rows_per_s` field (batched rows per second) each carrying the timing basis so the downstream >1,000× speedup annotation is auditable, and a `reproducibility` block recording the seeds, the feature list, and the `bitwise` scope key (`"cpu_only"`) — these are CPU-computable, so the CI tier asserts the block's presence even when the model timing is a placeholder

#### Scenario: Evaluation uses only holdout configurations

- **Given** the split assignment
- **When** the holdout metrics are computed
- **Then** every row scored is from a `split == "holdout"` configuration on the converged beat, and no training or validation row contributes to the reported holdout metrics (CC-4)

### Requirement: Config-resolved (phase-honest) evaluation metrics

The surrogate evaluation SHALL additionally report **config-resolved** metrics in `metrics.json`,
because the pointwise aggregate R² is dominated by the within-beat force **waveform** — a smooth
periodic shape shared across all configurations and therefore largely "free" to learn — and on its
own **overstates** the surrogate's skill at the kinematics→force *map* (the genuinely held-out
config-to-config dependence) (CC-4 scientific honesty). The evaluation SHALL carry, per target, a
`config_resolved` block reporting (a) `config_mean_r2` — the R² computed on the per-configuration
**cycle-mean** coefficient (the phase-removed config-to-config score) — and (b)
`within_config_variance_fraction` — the fraction of total holdout variance that is
within-configuration (the waveform), which exposes how much of the aggregate R² is waveform-driven.
These SHALL be pure-numpy, computed on the inverse-transformed predictions grouped by `config_name`,
and reported **alongside** (never instead of) the aggregate.

`config_mean_r2` is a diagnostic, not the surrogate's headline skill. It divides by the spread of only
a few held-out configurations' cycle means, which is near zero for some targets, so it can swing from
strongly negative to positive between training seeds. Wherever a headline skill number is reported,
it SHALL be the skill over the phase-only baseline ("Phase-only baseline skill in metrics.json"), not
`config_mean_r2`.

#### Scenario: config_resolved block is present per target

- **Given** a completed holdout evaluation
- **When** `metrics.json` is written and re-read
- **Then** it contains a `config_resolved` block keyed by `CF_x, CF_y, CF_z, CF_mx, CF_my, CF_mz`, each carrying a `config_mean_r2` and a `within_config_variance_fraction` — distinct from, and reported in addition to, the pointwise `per_target`/`aggregate` blocks

#### Scenario: config_mean_r2 is reported but never headlined

- **Given** a `metrics.json` carrying both a `config_resolved` block and a `phase_baseline_skill` block
- **When** the evidence figure's caption and sidecar are built from it
- **Then** they report the skill over the phase-only baseline, contain no `config_mean_r2` value, and `config_mean_r2` stays in `metrics.json` and the corpus README

#### Scenario: config-resolved quantities match known-answer arrays

- **Given** two configurations whose true coefficients are `[1, 3]` (mean 2) and `[5, 7]` (mean 6), with predicted per-configuration cycle-means of `2` and `5`
- **When** the config-resolved metrics are computed
- **Then** `within_config_variance_fraction == 0.2` (within-config SS 4 / total SS 20) and `config_mean_r2 == 0.875` (`1 - 1/8`) — exact known answers, confirming the phase/config decomposition is correct and not a re-label of the inflated aggregate

#### Scenario: A constant per-configuration mean yields the R² sentinel, not garbage

- **Given** holdout configurations whose per-configuration cycle-means are (near-)identical (zero between-config variance)
- **When** `config_mean_r2` is computed
- **Then** it is the documented NaN sentinel (serialized as `null`) rather than an unhandled `0/0`, consistent with the pointwise R² sentinel (the **scale-relative** `_VARIANCE_EPS` floor, `SS_tot ≤ _VARIANCE_EPS · Σt²`, which fires on genuine constancy at any magnitude but does **not** null a tiny-but-real between-config spread — e.g. a near-zero-by-symmetry target keeps its honest, possibly negative, R²)

#### Scenario: Degenerate config-resolved inputs are handled

- **Given** either a **single** holdout configuration (no between-config variance) or a **zero-row** input
- **When** `compute_config_resolved` is called
- **Then** the single-configuration case yields the `config_mean_r2` sentinel (`null`) with `within_config_variance_fraction == 1.0` (all variance is within-config by definition), and a zero-row input raises `ValueError` (parity with `compute_metrics`) rather than emitting a NaN-with-`RuntimeWarning`

### Requirement: Training reproducibility and provenance

The training run SHALL be seeded (python/numpy/torch) with `torch.use_deterministic_algorithms`
enabled, and SHALL emit a `run_metadata.json` via `capture_surrogate_run_metadata` requiring a pinned
container **digest** and a **caller-supplied** timestamp (CC-1). The metadata SHALL record the seeds
(at top level) and, under `library_versions`, the resolved `python`, `numpy`, `pandas` and `pyarrow`
versions on every host and — on the training host where the `train` group is installed — the
resolved `torch`/`physicsnemo` versions. The `python` version SHALL be `platform.python_version()`;
each package version SHALL be read from installed-package metadata without importing the package,
and SHALL be `null` when the package is not installed. The metadata SHALL also record, at top
level, `model_architecture`: the value of `model_architecture(n_in, 6, hidden=..., num_layers=...)`
for the input width, hidden width and depth the run's seeds were built with. Surrogate records
committed before these fields existed SHALL NOT be rewritten. A committed `run_metadata.json`
without `model_architecture` SHALL be read as the `nvidia-physicsnemo` 2.1.1 defaults, and only when
its `library_versions.physicsnemo` is `"2.1.1"` and its `git` block names a clean (`dirty: false`)
commit among those that trained the committed records lacking the field. The committed-artifact
tests SHALL fail, with an `AssertionError` naming the key, a record that has no `model_architecture`
and fails either condition (including a record whose `library_versions` or `git` block is missing or
is not a mapping), and a record whose `model_architecture` is not
exactly equal to `model_architecture(len(features), 6, hidden=64, num_layers=3)` (literal width and
depth, the values every committed surrogate was trained with, so a later change of the defaults
cannot change what the committed records are checked against). Bitwise reproducibility SHALL be
claimed only for the CPU path; the GPU run SHALL be documented as seeded-but-not-bitwise. `wandb` logging SHALL default to
**disabled** (a no-op, without importing `wandb`) and SHALL be opt-in to online; an online wandb
failure SHALL NOT block or truncate the committed `metrics.json`.

#### Scenario: Provenance records digest, timestamp, and seeds (CI tier, no train group)

- **Given** a container image digest containing `sha256:`, a caller-supplied ISO-8601 timestamp, and the run seeds
- **When** the training provenance is captured **without** the `train` group installed
- **Then** the metadata records the git commit, the supplied digest under `docker_image`, the `timestamp` equal to the supplied value verbatim, and the seeds (the `torch`/`physicsnemo` version fields are absent/`null`, not asserted on this tier)

#### Scenario: The Python data stack is recorded on every host (CI tier)

- **Given** the CI environment, without the `train` group
- **When** the training provenance is captured
- **Then** `library_versions` records `python` equal to `platform.python_version()` and `numpy`, `pandas` and `pyarrow` equal to `importlib.metadata.version` of each, all non-null strings, and `seeds` remains a top-level key

#### Scenario: Resolved library versions recorded on the training host (torch tier)

- **Given** the `train` group installed (the A5000/WSL2 training host)
- **When** the training provenance is captured
- **Then** it additionally records the resolved `torch` and `physicsnemo` version strings, so the GPU run's environment is auditable from metadata even though it is not bitwise-reproducible

#### Scenario: The model architecture is recorded (CPU tier, no train group)

- **Given** `run_training` on the committed fine dataset with the real per-seed fit, `build_model`, `train_model` and `predict` replaced by shape-correct recorders, `_measure_inference` replaced by a stub, `build_training_metadata` replaced by a recorder that captures its arguments and then raises, `torch` removed from `sys.modules`, and sweep seeds 1235 and 1236 (three fits per run); once with `phase_harmonics=1` and once with `phase_harmonics=3`, `hidden=32` and `num_layers=2`
- **When** the captured `model_architecture` argument is read
- **Then** all three recorded `build_model` calls received the same `n_in`, `hidden` and `num_layers` (`n_in` 5 and 9 respectively), and the captured value equals `model_architecture(n_in, 6, hidden=..., num_layers=...)` for them
- **And** `torch` was not imported

#### Scenario: build_training_metadata records the architecture it is given (CPU tier)

- **Given** `m = model_architecture(5, 6, hidden=64, num_layers=3)`
- **When** `build_training_metadata(..., model_architecture=m)` is called and the result is written with the trainer's `write_json` and read back
- **Then** the top-level `model_architecture` equals `m`, and mutating `m` afterwards does not change the returned metadata
- **And** `model_architecture` is a required keyword-only argument: a call without it raises `TypeError`

#### Scenario: Committed surrogate records without the field are read as the 2.1.1 defaults (CPU tier)

- **Given** the committed `examples/prelim_sweep/surrogate/`, `examples/prelim_sweep_fine/surrogate/` and `examples/prelim_sweep_fine/surrogate_h3/` `run_metadata.json` files, none of which has `model_architecture`
- **When** the committed-artifact provenance tests run
- **Then** each passes because its `library_versions.physicsnemo` is `"2.1.1"` and it was trained at a known clean pre-pin commit
- **And** a parametrized test over in-memory copies of each record, after first checking the undoctored copy passes, fails with `AssertionError` on each of: `physicsnemo` set to `"2.2.0"`; `physicsnemo` removed; `library_versions` removed; `library_versions` a list; `git.commit` set to a commit after the pin; `git.dirty` true; `git.dirty` removed; a `model_architecture` with `activation_fn` changed; a `model_architecture` missing `weight_fact`; `model_architecture: null`

#### Scenario: Mutable image tag rejected

- **Given** a mutable image tag (e.g. `ghcr.io/talmolab/mosquito-cfd:latest`) with no `sha256:` digest
- **When** the training provenance is captured
- **Then** it raises `ValueError` (inherited from `capture_surrogate_run_metadata`) rather than recording provenance without a pinned image

#### Scenario: Torch-free CPU helpers are bitwise-reproducible (CI tier)

- **Given** the torch-free CPU code paths only (feature build, standardization, config split, metrics) — no `torch` import
- **When** they are run twice with the same seed
- **Then** their outputs are bitwise-identical — this is the CI-gating determinism check, runnable without the `train` group

#### Scenario: Seeded training step is deterministic on the CPU torch device (torch tier)

- **Given** the `train` group installed and the model placed on the CPU torch device
- **When** a seeded `train_model` step is run twice with the same seed
- **Then** the two loss trajectories are identical, and `metrics.json` records `reproducibility.bitwise == "cpu_only"` to scope the claim honestly (the CUDA/GPU run is seeded but not asserted bitwise — cuDNN/TF32 nondeterminism)

#### Scenario: wandb is disabled by default without importing wandb

- **Given** the trainer invoked in the default `disabled` mode (the CI/rerun default) with the `wandb` import barred
- **When** training runs
- **Then** the wandb-gating path is a no-op that does **not** import `wandb` (no `ImportError` on a host without it), and the run completes and writes `metrics.json` with no wandb network call

#### Scenario: wandb online failure does not block metrics.json

- **Given** `--wandb online` selected but no reachable/authenticated wandb backend
- **When** training runs
- **Then** `metrics.json` is still written in full from local state (no missing or partial fields) — the committed artifact never depends on the wandb call succeeding

#### Scenario: An uninstalled package is recorded as null

- **Given** `importlib.metadata.version` raising `PackageNotFoundError` for `pyarrow`
- **When** the training provenance is captured
- **Then** `library_versions.pyarrow` is `null` and the other keys are unaffected

### Requirement: Committed training artifacts

The training run SHALL produce four artifacts under the corpus's surrogate directory (`examples/prelim_sweep/surrogate/`,
`examples/prelim_sweep_fine/surrogate/`, or the fine corpus's alternative `examples/prelim_sweep_fine/surrogate_h3/`): a `metrics.json`, a
holdout-**predictions** parquet, a trained **model checkpoint**, and a `run_metadata.json`. The
predictions parquet SHALL carry the holdout identifiers and both true and predicted coefficients so
the downstream figure consumes a versioned prediction file rather than re-running inference.

#### Scenario: Predictions parquet schema

- **Given** a completed holdout evaluation
- **When** the predictions parquet is written and re-read
- **Then** it has columns `config_name, time, phase, wingbeat` plus, for each of the six coefficients, a `CF_*_true` and a `CF_*_pred` column, with one row per scored holdout (config × timestep) on the converged beat
- **And** every `config_name` in the predictions parquet is one of the 6 holdout configuration names (no train/validation row leaks into the predictions file)

#### Scenario: All four artifacts are written

- **Given** a full training driver run into a temporary output directory
- **When** the run completes
- **Then** `metrics.json`, the holdout-predictions parquet, the model checkpoint, and `run_metadata.json` all exist and re-load, and the parquet's true coefficients match the dataset's holdout `CF_*` values for the same (config, timestep) rows

### Requirement: Two-tier cluster-free and GPU-gated tests

The trainer SHALL be tested in two tiers. The **CPU tier** SHALL be cluster-free (CC-2) — no RunAI,
no GPU, no plotfiles, no `train` dependency-group — and SHALL gate CI, covering feature/target
construction, the converged-beat filter, the configuration split, standardization-leakage,
metric math, the artifact schemas, and the provenance digest guard. The **GPU tier** SHALL be marked
with a registered `gpu` pytest marker that **auto-skips** when CUDA is unavailable or `physicsnemo`
is not importable, and CI SHALL additionally deselect it (`-m "not gpu"`), so no GPU-bound test can
block CI.

#### Scenario: GPU tests skip on a CPU-only host

- **Given** a host with no CUDA device or without `physicsnemo` installed (the CI runner)
- **When** the test suite runs
- **Then** every `@pytest.mark.gpu` test is skipped (not failed, not errored), and the CPU-tier tests run and pass

#### Scenario: CI deselects the GPU marker explicitly

- **Given** the CI pytest invocation
- **When** it is configured
- **Then** it passes `-m "not gpu"` so GPU tests are deselected regardless of the runner's hardware, and the `gpu` marker is registered in `[tool.pytest.ini_options]` (no unknown-marker warning)

### Requirement: Force-only training scope guard

The trainer SHALL consume **only** the tidy `dataset.parquet` (kinematics + phase + coefficients) and
SHALL NOT read AMReX plotfiles or velocity/pressure fields, build a DoMINO/latent-dynamics encoder,
or integrate any RL loop (CC-6). It is the instantaneous kinematics(+phase) → force-coefficient
regressor only.

#### Scenario: Training consumes only the dataset parquet

- **Given** the training inputs
- **When** the trainer runs
- **Then** it requires only the corpus's `dataset.parquet` (`examples/prelim_sweep/` or `examples/prelim_sweep_fine/`, and its units sidecar) — it neither accepts nor requires a plotfile/field path — and it produces force-coefficient predictions only, with no field reconstruction, no latent-dynamics state, and no RL interaction

### Requirement: Predicted-vs-CFD evidence figure on held-out configurations

The force surrogate SHALL provide a local, force-only figure generator that reads a corpus's committed
`<corpus>/surrogate/holdout_predictions.parquet` and `metrics.json` (`<corpus>` is
`examples/prelim_sweep` for the coarse corpus or `examples/prelim_sweep_fine` for the fine corpus) and emits a
predicted-vs-CFD scatter figure with three panels — **CF_x**, **CF_z**, and **CF_my** — each plotting
CFD-true (x-axis) against surrogate-predicted (y-axis) coefficients over the 6 held-out
configurations (CC-4), with a 1:1 reference line, points distinguished by configuration, and a
per-panel annotation of the **skill over the phase-only baseline** (the plotted seed's value and its
range over the seed sweep), the pointwise R², and the RMSE. The figure SHALL be written to
`<corpus>/figures/evidence_figure.png` at **≥200 dpi**. The generator SHALL **read**
the metrics the trainer already computed (phase-only baseline skill, seed-sweep ranges, pointwise R²,
per-target RMSE, inference timing) rather than re-deriving them. Skill and R² SHALL be displayed to
3 decimal places; either value that would display as `1.000` SHALL display as `>0.999`, a nonzero
value that would display as `±0.000` SHALL be displayed in scientific notation, and a range SHALL be
written "lo to hi".

#### Scenario: Figure has three predicted-vs-CFD panels for CF_x, CF_z, CF_my

- **Given** the committed holdout predictions parquet and metrics.json
- **When** the evidence figure is generated
- **Then** the figure contains exactly three scatter panels titled for `CF_x`, `CF_z`, and `CF_my`, each plotting `CF_*_true` on the x-axis against `CF_*_pred` on the y-axis with a 1:1 reference line, and the saved PNG exists at `<corpus>/figures/evidence_figure.png` (for the corpus whose predictions were read) with a resolution of at least 200 dpi

#### Scenario: Only held-out configurations are plotted

- **Given** the predictions parquet (which by construction contains only the held-out configurations — it has **no** `split` column; holdout-ness is the parquet's identity, not a column)
- **When** the scatter points are built
- **Then** every plotted point's `config_name` is one of the held-out configuration names, and the per-panel point count equals the parquet row count for that coefficient (no train/validation rows are introduced)

#### Scenario: Per-panel annotation reports skill, seed range, pointwise R² and RMSE read from metrics.json

- **Given** a metrics.json carrying, for each panel coefficient `<c>`, `phase_baseline_skill.per_target.<c>.skill`, `seed_sweep.range.<c>.skill.{min,max}`, `per_target.<c>.r2` and `per_target.<c>.rmse`
- **When** the panels are annotated
- **Then** each panel's annotation text contains that skill, its seed range with the number of seeds, the pointwise R² and the RMSE, each equal (within display rounding) to the value read from metrics.json — not hard-coded literals — and changing any one of them in metrics.json changes the annotation

#### Scenario: Null, near-perfect, near-zero and negative values render honestly

- **Given** a metrics.json in which a panel coefficient's skill is `null`, another's pointwise R² is 0.9996 and skill 0.9997, and a range runs from −0.150 to 0.992, and a skill is −0.0004
- **When** the annotations are built
- **Then** the `null` skill renders as `n/a` without raising, the R² and skill render as `>0.999` (never `1.000`), the range renders "−0.150 to 0.992", and −0.0004 renders in scientific notation rather than `−0.000`

#### Scenario: A required metrics key or panel coefficient is missing

- **Given** a metrics.json missing a key the figure reads (`phase_baseline_skill`, `seed_sweep`, `per_target`, `inference`, or a panel coefficient's entry in any of them), or a predictions parquet missing a panel `CF_*` column
- **When** the figure generation is invoked
- **Then** it raises a clear `KeyError`/`ValueError` naming the missing key or column **before** any artifact is written, rather than emitting a partial or mislabeled figure

#### Scenario: Degenerate prediction sets are rejected, not silently mis-plotted

- **Given** a predictions parquet with **fewer than two** configurations or **zero** rows
- **When** the figure generation is invoked
- **Then** it raises a clear error (a held-out comparison across configurations is undefined with <2 configs) rather than writing a misleading single-point or empty figure

### Requirement: Headline moment axis is CF_my, named as a component

The evidence figure SHALL designate **CF_my** as the single headline moment coefficient and SHALL
label its panel as an **"aerodynamic moment (M_y component)"** — it SHALL NOT label the panel
"pitch moment". The figure caption SHALL note that the moments are **lab-frame** components about the
hinge, not wing-frame (biomechanical) moments — that conversion is deferred and not currently
tracked — and therefore the panel reports the moment *component* rather than a biomechanical pitch
interpretation; the figure SHALL NOT apply an unverified sim→biomechanics axis relabeling.

The panel set SHALL be **fixed a priori** rather than re-derived per corpus, so the figure cannot
cherry-pick whichever moment axis scores best. The requirement SHALL NOT assert which moment
scores best: that ranking is corpus-dependent and has already inverted more than once. Instead the
caption SHALL disclose the actual off-panel `CF_mx`/`CF_mz` skill over the phase-only baseline at
call time, read from `metrics.json` and recorded in `evidence_figure_metrics.json`, so a reader can
see the ranking rather than be told it.

#### Scenario: Moment panel is CF_my labeled as a component, not "pitch moment"

- **Given** the evidence figure
- **When** the moment panel is rendered
- **Then** the panel uses the `CF_my` coefficient, its title/label contains "M_y" and the word "moment" but NOT the string "pitch moment", and the figure caption text states that the moment is a lab-frame component and that the wing-frame conversion is not currently tracked

#### Scenario: The off-panel moments are disclosed, not ranked in the spec

- **Given** the metrics.json `phase_baseline_skill` and `seed_sweep` blocks, whatever this corpus's moment ranking happens to be
- **When** the figure is built
- **Then** the headline moment coefficient is `CF_my`, and **no** axis plots a `CF_mx_*` or `CF_mz_*` column at all
- **And** the caption states the off-panel `CF_mx` and `CF_mz` skill values read from `metrics.json`, and `evidence_figure_metrics.json` records the same values, so a corpus in which an off-panel moment outscores the headline is visible to the reader rather than hidden by the frozen panel set

### Requirement: Sane–Dickinson quasi-steady reference (computed, not overlaid)

The evidence figure SHALL **compute** a **translational-only** Sane–Dickinson quasi-steady CF_z
reference through the **single-source** `compute_force_reference` helper (CC-3) — the reference
force/reference speed SHALL NOT be re-derived inline — as
`CF_trans(t) = F_trans(t)/F_ref = (U(t)/u_ref)²·C_L(α_eff(t))`, with `U(t)/u_ref = cos(2π·phase)` from
the parquet `phase` column, `C_L(α)` the Dickinson–Lehmann–Sane (1999) empirical fit, and the
per-configuration `(φ, f*, α)` parsed from `config_name`.

It SHALL **NOT** overlay this reference on the scatter panels. **Why reference-only instead of an
overlay (CC-4 deviation; reference-only decision recorded in the proposal):** the uncalibrated
**translational-only** quasi-steady model is a poor fit to the CFD lift (first established on the coarse 64×32×64 grid) — it omits
rotational, added-mass, and LEV lift — so a scatter overlay would mostly re-display the model's
analytic loops rather than demonstrate surrogate skill. The earlier "~2.4× diffused-IB underestimate"
framing was a normalization-convention artifact and is removed (the CFD `ib_force` is correct). Under
the corrected van Veen normalization the model's RMS ratio `rms(CF_trans)/rms(CFD-true CF_z)` is reported
as measured, with no bound and no direction asserted: whether the model's RMS is above or below the
CFD lift's is a property of the corpus, read from `evidence_figure_metrics.json`, and this
requirement states neither. The figure SHALL record
this RMS ratio (key `overshoot_factor`; the name is historical and asserts no direction) and the baseline RMSE in `evidence_figure_metrics.json`, and
the caption SHALL disclose the ratio neutrally (the model is ~X× the CFD lift in RMS, the lift
named for the figure's grid profile: "coarse-grid CFD lift" or "fine-grid CFD lift", in both
the caption and the sidecar `note`) and that the
uncalibrated translational model is therefore **not used as a quantitative baseline** — "at this resolution" on the coarse profile; the fine
profile omits that phrase and does not give the grid as the reason.

#### Scenario: Baseline coefficient matches the documented formula on known inputs

- **Given** a configuration with known `(φ, f*, α)` and a `phase` array, with `C_L(α)` the Dickinson-1999 fit
- **When** the Sane–Dickinson baseline coefficient is computed
- **Then** it equals `(cos(2π·phase))² · C_L(α_amp·|cos(2π·phase)|)` within floating tolerance, evaluated at the documented angle-of-attack mapping

#### Scenario: Baseline normalizes through the CC-3 single-source helper

- **Given** the baseline computation for a configuration
- **When** the reference force `F_ref` and reference speed `u_ref` are obtained
- **Then** they come from `compute_force_reference(f_star, phi_amp_deg, r_gyr, span, chord)` (the single source — CC-3), and the baseline force is divided by that `F_ref` explicitly rather than using an inline-re-derived reference

#### Scenario: config_name parses to kinematic parameters

- **Given** a configuration name such as `s45_f115_p60`
- **When** it is parsed
- **Then** it yields `phi_amp_deg == 45`, `f_star == 1.15`, and `pitch_amp_deg == 60`

#### Scenario: The quasi-steady reference is not drawn on any panel

- **Given** the generated figure
- **When** every panel's series are inspected
- **Then** **no** axis carries a Sane–Dickinson / baseline point series (the reference is computed, not plotted), and the panels show only the surrogate predictions colored by held-out configuration

#### Scenario: The quasi-steady RMS ratio is recorded and disclosed, not presented as a baseline

- **Given** the computed Sane–Dickinson reference and the CFD-true CF_z
- **When** the sidecar and caption are built
- **Then** `evidence_figure_metrics.json` records the reference's `overshoot_factor` (the RMS ratio `rms(CF_trans)/rms(CFD-true CF_z)`, a positive finite number, reported as measured with no bound asserted for either profile) and `baseline_rmse_cf_z`, and the caption states neutrally that the uncalibrated translational quasi-steady model is ~X× the coarse-grid (or, for the fine profile, fine-grid) CFD lift in RMS and is **not used as a quantitative baseline** — "at this resolution" on the coarse profile; the fine profile omits that phrase (it is not framed as a comparison the surrogate "beats")

#### Scenario: No diffused-IB underestimate claim remains

- **Given** the evidence-figure module docstring, caption strings, `_baseline_reference` docstring, the `evidence_figure_metrics.json` `note`, and the `Sane–Dickinson` rationale text
- **When** they are inspected
- **Then** none contains a "~2.4× diffused-IB underestimate" (or equivalent CFD-is-biased-low) claim and no post-hoc correction factor — the quasi-steady reference's RMS ratio is described neutrally (translational-only model, a poor fit; the ratio is stated as measured, with no claim that the model over- or under-predicts the CFD lift)

### Requirement: Honest evidence-figure caption and speedup annotation

The evidence figure's disclosures SHALL be **split** to stay both honest **and** legible (a caption
carrying a dozen disclosures fails an evidence figure as surely as a dishonest one): the on-figure
caption SHALL be **compact** — a positive headline (the plotted seed, the definition of skill over
the phase-only baseline and the number of seeds its ranges span, + the >1,000× batched speedup;
the per-axis numbers live on the panels and are not repeated), a single terse "Caveats:" line, a
single terse "Quasi-steady reference (not plotted):" line, and a pointer to the
corpus's README (`examples/prelim_sweep/README.md` or
`examples/prelim_sweep_fine/README.md`) — and the **full** disclosure set SHALL ALSO live in that README
and in `evidence_figure_metrics.json`, so honesty is preserved and test-enforced without
overloading the PNG. Skill SHALL read as dominant; a skill below the phase-only baseline (negative),
on or off the panels, SHALL be subordinate (an honesty flag, not a co-headline). The figure SHALL
report the **skill over the phase-only baseline** (read from `metrics.json
phase_baseline_skill.per_target.<coefficient>.skill`, with its range over the seed sweep from
`seed_sweep.range`), always naming the reference "phase-only baseline", and SHALL NOT report
configuration-resolved R² (which divides by the near-zero spread of the held-out configurations' cycle means for some targets
and is strongly seed-dependent; it remains in `metrics.json` and the README). The caveats SHALL state
that pointwise R² mostly reflects the shared within-beat waveform, giving the phase-only baseline's
own pointwise R² (`phase_baseline_skill.per_target.<c>.phase_baseline_r2`) for the three axes as the
concrete evidence; that skill also rewards predicting how the waveform's amplitude and shape change
with the kinematics, not only the cycle-mean force, with configuration-resolved (cycle-mean) R²
pointed to in the README; the **skill floor** — the minimum over the six targets of each target's
seed-sweep minimum skill — or, if that floor is negative, each target whose minimum is below zero,
named as below the phase-only baseline (a single "weakest" target SHALL NOT be named, because
overlapping seed ranges do not support a ranking); the caveat of the figure's grid profile — for the coarse grid, that the result is **pipeline
readiness on coarse-grid forces** (64×32×64), **not** validated aerodynamics; for the fine grid
(256×128×256), that it shows agreement with CFD, **not** with experiment, grid convergence having
been checked only at one wing motion outside the sweep; and that the two off-axis moments
**CF_mx/CF_mz are excluded from the panels, with their actual skill (the plotted seed's value and
its seed range) read from `metrics.json` and stated** — the exclusion is stated with its numbers, not silent, and SHALL NOT assert a fixed reason
such as a particular within-beat waveform fraction,
because that ranking is corpus-dependent and has already inverted more than once. The figure SHALL
annotate the inference-vs-CFD speedup as a **batched GPU-throughput** speedup —
`inference.throughput_rows_per_s` ÷ the A40 CFD throughput on the figure's grid (per-config
converged-beat rows ÷ that grid's per-wingbeat wall-clock: 144 s on the coarse grid; on the fine grid
the median per-step wall time over the committed per-configuration run metadata times the representative
configuration's rows per wingbeat, labelled as a median per-step time) — which is the >1,000× claim. The surrogate
is a pointwise map that batches; the CFD is an **inherently sequential** time integration that
cannot. The parallelism factor is `throughput_speedup ÷ latency_speedup` by definition, and equals
`N · t_single / t_batch` for a batch of `N` rows: a ratio of two separately measured timings, which
can be larger or smaller than `N`. It SHALL NOT be stated or computed as the batch size. The
annotation SHALL disclose,
in the caption's words "N=<batch> parallel evals vs sequential <the profile's CFD label>", that
it is **batched GPU throughput at the stated batch size (`N` = the sidecar's `speedup.batch_size`)
versus a sequential A40 CFD timestep rate on the figure's grid** — not a per-evaluation speedup. The
conservative per-evaluation **latency** speedup SHALL be reported alongside as the like-for-like
floor, on both profiles, whether or not it exceeds 1,000× (it is not asserted to); it SHALL NOT be
conflated with the throughput claim or computed by dividing a per-wingbeat cost by a per-row
latency. All caption/annotation numbers SHALL be read from the committed artifacts, never
hard-coded. The caption SHALL name the seed of the plotted model (`metrics.json`
`seed_sweep.primary_seed`) and the number of seeds its skill ranges span; it SHALL NOT present one
draw as the corpus's skill, it SHALL state "single seed, no range" when the sweep has one seed, and a
`metrics.json` without `seed_sweep` SHALL be rejected rather than captioned with a default seed.

> Note: this requirement states no corpus result. The example numbers in its scenarios are the
> synthetic test fixture's known answers, labelled as such; the corpus's own speedups and batch size
> are read from `evidence_figure_metrics.json`.

#### Scenario: Caption defines skill and shows why pointwise R² overstates it

- **Given** a metrics.json with `phase_baseline_skill.per_target.<c>.skill` and `phase_baseline_r2` for all six targets, `per_target.<c>.r2`, and a `seed_sweep` block over five seeds whose ranges are all positive
- **When** the caption is built
- **Then** it names the plotted seed and the five-seed range, defines skill against the phase-only baseline, gives the phase-only baseline's pointwise R² for CF_x/CF_z/CF_my, states that skill also rewards amplitude and shape changes and points to the README for cycle-mean R², states the skill floor over all six targets, states that CF_mx/CF_mz are excluded from the panels **and gives their skill as read from metrics.json**, and states its grid profile's caveat (coarse: pipeline readiness rather than validated aerodynamics; fine: agreement with CFD, not with experiment, grid convergence checked only at one wing motion outside this sweep) — with every number read from metrics.json and no configuration-resolved R² value present

#### Scenario: A target below the phase-only baseline is flagged, subordinate

- **Given** a metrics.json in which one or more targets' seed-sweep minimum skill is negative (and another's is exactly 0)
- **When** the caption is built
- **Then** the caveats name each negative target and its minimum as below the phase-only baseline, do not call the zero-minimum target below it, and do not move that flag into the headline

#### Scenario: Null skills in the caption render without crashing

- **Given** a metrics.json in which an off-panel skill, a phase-only baseline R² and one target's seed-sweep skill range are `null`
- **When** the caption is built
- **Then** each `null` renders as `n/a`, a negative value renders verbatim, neither raising nor being silently dropped, the skill floor is computed over the non-null minima, and if every minimum is `null` the caption says skill is undefined for every target rather than raising

#### Scenario: The >1,000× headline is the batched-throughput speedup, computed not hard-coded

- **Given** `metrics.json inference.throughput_rows_per_s` (batched GPU throughput) and the coarse-grid A40 CFD throughput (a config's converged-beat row count ÷ the coarse per-wingbeat wall-clock `CFD_SECONDS_PER_WINGBEAT`)
- **When** the headline speedup annotation is built
- **Then** the annotated factor equals `throughput_rows_per_s / cfd_rows_per_s` (the synthetic test fixture — `throughput_rows_per_s = 5.17e7`, 2000 rows per wingbeat, a 12,535-row batch — pins the exact factor 5.17e7 ÷ (2000/144) ≈ 3.72e6; these are fixture values, not corpus results), the realized factor exceeds 1,000×, the annotation labels the denominator "coarse-grid A40 CFD" **and discloses the batch size and that the CFD rate is sequential**, and `evidence_figure_metrics.json` records both throughputs, the per-config rows-per-wingbeat, the batch size, and the parallelism factor (`throughput_speedup ÷ latency_speedup`, measured, not the batch size) so the headline is fully decomposable

#### Scenario: The single-row latency speedup is reported honestly and not conflated with the headline

- **Given** `metrics.json inference.latency_ms` (single-row latency, ms) and a config's per-row CFD cost `CFD_SECONDS_PER_WINGBEAT ÷ rows_per_wingbeat` (where `rows_per_wingbeat = 1/(f*·dt)` is **per-config**, not a constant)
- **When** the latency speedup is computed
- **Then** it equals `t_cfd_per_row / (latency_ms/1000)` with ms→s reconciled (the synthetic test fixture's `latency_ms = 0.232` at 2000 rows per wingbeat pins the known answer ≈310×; a fixture value, not a corpus result), it is **not** asserted to exceed 1,000×, and it is **never** computed by dividing a per-wingbeat cost by a per-row latency (the units-mismatch that would multiply the latency speedup by the rows per wingbeat)

#### Scenario: On-figure caption is compact; full disclosures live in the README

- **Given** the generated figure and its corpus's README
- **When** both are inspected
- **Then** the on-figure caption leads with the positive headline (plotted seed, skill definition and seed count + the >1,000× batched speedup), carries a single terse "Caveats:" line and a single terse quasi-steady-reference line, and points to the README; **and** the README contains the full disclosure set (a skill table for all six targets — plotted seed, seed range, phase-only baseline pointwise R² — equal to `metrics.json`; the configuration-resolved (cycle-mean) R² discussion with its seed record; the statement that skill also rewards amplitude and shape changes; the lab-frame axis caveat, with the wing-frame conversion stated as not currently tracked; the CF_mx/CF_mz exclusion **with their skill**; the quasi-steady reference's omitted-terms / symmetric-rotation / stroke-plane-normal-vs-lab-z / uncalibrated nature and why it is not overlaid; the grid's validation framing; and the speedup batch-size + sequential-CFD decomposition) — so the full honesty content is present and test-enforced off the PNG

#### Scenario: The caption names the plotted seed and the seed count

- **Given** a `metrics.json` whose `seed_sweep.primary_seed` is `n` and whose `seed_sweep.seeds` has `k` entries
- **When** the caption is built
- **Then** it names seed `n` and a range over `k` seeds
- **And** with `k == 1` it states "single seed, no range", never an implied spread
- **And** a `metrics.json` with no `seed_sweep` block raises before any artifact is written

#### Scenario: The fine profile labels the fine grid and its median CFD cost

- **Given** a metrics.json and predictions, the `fine` grid profile and a CFD cost per step `s`
- **When** the caption and speedup are built
- **Then** the throughput factor equals `throughput_rows_per_s × s`, the sidecar's `cfd_seconds_per_wingbeat` equals `s × rows_per_wingbeat`, the caption labels the denominator "fine-grid A40 CFD at its median per-step wall time", states "Fine 256x128x256 grid: agreement with CFD, not with experiment; grid convergence checked only at one wing motion outside this sweep (README).", omits "at this resolution" from the quasi-steady line, points to `examples/prelim_sweep_fine/README.md`, and contains no "coarse", "64x32x64" or "pipeline readiness"

#### Scenario: The default profile reproduces the coarse figure byte for byte

- **Given** the committed coarse predictions and metrics.json, the same digest and timestamp
- **When** the figure is generated with no grid argument by this change's code and by the code before it, in one environment
- **Then** the two `evidence_figure.png` files and the two `evidence_figure_metrics.json` files are byte-identical

### Requirement: Committed evidence-figure artifacts with provenance

The figure generator SHALL produce three artifacts under the corpus's figures directory (`examples/prelim_sweep/figures/`,
`examples/prelim_sweep_fine/figures/`, or `examples/prelim_sweep_fine/figures_h3/` for the `surrogate_h3/` model): the
`evidence_figure.png`, an `evidence_figure_metrics.json` carrying the per-axis surrogate RMSE, the
quasi-steady reference block (`overshoot_factor` + `baseline_rmse_cf_z`), the plotted seed
(`primary_seed`) and seed count (`n_seeds`), for **all six** targets the skill over the phase-only
baseline (`skill.<c>` with `committed`, `min`, `max`), the surrogate's pointwise R²
(`pointwise_r2.<c>`) and the phase-only baseline's pointwise R² (`phase_baseline_pointwise_r2.<c>`),
the skill floor (`skill_floor` with its `value` and `targets_below_phase_baseline`), so that every
number the caption prints is recorded, and the speedup-derivation inputs (the batched throughput,
the per-config rows-per-wingbeat, the CFD per-wingbeat cost used (`cfd_seconds_per_wingbeat`), the single-row latency, and both
realized factors with their units); and a `run_metadata.json` emitted via
`capture_surrogate_run_metadata` requiring a pinned container **digest** and a **caller-supplied**
timestamp (CC-1), recording the hash of the consumed inputs (the predictions parquet and
metrics.json) and the seeds read from `metrics.json` `seed_sweep`, plus the grid profile name (`grid`), the CFD
cost per step supplied (`cfd_seconds_per_step`, `null` for a fixed-cost profile) and the CFD
per-wingbeat cost used (`cfd_seconds_per_wingbeat`); a record without those keys (the committed
coarse figure's, which predates them) SHALL be read as `coarse` / 144 s. The `fine` profile requires
a CFD cost per step and has no default; the `coarse` profile's cost is fixed at 144 s per wingbeat
and it takes no per-step cost. Generation with a missing fine per-step cost, a non-finite or
non-positive one, a per-step cost for the coarse profile, or an unknown profile name SHALL raise
`ValueError` before any artifact is written. The caption builder SHALL likewise reject a speedup
whose per-wingbeat cost does not fit its profile (the coarse label over a cost other than 144 s,
or the fine label over 144 s). The sidecar key set SHALL be the same for both profiles. The sidecar SHALL NOT carry
configuration-resolved R², which the figure no longer displays. The JSON sidecars SHALL be written
**LF-newline UTF-8** (as `write_units_sidecar` does) so the committed artifacts do not churn between
Windows authoring and Linux CI.

#### Scenario: All three artifacts write and re-load with the documented content

- **Given** a figure-generation run into a temporary output directory
- **When** the run completes
- **Then** `evidence_figure.png`, `evidence_figure_metrics.json`, and `run_metadata.json` all exist and re-load, and `evidence_figure_metrics.json` carries the per-axis surrogate RMSE, the quasi-steady reference block (`overshoot_factor` + `baseline_rmse_cf_z`), `primary_seed`, `n_seeds`, the six targets' `skill`, `pointwise_r2` and `phase_baseline_pointwise_r2`, the `skill_floor`, and the speedup inputs — equal to what the figure displays and to `metrics.json` — and carries no `config_mean_r2` key

#### Scenario: Every number in the caption is in the sidecar

- **Given** a generated figure
- **When** the caption's plotted seed, seed count, phase-only baseline R² values, skill floor and off-panel `CF_mx`/`CF_mz` skill are compared with `evidence_figure_metrics.json`
- **Then** each equals (within display rounding) the sidecar's recorded value

#### Scenario: Provenance records a pinned digest, caller timestamp and the metrics' seeds

- **Given** a container image digest containing `sha256:`, a caller-supplied ISO-8601 timestamp, and a metrics.json with a `seed_sweep` block
- **When** the figure provenance is captured
- **Then** `run_metadata.json` records the git commit, the supplied digest under `docker_image`, the `timestamp` equal to the supplied value verbatim, a hash of the consumed predictions parquet + metrics.json, and seeds equal to `{"global": seed_sweep.primary_seed, "sweep": seed_sweep.seeds[1:]}`

#### Scenario: JSON sidecars are written LF-newline UTF-8

- **Given** the figure-generation run on any host (including Windows)
- **When** `evidence_figure_metrics.json` and `run_metadata.json` are written
- **Then** they use LF line endings and UTF-8 encoding (no CRLF), so the committed artifacts are byte-stable across the Windows authoring host and the Linux CI runner

#### Scenario: Mutable image tag is rejected

- **Given** a mutable image tag (e.g. `ghcr.io/talmolab/mosquito-cfd:latest`) with no `sha256:` digest
- **When** the figure provenance is captured
- **Then** it raises `ValueError` (inherited from `capture_surrogate_run_metadata`) rather than recording provenance without a pinned image

#### Scenario: A fine figure without a CFD cost writes nothing

- **Given** the `fine` grid profile and no CFD cost per step (or 0, a negative value, NaN or inf), the `coarse` profile given a per-step cost, or an unknown profile name
- **When** figure generation is invoked
- **Then** it raises `ValueError` and the output directory contains no artifact

### Requirement: Cluster-free evidence-figure tests

The figure generator SHALL be tested entirely **cluster-free** (CC-2) — no RunAI, no GPU, no
plotfiles, no `train` dependency-group. Tests SHALL use a tiny synthetic predictions parquet and a
tiny metrics dict, and SHALL assert the quasi-steady-reference formula on known arrays, the
config-name parsing, the CC-3 helper as the single normalization source, the per-panel annotation
values, the figure structure (three scatter axes; a shared config→color legend; **no**
Sane–Dickinson reference series and **no** phase-only baseline curve on any axis; caption/annotation
text present) via the Matplotlib object model (not pixels), the artifact schemas, and the provenance
digest guard.

#### Scenario: Tests run without cluster, GPU, or plotfiles

- **Given** a host with no RunAI access, no GPU, and no plotfiles
- **When** the evidence-figure test suite runs
- **Then** every test executes and passes using only the tiny synthetic parquet/metrics fixtures, with no RunAI call, no CUDA requirement, and no plotfile read

#### Scenario: Figure structure is asserted via the Matplotlib object model

- **Given** a generated figure object
- **When** its structure is inspected
- **Then** the test asserts three scatter axes, a shared config→color legend (one entry per held-out config) with **no** Sane–Dickinson reference series and **no** phase-only baseline curve on any axis (no line or scatter beyond the per-config points and the 1:1 line), and the presence of the caption and per-panel annotation text — without comparing rendered pixels

### Requirement: Force-only evidence-figure scope guard

The figure generator SHALL consume **only** the committed `holdout_predictions.parquet` and
`metrics.json` (plus the validated geometry module constants) and SHALL NOT read AMReX
plotfiles/velocity/pressure fields, build a DoMINO/latent-dynamics encoder, or integrate any RL loop
(CC-6).

#### Scenario: Generator requires only the committed surrogate artifacts

- **Given** the figure-generation inputs
- **When** the generator runs
- **Then** it requires only the predictions parquet and metrics.json (and module geometry constants) — it neither accepts nor requires a plotfile/field path — and it produces only the figure and its sidecar artifacts, with no field reconstruction, latent state, or RL interaction

### Requirement: Re-normalization preserves surrogate skill (scale-invariance)

Re-deriving force/moment coefficients under a different per-configuration normalization-scale convention SHALL rescale the CFD targets and the surrogate predictions by the **same** constant,
leaving the held-out **R²** and the predicted-vs-CFD relationship invariant. Throughout this
requirement the convention factor is `k = f_ref_old / f_ref_new`; because `CF = F / f_ref`, the
re-normalized coefficient is `CF_new = k · CF_old`, so going from the old convention to the new one
**multiplies** every coefficient by `k` and going back **divides** by it. The committed
`holdout_predictions.parquet` has held the new (van Veen) convention since #36, when every `CF_*`
column was multiplied by exactly `k` (`k = f_ref(R_TIP) / f_ref(R_GYRATION) = (R_TIP / R_GYRATION)²`,
≈ 3.120), so re-expressing it on the old (peak-tip, `F_ref(R_TIP)`) reference divides by `k`. That
re-expression changes the normalization only. It is not the corpus as it was before #36: the raw
columns were regenerated since, to fix a geometry defect rather than as a re-normalization
(`fix-force-surrogate-sweep-hinge`), and the moment reference point
and the sign changed (`fix-moment-reference-hinge`, `fix-wing-force-sign-convention`). The frozen corpus's raw
force/moment columns and IB-particle CSVs SHALL NOT be regenerated for a re-normalization convention
change; only derived coefficients change, and no surrogate retraining SHALL be required for that case.

A change of force/moment **sign** convention (`fix-wing-force-sign-convention`, #109) is this scale
case with `k = −1`: the raw columns stay frozen, every `CF_*` becomes exactly `−CF_old` (`k = −1` is
its own inverse, so multiplying and dividing by it agree), and the
held-out R² and phase-baseline skill are invariant, so no retrain is *required*. That change
nevertheless retrains both surrogates **by decision**, so that every committed surrogate is
reproducible by the trainer from its committed dataset; it is neither a raw-corpus regeneration nor an
exception to the frozen-corpus guarantee below.

This invariance is a property of **scale** conventions specifically. A change of moment **reference
point** is not a scale change: the parallel-axis shift `M_hinge = M_origin + (r_origin − r_hinge) × F`
is affine and row-dependent, so the corrected column is **not** the old one times a constant, the
held-out R² is **not** preserved, and retraining **is** required. Such a change SHALL be treated as a
documented exception on the same footing as a geometry-defect fix.

This frozen-corpus guarantee has exactly **two** documented exceptions.
`fix-force-surrogate-sweep-hinge` regenerated the raw corpus once to correct a wing-hinge geometry
defect present in every configuration since the corpus was first generated (the hinge was frozen from
a pre-refactor deck against a geometry file that had since moved to a new axis convention).
`fix-moment-reference-hinge` re-derived the moment coefficients about the wing hinge, leaving the raw
columns untouched but requiring a retrain. Neither is a
precedent for routine re-runs — any future raw-corpus regeneration, or any further reference-point
change, requires its own equally explicit, equally documented exception.

#### Scenario: R² is invariant under re-normalization

- **Given** the committed `examples/prelim_sweep/surrogate/holdout_predictions.parquet` (`CF_x_true/pred`, `CF_z_true/pred`, …), already in the new (van Veen) convention, whose `R²` matches `metrics.json`
- **When** both the `*_true` and `*_pred` columns are re-expressed on the old (peak-tip) reference by dividing them by the convention factor `k = f_ref_old / f_ref_new` (≈ 3.120)
- **Then** the recomputed per-target `R²` for `CF_x` and `CF_z` each equals the committed one within `1e-9`, confirming no retrain is needed
- **And** the `RMSE`/`MAE` on the old reference are the committed ones divided by `k`, within `1e-9` relative (reported honestly), while the scatter shape is unchanged (axes relabeled)

#### Scenario: Raw corpus stays frozen under re-normalization; only derived coefficients move

- **Given** a re-normalization convention change (not a geometry-defect fix, and not a change that retrains by decision such as `fix-wing-force-sign-convention`) re-derives the corpus coefficients
- **When** `dataset.parquet` is regenerated
- **Then** its raw `Fx, Fy, Fz, Mx, My, Mz` column **values** are exactly equal (e.g. `pandas.testing.assert_frame_equal(..., check_exact=True)`) to the committed corpus, only the derived `CF_*` columns change (each new column equals the old multiplied by `k`), and the committed `metrics.json` per-target `R²` is reused unchanged (within `1e-9`)

#### Scenario: Degenerate re-normalization is rejected

- **Given** a convention factor that is undefined — `f_ref_new = 0` (so `k` divides by zero) or a `holdout_predictions.parquet` missing a required `CF_*_true`/`CF_*_pred` column
- **When** the scale-invariance check is run
- **Then** it raises `ValueError` (or `KeyError` for the missing column) rather than emitting `inf`/`NaN` R² or silently skipping the target

#### Scenario: A documented geometry-defect fix is the sole exception to the frozen-corpus guarantee

- **Given** the corpus's raw force columns were generated from a deck with an incorrect wing-hinge placement (a geometric defect, not a normalization-convention choice)
- **When** the corpus is regenerated to fix that defect
- **Then** the regeneration is accompanied by an OpenSpec change (`fix-force-surrogate-sweep-hinge`) that names the defect, and this requirement's "SHALL NOT be regenerated" clause is understood to apply to normalization-convention changes, not to this documented correctness exception

#### Scenario: A reference-point change is not scale-invariant and does require a retrain

- **Given** the moment reference point moves from the particle origin to the wing hinge, so `CF_mx`/`CF_mz` are re-derived via a parallel-axis shift while the raw `Mx/My/Mz` columns stay frozen
- **When** the corrected corpus is compared with the committed one
- **Then** the new `CF_mx` column is **not** the old one times any constant (`CF_mx_new / CF_mx_old` is not constant across rows), so the R²-invariance argument does not apply and the committed `metrics.json` SHALL NOT be reused
- **And** the surrogate is retrained, because the model is a single shared-trunk multi-output network whose remaining targets' predictions also move
- **And** the raw `Fx..Mz` columns remain exactly equal to the committed corpus, so the frozen-raw-corpus guarantee itself is not breached

#### Scenario: A sign-convention change is the k = −1 scale case

- **Given** the corpus re-extracted by `fix-wing-force-sign-convention`
- **When** it is compared with the corpus committed before that change
- **Then** the raw `Fx..Mz` column values are exactly equal, and every `CF_*` column is the negation of the old one (`k = −1`), as verified by "Sign re-extraction and retrain pass pre-registered gates"
- **And** the frozen raw-force sha256 pins hold, so the change is not counted among the frozen-corpus exceptions

### Requirement: Fine-grid pilot base deck is deck-invariant except grid resolution

`examples/prelim_sweep_fine_pilot/base_inputs.3d.fine` SHALL be an exact copy of the frozen
`examples/prelim_sweep/base_inputs.3d.validation` (the sweep's coarse base deck), changing
**only** `amr.n_cell` (`64 32 64` → `256 128 256`). `ns.fixed_dt`, `particle_inputs.radius`,
and every other key SHALL be identical, so the coarse↔fine difference is isolated to spatial
refinement (the fallback to `ns.fixed_dt = 2.5e-4`, if a config's run diverges, happens as a
per-config runtime override — not a change baked into this shared base deck).

#### Scenario: Fine base deck matches the frozen coarse base deck except n_cell

- **Given** `examples/prelim_sweep/base_inputs.3d.validation` (the frozen coarse base) and
  `examples/prelim_sweep_fine_pilot/base_inputs.3d.fine`
- **When** both decks are parsed into `{key: value}` maps (comments stripped, whitespace
  normalized)
- **Then** the symmetric difference of keys is empty, and the only differing value is
  `amr.n_cell` (`"64 32 64"` in the coarse base, `"256 128 256"` in the fine base)

### Requirement: Fine-grid pilot decks are reproducibly generated via the unmodified sweep generator

The 3 pilot decks SHALL be produced by calling the existing
`mosquito_cfd.force_surrogate.sweep.generate_sweep()`, unmodified in behaviour, against the fine
base deck and a pilot-specific output directory — no change to the behaviour of `sweep.py`, and
no hand-edited decks.

#### Scenario: Pilot decks are byte-reproducible from the fine base deck and the 3 pilot configs

- **Given** `base_inputs.3d.fine`, the 3 pilot configs (`s55_f115_p45`, `s45_f100_p45`,
  `s35_f085_p45`, each with `pitch_amp_deg=45`), `n_wingbeats=2`, and `dt=5e-4`
- **When** `generate_sweep()` is called twice with identical arguments (aside from the
  caller-supplied timestamp)
- **Then** the two runs produce byte-identical `inputs/inputs.3d.<name>` deck files and an
  identical `sweep_manifest.json` (mirroring the existing byte-reproducibility guarantee
  already proven for the coarse 27-config corpus)

#### Scenario: Pilot max_step matches the existing run-duration formula

- **Given** the 3 pilot configs' `frequency_fstar` values (1.15, 1.00, 0.85), `n_wingbeats=2`,
  and `dt=5e-4`
- **When** `derive_run_duration` computes each config's `max_step`
- **Then** the values are exactly 3478, 4000, and 4706 respectively (`round(n_wingbeats / f* /
  dt)`, the existing, unmodified formula)

### Requirement: Fine-grid pilot artifacts are isolated from the frozen coarse corpus

Nothing generated or submitted for this pilot SHALL write into, modify, or otherwise touch
`examples/prelim_sweep/` (the frozen, byte-identical 27-config coarse corpus) — the same
frozen-artifact guarantee already established elsewhere in this spec for the corpus's raw force
columns (see "Re-normalization preserves surrogate skill (scale-invariance)"), extended here to
a sibling pilot process rather than a re-normalization trigger. All pilot artifacts (base deck,
generated decks, manifests, force CSVs, run metadata, report) SHALL live under a separate
`examples/prelim_sweep_fine_pilot/` directory, and cluster submission SHALL target a
pilot-specific `WORKSPACE_HOSTPATH`, never the coarse corpus's path.

#### Scenario: Pilot output directory and workspace path are statically distinct from the coarse corpus's

- **Given** the pilot generation script's output-directory constant and the pilot's configured
  `WORKSPACE_HOSTPATH`
- **When** each is compared against `examples/prelim_sweep/` and the coarse corpus's own NFS
  hostpath, respectively — as a static check, not one that requires actually running generation
  or submitting a workflow
- **Then** both are confirmed distinct strings/paths before any generation or submission happens

#### Scenario: Coarse corpus is unperturbed by the pilot

- **Given** the frozen `examples/prelim_sweep/` directory's committed contents (decks,
  `sweep_manifest.json`, `dataset.parquet`, `run_metadata.json`) before the pilot is run
- **When** the fine-grid pilot is generated and submitted
- **Then** every file under `examples/prelim_sweep/` is byte-identical to its pre-pilot state
  (checked via `sha256`, mirroring the existing frozen-corpus reproducibility tests) — this is a
  passive, one-time confirmation of the static guarantee above, not a repeatable automated test
  that re-executes generation against the real corpus path on every run

### Requirement: Fine-grid pilot per-config run metadata is committed with provenance

Each attempted pilot config's provenance SHALL be committed once its cluster run completes (or
is abandoned as unstable): `run_metadata_<config-name>.json` with the same schema as
`run_metadata_t3c.json` (git/docker/hardware/timing), committed incrementally per config as it
finishes rather than held until all 3 configs are done.

#### Scenario: Per-config run metadata is committed once its run completes (Session B)

- **Given** a pilot config's cluster run has completed (stable, with or without the fallback)
- **When** `examples/prelim_sweep_fine_pilot/run_metadata_<config-name>.json` is read
- **Then** it has the same required fields as `run_metadata_t3c.json` (`git`, `docker_image`,
  `image_digest`, `timing.wall_time_s`, `timing.timesteps`, `timing.s_per_step`, `fixed_dt`,
  `dt_reduced`) — this scenario is checked (and skipped if not yet true) **per config
  independently**, matching the `add-wing-fine-grid-convergence` Session A/Session B pattern, so
  a partially-complete pilot (e.g. 1 of 3 configs done) still reports 1 pass + 2 skips rather
  than one all-or-nothing result

### Requirement: Fine-grid pilot report documents per-config stability and a cost/go-no-go verdict

A pilot report SHALL document, per attempted config, whether it was stable at `dt=5e-4`, needed
the `2.5e-4` fallback, or was unstable even with the fallback — plus a real (measured, not
merely estimated) cost projection for the full 27-config regeneration and an explicit go/no-go
recommendation. An unstable-even-with-fallback config SHALL be recorded as a genuine finding,
not silently omitted or retried indefinitely, and any partial force-CSV/log artifacts from an
aborted run SHALL be committed as evidence alongside that finding rather than discarded.

#### Scenario: Pilot report is present and covers all attempted configs

- **Given** the pilot has been run (fully or partially, including a config that never
  completes or is found unstable)
- **When** the pilot report is read
- **Then** it lists a stability outcome (`stable_at_5e-4` / `stable_at_2.5e-4_fallback` /
  `unstable`) and a measured wall-time / `s_per_step` for every config that was attempted, and
  a full 27-config cost projection derived from those measurements

### Requirement: Full fine-grid corpus decks reuse the unmodified sweep generator with default grid and holdout

The 27 full-corpus decks SHALL be produced by calling the existing
`mosquito_cfd.force_surrogate.sweep.generate_sweep()`, unmodified in behaviour, against the pilot's
already-committed fine base deck (`examples/prelim_sweep_fine_pilot/base_inputs.3d.fine`) with **no** `configs=` or
`n_holdout=` override — `configs` SHALL default to `build_kinematic_grid()`'s full 27-point
preliminary grid and `n_holdout` SHALL default to `N_HOLDOUT` (6), unlike the pilot's forced
`n_holdout=0` (which was required only because 3 configs cannot support a 6-config holdout). No
new base deck and no change to the behaviour of `sweep.py`.

#### Scenario: Full corpus generation uses the default 27-config grid and a non-degenerate holdout

- **Given** the fine base deck and no `configs=`/`n_holdout=` arguments supplied
- **When** `generate_sweep()` runs
- **Then** the resulting `sweep_manifest.json` has exactly 27 configs matching
  `build_kinematic_grid()`'s own `stroke_amp_deg`/`frequency_fstar`/`pitch_amp_deg` axes, and
  `manifest["holdout"]["n_holdout"] == 6` with a non-empty `config_names` list

#### Scenario: Full corpus decks are byte-reproducible

- **Given** the fine base deck and the default 27-config grid
- **When** `generate_sweep()` is called twice with identical arguments (aside from the
  caller-supplied timestamp)
- **Then** the two runs produce byte-identical `inputs/inputs.3d.<name>` deck files and an
  identical `sweep_manifest.json`

### Requirement: Full fine-grid corpus artifacts are isolated from the frozen coarse corpus and the pilot

Nothing generated for the full corpus SHALL write into, modify, or otherwise touch
`examples/prelim_sweep/` (the frozen coarse corpus) or `examples/prelim_sweep_fine_pilot/` (the
already-committed pilot). All full-corpus artifacts (generated decks, manifests, and — once the
future cluster run completes — force CSVs and run metadata) SHALL live under a separate
`examples/prelim_sweep_fine/` directory, and cluster submission SHALL target a full-corpus-
specific `WORKSPACE_HOSTPATH`, distinct from both the coarse corpus's and the pilot's.

#### Scenario: Full corpus output directory and workspace path are statically distinct from both the coarse corpus's and the pilot's

- **Given** the full-corpus generation script's output-directory constant and its configured
  `WORKSPACE_HOSTPATH`
- **When** each is compared against `examples/prelim_sweep/` and
  `examples/prelim_sweep_fine_pilot/` and their respective NFS hostpaths — as a static check, not
  one that requires actually running generation
- **Then** all four comparisons are confirmed distinct strings/paths before any generation happens

#### Scenario: The output directory guard rejects both frozen paths

- **Given** the full-corpus generation script's `_validate_output_dir` guard
- **When** it is called with `examples/prelim_sweep/` or `examples/prelim_sweep_fine_pilot/` as
  the requested `--output`
- **Then** it raises `ValueError` for both, and does not raise for the script's own real
  `OUTPUT_DIR`

#### Scenario: The CLI rejects a frozen-path `--output` without generating anything

- **Given** the full-corpus script's `main()` invoked with `--output` pointed at a decoy standing
  in for a frozen path (via a monkeypatched constant, never the real coarse-corpus or pilot
  directory)
- **When** `main()` runs
- **Then** it raises `SystemExit` before calling `generate_sweep()` — the guard's `ValueError` is
  converted to a `parser.error()` at the CLI boundary, exactly as the pilot's own
  `generate_pilot.py` does

### Requirement: Argo sweep-submission parallelism is overridable without mutating the committed workflow

`cluster/argo/scripts/submit_workflow.sh`'s `full` command SHALL accept an optional `--parallelism`
flag that overrides the submitted workflow's concurrency without editing the checked-in workflow
file — since Argo's `spec.parallelism` is a hardcoded `int` field with no `{{...}}`
parameter-templating support (see this capability's base spec, "Concurrency and total runtime are
bounded," which this requirement is additive to, not a replacement for) and `argo submit` provides
no CLI override for it. When the flag is supplied, the script SHALL apply the override by submitting an anchored,
self-verifying `sed`-patched temporary copy of the workflow file, leaving the committed file
unchanged on disk. When the flag is **omitted**, the script SHALL submit the committed workflow
file unpatched — there is no separate hardcoded default that could drift from the committed
file's actual value. This requirement is a sibling of, and independent of, "Argo sweep-submission
provisions the NFS workspace before submitting" (below) — the two flags compose freely and neither
implies the other.

#### Scenario: `--parallelism` overrides concurrency without touching the committed file

- **Given** `cluster/argo/scripts/submit_workflow.sh full --parallelism 1`
- **When** the command runs
- **Then** the sed-patched temporary copy of the workflow that would be passed to `argo submit`
  has `parallelism: 1`, and `cluster/argo/workflows/force-surrogate-sweep.yaml` on disk is
  byte-identical (same `sha256`) before and after the command runs — this is verified cluster-free
  (a stub `argo` executable capturing what it was invoked with), not against a live cluster

#### Scenario: Omitting `--parallelism` is a true no-op, not a re-patch with a hardcoded default

- **Given** `cluster/argo/scripts/submit_workflow.sh full` invoked with no `--parallelism` flag
- **When** the command runs
- **Then** the committed `force-surrogate-sweep.yaml` is passed to `argo submit` **unpatched** —
  no temporary file is created at all — so its `parallelism: 3` is whatever the committed file
  actually says, not a second, independently-hardcoded "3" in the shell script that could silently
  diverge if the committed value is ever changed

#### Scenario: An invalid `--parallelism` value is rejected before any file is touched

- **Given** `cluster/argo/scripts/submit_workflow.sh full --parallelism 0` (or a negative or
  non-integer value, e.g. `-1` or `abc`)
- **When** the command runs
- **Then** it fails fast with a clear error before creating any temporary file or invoking `argo
  submit`, and the committed workflow file is untouched

#### Scenario: A failed substitution is never silently submitted

- **Given** the workflow file's top-level `parallelism: <N>` line is missing or does not match
  the expected anchored pattern (e.g. the line was reformatted)
- **When** `--parallelism` is supplied
- **Then** the script fails with a clear error rather than submitting an unpatched temporary copy
  that would silently run at the wrong concurrency

#### Scenario: `--parallelism` and provisioning compose without interfering with each other

- **Given** `cluster/argo/scripts/submit_workflow.sh full --parallelism 0` (an invalid value) with a valid, current corpus-dir/workspace-hostpath pair
- **When** the command runs
- **Then** it still fails fast on the invalid `--parallelism` value before invoking the stub `argo`, and provisioning's copy step (if it already ran) has no bearing on that rejection — an invalid `--parallelism` is not masked or bypassed by provisioning having succeeded first

### Requirement: Sweep base deck hinge is geometrically consistent with the wing geometry

Every hand-authored sweep base deck SHALL place `particle_inputs.hinge_{x,y,z}` at the wing's own
**root** along the geometry's actual span axis — this applies to
`examples/prelim_sweep/base_inputs.3d.validation` and
`examples/prelim_sweep_fine_pilot/base_inputs.3d.fine` — derived from the referenced
`particle_inputs.geometry_file` marker extent — **not** merely matched by byte-identity to another
committed file. Along the span axis, the hinge-to-centre arm SHALL equal the geometry's own
half-span (from its marker extent) within a documented tolerance; along the two non-span axes, the
hinge SHALL exactly equal the wing centre (`particle_inputs.{x,y,z}`) — no spurious offset. This
guard is independent of, and in addition to, any byte-identity/deck-invariance guard elsewhere in
this spec, precisely because byte-identity alone cannot detect a value that is self-consistently
wrong.

#### Scenario: Coarse and fine base decks place the hinge at the span root

- **Given** `examples/prelim_sweep/base_inputs.3d.validation`, `examples/prelim_sweep_fine_pilot/base_inputs.3d.fine`, and the committed `examples/flapping_wing/wing.vertex`
- **When** each deck's hinge is checked against the vertex file's marker extent along the span axis (y)
- **Then** each deck's `hinge_y` arm from `particle_inputs.y` equals the vertex file's own half-span within tolerance, and `hinge_x`/`hinge_z` exactly equal `particle_inputs.x`/`particle_inputs.z`

#### Scenario: The live validation deck already satisfies the guard (calibration baseline)

- **Given** `examples/flapping_wing/inputs.3d.validation` (never affected by the bug this guard targets)
- **When** the same geometric-consistency check is applied to it
- **Then** it passes, confirming the guard's tolerance is calibrated against a known-correct deck and not merely tuned to accept the corrected sweep decks

#### Scenario: A midspan-pivot hinge is rejected

- **Given** a synthetic deck whose hinge equals the wing centre along the span axis (zero arm — the pre-fix defect's exact shape)
- **When** the geometric-consistency check is applied
- **Then** it raises / reports failure, naming the expected vs actual span arm

#### Scenario: A spurious non-span-axis offset is rejected

- **Given** a synthetic deck whose span-axis hinge arm correctly equals the geometry's half-span, but whose non-span-axis hinge coordinate (e.g. `hinge_z` when the span axis is y) differs from the wing centre (`particle_inputs.z`) by a nonzero offset — the second, independently wrong half of the original defect's exact shape (`hinge_z = 2.5` against a wing centre `z = 4.0`)
- **When** the geometric-consistency check is applied
- **Then** it raises / reports failure, naming the offending non-span axis and the expected-vs-actual coordinate — a deck can fail this scenario while passing the span-arm scenario above, and both checks are required independently

### Requirement: Cluster-free wing-phase geometric diagnostic

The force-surrogate module SHALL provide a reusable, parameterized function that renders a sweep
configuration's wing-marker positions at four phases of one wingbeat (t = 0, T/4, T/2, 3T/4) in the
stroke plane, computed from the configuration's kinematics, hinge, and `wing.vertex` alone — no CFD
run, plotfile, or force CSV required. It SHALL use the canonical
`mosquito_cfd.benchmarks.wing_kinematics` rotation functions (not a re-derived rotation), and SHALL
emit the same three-artifact provenance convention as the evidence figure: `<name>.png`,
`<name>_metrics.json` (the numeric span-arm/hinge values the figure displays, matching the
geometric-consistency guard's own computation), and a `run_metadata.json` via
`capture_surrogate_run_metadata`. A thin CLI driver SHALL default to a documented representative
sample of configurations (not all 54, since the kinematics amplitude/frequency doesn't affect
hinge correctness) with an explicit `--config all` override, and the sampling choice SHALL be
documented in the figures README (no silent caps).

#### Scenario: Diagnostic figure matches the geometric-consistency guard's own numbers

- **Given** a sweep configuration and the committed `wing.vertex`
- **When** the wing-phase diagnostic is built for that configuration
- **Then** its `<name>_metrics.json` span-arm and hinge values are numerically identical to what the geometric-consistency guard (this spec) computes for the same deck — the figure and the automated check are provably checking the same underlying geometry, not two independently-tunable numbers

#### Scenario: Runs without any CFD output present

- **Given** a sweep configuration's input deck and `wing.vertex`, with no force CSV, plotfile, or cluster access available
- **When** the wing-phase diagnostic is built
- **Then** it succeeds, using only the deck's kinematics/hinge parameters and the geometry file

#### Scenario: Default sample is documented, not silent

- **Given** the CLI driver invoked with no `--config` argument
- **Then** it renders a documented, named subset of configurations (not all 54) and states in its own `--help` text and the figures README which configurations are included and why

### Requirement: Argo sweep-submission provisions the NFS workspace before submitting

`cluster/argo/scripts/submit_workflow.sh`'s `full` and `smoke` commands SHALL provision the
`--workspace-hostpath` from the local, git-committed corpus directory (its `inputs/` and the
canonical `examples/flapping_wing/wing.vertex`; `sweep_manifest*.json` additionally for `full`,
which reads it, but not for `smoke`, which runs a single named deck and never reads the manifest)
**before** calling `argo submit`, translating the cluster-hostPath convention
(`/hpi/hpi_dev/...`) to the WSL-visible mount point (`/mnt/hpi_dev/...`, per
`openspec/project.md`'s path table) before any filesystem operation — `submit_workflow.sh` runs
inside WSL, so operating on the unstranslated cluster-path string would silently no-op or write to
the wrong location while still reporting success. Provisioning SHALL replace (not merge into) any
prior `inputs/` content at the destination, SHALL verify the copy of `wing.vertex` specifically by
content hash (the one artifact with a documented history of silently drifting; `inputs/` and the
manifest rely on the replace-not-merge behavior plus `cp`'s own failure under `set -euo pipefail`),
and SHALL reject a `--corpus-dir`/`--workspace-hostpath` pair whose basenames don't match
(preventing one corpus's decks from being silently provisioned onto a different corpus's
workspace). Provisioning SHALL additionally reject a `--corpus-dir`/`--workspace-hostpath` pair
whose real (canonicalized) paths are **equal to, or nested inside, one another** — whether via an
identical literal path, two differently-spelled paths (relative vs. absolute, a trailing slash, a
symlink) naming the same real directory, or one path's real location being a descendant of the
other's (e.g. a coincidentally-matching basename deep inside the other's `inputs/` tree, even
though the two real paths are not byte-identical) — checked **before** the destructive
replace-not-merge step: an identity-only check is not enough, since `rm -rf
"$local_workspace/inputs"` destroys anything nested beneath it regardless of whether the nested
path is byte-identical to `$local_workspace` itself, and a basename-only comparison cannot
distinguish either hazard from two genuinely distinct corpora. Provisioning SHALL apply the
identical equal-to-or-nested-inside rejection to `WING_VERTEX_SOURCE` against the resolved
`--workspace-hostpath`: without it, a `WING_VERTEX_SOURCE` located at or under the workspace
(e.g. inside the `inputs/` tree the replace-not-merge step wipes, or exactly at the destination
`wing.vertex` path) can be deleted or corrupted by the same replace-not-merge step before the
final copy reads from it. It fails fast and loudly rather
than causing the submitted
workflow's pods to retry a mount for hours (issue #62) or, worse, silently run against stale or
mismatched geometry. Provisioning SHALL default to on and SHALL be skippable via an explicit
`--no-provision` flag for an operator who has already verified the workspace is current. This is
additive to, and independent of, the existing `--parallelism` override — sibling requirements, not
a replacement for either (cross-referenced from both requirements' descriptions, not a one-way
pointer).

#### Scenario: A stale or missing NFS workspace is provisioned before submission

- **Given** a `--corpus-dir` containing `inputs/` + `sweep_manifest.json` whose basename matches `--workspace-hostpath`'s basename, and a `--workspace-hostpath` (resolved to its local mount point) that is empty or contains stale content
- **When** `submit_workflow.sh full` runs (verified cluster-free via a stub `argo` executable and a `tmp_path`-rooted `--workspace-hostpath`/`CLUSTER_NFS_PREFIX`/`LOCAL_NFS_PREFIX`, per the existing `--parallelism` test convention — never a live cluster or real NFS mount)
- **Then** the resolved local workspace directory contains a byte-identical copy of `inputs/` and `sweep_manifest*.json` (verified by content equality at the test level, mirroring the existing `--parallelism` test's hashlib convention) and a copy of `wing.vertex` whose content hash the script **itself** verifies against the canonical source before proceeding — `wing.vertex` gets script-internal verification because it is the one artifact with a documented history of silently drifting; `inputs/`/the manifest rely on the replace-not-merge behavior (below) plus `cp`'s own failure under `set -euo pipefail` — and this provisioning completes before the stub `argo` is ever invoked

#### Scenario: A dropped config does not survive provisioning (replace, not merge)

- **Given** a `--workspace-hostpath` whose `inputs/` already contains a deck for a config that no longer exists in the current `--corpus-dir` (e.g. a config dropped when the corpus grid changed)
- **When** provisioning runs
- **Then** that stale deck is gone from the resulting `inputs/` afterward — provisioning replaces the destination's `inputs/` wholesale rather than only adding/overwriting matching filenames, so a shrunk or changed corpus can never leave an orphaned, silently-stale deck behind (the same failure class as a stale `wing.vertex`, just for `inputs/`)

#### Scenario: `smoke` provisions without requiring a manifest

- **Given** a `--corpus-dir` containing `inputs/` but no `sweep_manifest.json` (a lone deck being smoke-tested ad hoc, before any manifest exists)
- **When** `submit_workflow.sh smoke` runs
- **Then** provisioning succeeds (copying `inputs/` and `wing.vertex` only) and the stub `argo` is invoked — `smoke` never requires the manifest, unlike `full`

#### Scenario: The default cluster-to-local path translation is exactly right

- **Given** `CLUSTER_NFS_PREFIX`/`LOCAL_NFS_PREFIX` left at their real-world defaults (not overridden by a test — the script is sourced directly so the translation function is called with production defaults, not a test-substituted prefix pair)
- **When** the path-translation function is applied to `/hpi/hpi_dev/users/eberrigan/mosquito-cfd/examples/prelim_sweep`
- **Then** it returns `/mnt/hpi_dev/users/eberrigan/mosquito-cfd/examples/prelim_sweep` exactly — a pure string-substitution check requiring no real filesystem or mount, since the real mount can't be exercised in CI

#### Scenario: A sibling cluster export sharing the prefix string is not mistranslated

- **Given** a hostpath under a *different* cluster export that happens to share `CLUSTER_NFS_PREFIX` as a string prefix but not as a path component (e.g. `/hpi/hpi_dev_archive/...` against the default `/hpi/hpi_dev` prefix)
- **When** the path-translation function is applied
- **Then** it returns the input unchanged (no translation applied) rather than silently rewriting it under `LOCAL_NFS_PREFIX`'s tree, which has no relationship to that sibling export — the prefix match is anchored on a path-component boundary (exact match or followed by `/`), not a bare string prefix

#### Scenario: A missing corpus-dir, a corpus-dir that is a file, or a corpus-dir missing inputs/, fails before any cluster action

- **Given**, separately: a `--corpus-dir` that does not exist at all; a `--corpus-dir` path that exists but is a file, not a directory; and a `--corpus-dir` that exists but whose `inputs/` subdirectory does not
- **When** `submit_workflow.sh full` runs for each
- **Then** each fails with a clear, **distinguishable** error (naming which condition applies — nonexistent vs. not-a-directory vs. missing `inputs/`), and the stub `argo` is never invoked for any of them (mirrors the existing `--parallelism` "fails before touching anything" convention)

#### Scenario: `full` additionally requires a manifest and its units sidecar; `smoke` does not

- **Given**, separately, a `--corpus-dir` containing `inputs/` but no `sweep_manifest.json`, and one containing `sweep_manifest.json` but no `sweep_manifest.units.json`
- **When** `submit_workflow.sh full` runs for each
- **Then** each fails with a clear error naming the specific missing file, before any copy or the stub `argo` is invoked — distinct from the `smoke` scenario above, where the identical corpus-dir provisions successfully because `smoke` never requires either manifest file

#### Scenario: A missing canonical `wing.vertex` source fails clearly

- **Given** `WING_VERTEX_SOURCE` resolving to a path that does not exist
- **When** provisioning runs
- **Then** it fails with a clear error naming the missing source, before the stub `argo` is invoked — not a bare `cp: cannot stat` message

#### Scenario: A corpus-dir/workspace-hostpath basename mismatch is rejected

- **Given** `--corpus-dir examples/prelim_sweep` (the coarse corpus) together with `--workspace-hostpath .../examples/prelim_sweep_fine` (the fine corpus's path) — the exact mistake of overriding one flag without the other
- **When** `submit_workflow.sh full` runs
- **Then** it fails with a clear error naming both mismatched paths, before any copy or the stub `argo` is invoked

#### Scenario: `--no-provision` skips the copy but still submits

- **Given** `submit_workflow.sh full --no-provision`, with a `--workspace-hostpath` that already contains different content than the local corpus-dir
- **When** the command runs
- **Then** the workspace-hostpath's existing content is left unchanged (no copy attempted), and the stub `argo` is still invoked with the submission proceeding normally

#### Scenario: Provisioned `wing.vertex` always matches the canonical file, independent of which corpus-dir is used

- **Given** at least two different `--corpus-dir`/`--workspace-hostpath` pairs (coarse and fine), neither of which carries its own committed `wing.vertex`
- **When** provisioning runs for each independently
- **Then** each resolved workspace's `wing.vertex` is byte-identical to the single canonical `examples/flapping_wing/wing.vertex`, never a different or stale copy, **for every corpus-dir tested** — this is the specific defect this requirement exists to prevent (this session found the live coarse corpus's NFS `wing.vertex` did not match any git-committed version)

#### Scenario: The script's own hardcoded defaults name the same corpus

- **Given** `submit_workflow.sh`'s built-in `CORPUS_DIR` and `WORKSPACE_HOSTPATH` defaults, with neither overridden
- **When** their basenames are compared
- **Then** they match — a static guard so a future edit to only one default (exactly the failure class this requirement fixes) is caught before it ever reaches the runtime basename-mismatch check on a real submission

#### Scenario: `--help` documents the new flags

- **Given** `submit_workflow.sh help`
- **When** the command runs
- **Then** its output names both `--corpus-dir` and `--no-provision`

#### Scenario: A `--corpus-dir`/`--workspace-hostpath` pair resolving to the same real path is rejected before any deletion

- **Given** a `--corpus-dir` and a `--workspace-hostpath` that either are the identical literal
  path, or are two differently-spelled paths (e.g. one with a trailing slash, or a `./`-relative
  spelling, or one reached via a symlink) that resolve to the same real directory
- **When** `submit_workflow.sh full` (or `smoke`) runs
- **Then** it fails fast with a clear, `die`-style error message before any filesystem mutation
  — in particular, before the `rm -rf` that would otherwise delete the corpus's own `inputs/`
  before the subsequent `cp -r` could read from it — and the corpus directory's `inputs/`
  contents are verified to still exist on disk afterward, not just that the command exited
  non-zero

#### Scenario: A `--corpus-dir` nested inside `--workspace-hostpath`'s own tree is rejected, not just an exact path match

- **Given** a `--corpus-dir` whose real path is a descendant of `--workspace-hostpath`'s real
  path (or vice versa) — e.g. a coincidentally-matching basename deep inside the other's
  `inputs/` tree — even though the two real paths are not byte-identical
- **When** `submit_workflow.sh full` (or `smoke`) runs
- **Then** it fails fast with a clear error before any filesystem mutation, the same as the
  exact-match case — an identity-only check is insufficient, since `rm -rf
  "$local_workspace/inputs"` destroys anything nested beneath it regardless of whether the
  nested path is byte-identical to `$local_workspace` itself

#### Scenario: A `WING_VERTEX_SOURCE` at or inside `--workspace-hostpath` is rejected before any deletion

- **Given** `WING_VERTEX_SOURCE` resolving to a real path that is equal to, or a descendant of,
  the resolved `--workspace-hostpath` (e.g. somewhere inside the `inputs/` tree the
  replace-not-merge step wipes, or exactly at the destination `wing.vertex` path)
- **When** `submit_workflow.sh full` (or `smoke`) runs
- **Then** it fails fast with a clear, `die`-style error message before any filesystem mutation
  — the identical hazard class as the `--corpus-dir`/`--workspace-hostpath` check above, just
  for the canonical wing.vertex source

#### Scenario: A `--corpus-dir`/`--workspace-hostpath` pair sharing a long path prefix but naming genuinely distinct siblings is not falsely rejected

- **Given** a `--corpus-dir` and a `--workspace-hostpath` with matching basenames whose parent
  directories share a long string prefix (e.g. `.../staging` and `.../staging_other`) but are
  genuinely distinct, non-nested sibling directories
- **When** `submit_workflow.sh full` (or `smoke`) runs
- **Then** provisioning succeeds normally — the same-path/nesting check is boundary-aware (a
  trailing path separator before comparing), so a shared string prefix alone never triggers a
  false rejection

### Requirement: Corpus-generation CLI drivers require an explicit timestamp

Both corpus-generation CLI drivers SHALL require `--timestamp` as an explicit, ISO-8601-validated
CLI argument with **no default value** — this applies to `examples/prelim_sweep/generate_sweep.py`
and `examples/prelim_sweep_fine/generate_full_corpus.py`. A real regeneration run must supply a
fresh, caller-chosen, well-formed timestamp — never silently reuse a literal from the script's
original authoring session (which would misleadingly stamp a corrected corpus's provenance as if
generated on the original, pre-fix date), and never accept an empty or malformed value that
`required=True` alone would not catch.

#### Scenario: Omitting `--timestamp` is rejected

- **Given** either driver invoked with no `--timestamp` argument
- **When** `main()` parses arguments
- **Then** it exits non-zero via argparse's own "required argument" error, before any file is read or written

#### Scenario: An empty or malformed `--timestamp` value is rejected

- **Given** either driver invoked with `--timestamp ""` or a non-ISO-8601 string (e.g. `"not-a-timestamp"`)
- **When** `main()` parses arguments
- **Then** it exits non-zero before any file is read or written — presence of the flag alone is not sufficient; the value must parse as ISO-8601

#### Scenario: A frozen-path rejection is not masked by the timestamp requirement

- **Given** a CLI invocation with `--output` pointed at a frozen/protected path (e.g. the committed pilot directory) **and** an explicit, valid `--timestamp` supplied
- **When** `main()` runs
- **Then** it exits via the frozen-path guard's own `SystemExit` (naming the protected path), not via a missing-`--timestamp` argparse error — the two guards are independently reachable, and supplying `--timestamp` is what makes that possible to observe

### Requirement: Argo sweep-submission deadline is overridable without mutating the committed workflow

`cluster/argo/scripts/submit_workflow.sh`'s `full` command SHALL accept an optional
`--active-deadline-seconds` flag that overrides the submitted workflow's `activeDeadlineSeconds`
without editing the checked-in workflow file — mirroring the existing `--parallelism` requirement
("Argo sweep-submission parallelism is overridable without mutating the committed workflow"),
which this requirement is additive to and independent of. Since the committed
`activeDeadlineSeconds: 86400` (24h) was implicitly sized for the committed default
`parallelism: 3`, overriding `--parallelism` alone without a matching deadline change can silently
doom a submission to a deadline-kill before completion (the failure mode observed in
`force-surrogate-sweep-7wrk7`, 0/27 configs completed at `parallelism=1`). When the flag is
supplied, the script SHALL apply the override by submitting an anchored, self-verifying
`sed`-patched temporary copy of the workflow file — the same mechanism as `--parallelism`, and
when both flags are supplied together, both patches SHALL land on the same temporary copy. When
the flag is **omitted** and `--parallelism` is also omitted, the script SHALL submit the
committed workflow file unpatched.

#### Scenario: `--active-deadline-seconds` overrides the deadline without touching the committed file

- **Given** `cluster/argo/scripts/submit_workflow.sh full --active-deadline-seconds 172800` (no
  `--parallelism`)
- **When** the command runs
- **Then** the sed-patched temporary copy passed to `argo submit` has
  `activeDeadlineSeconds: 172800` and an unchanged `parallelism:` line (the committed default),
  and `cluster/argo/workflows/force-surrogate-sweep.yaml` on disk is byte-identical (same
  `sha256`) before and after the command runs

#### Scenario: `--parallelism` and `--active-deadline-seconds` compose onto one temporary copy

- **Given** `cluster/argo/scripts/submit_workflow.sh full --parallelism 1
  --active-deadline-seconds 200000`
- **When** the command runs
- **Then** the single sed-patched temporary copy passed to `argo submit` has **both**
  `parallelism: 1` and `activeDeadlineSeconds: 200000` set correctly, and the committed workflow
  file is unchanged on disk

#### Scenario: Omitting both flags remains a true no-op

- **Given** `cluster/argo/scripts/submit_workflow.sh full` invoked with neither `--parallelism`
  nor `--active-deadline-seconds`
- **When** the command runs
- **Then** the committed `force-surrogate-sweep.yaml` is passed to `argo submit` unpatched — no
  temporary file is created at all

#### Scenario: An invalid `--active-deadline-seconds` value is rejected before any file is touched

- **Given** `cluster/argo/scripts/submit_workflow.sh full --active-deadline-seconds 0` (or a
  negative or non-integer value)
- **When** the command runs
- **Then** it fails fast with a clear error before creating any temporary file or invoking `argo
  submit`, and the committed workflow file is untouched

#### Scenario: A failed deadline substitution is never silently submitted

- **Given** the workflow file's top-level `activeDeadlineSeconds: <N>` line is missing or does not
  match the expected anchored pattern
- **When** `--active-deadline-seconds` is supplied
- **Then** the script fails with a clear error rather than submitting an unpatched or
  partially-patched temporary copy

#### Scenario: Help text documents the flag and the coupling risk

- **Given** `cluster/argo/scripts/submit_workflow.sh help`
- **When** the command runs
- **Then** its output documents `--active-deadline-seconds`, and separately documents the
  coupling risk that overriding `--parallelism` without a matching deadline change can silently
  doom a submission to a deadline-kill — not just the flag's existence in isolation

### Requirement: An overridden parallelism without an explicit deadline auto-scales the deadline instead of silently reusing a stale default

`cluster/argo/scripts/submit_workflow.sh full` SHALL compute a replacement `activeDeadlineSeconds`
instead of leaving the committed 24h value unpatched whenever `--parallelism` is overridden and
`--active-deadline-seconds` is **not** explicitly given. The computed value
SHALL be derived from the actual config count in the resolved `--corpus-dir`'s
`sweep_manifest.json` (not a hardcoded constant), a documented per-config-hours estimate, the
given parallelism, and a fixed retry margin, rounded up to a whole hour. An explicitly-supplied
`--active-deadline-seconds` SHALL always take precedence over the auto-computed value, and no
auto-scale computation SHALL be attempted when an explicit value is given.

#### Scenario: Overriding parallelism alone auto-scales the deadline

- **Given** `cluster/argo/scripts/submit_workflow.sh full --parallelism 1 --no-provision` with a
  `--corpus-dir` whose `sweep_manifest.json` declares exactly 3 configs (the real
  `{"configs": [...]}` schema), and no `--active-deadline-seconds`
- **When** the command runs
- **Then** the sed-patched temporary copy's `activeDeadlineSeconds` equals
  `ceil(3 * 2.4 / 1 + 4) * 3600 = 43200` seconds — not the committed default, and not a value
  independent of the actual manifest's config count. More generally, for any config count and
  parallelism, the computed value equals `ceil(config_count * 2.4 / parallelism + 4) * 3600`

#### Scenario: An explicit deadline is never overridden by auto-scale

- **Given** `cluster/argo/scripts/submit_workflow.sh full --parallelism 1
  --active-deadline-seconds 999999 --no-provision` with a `--corpus-dir` whose manifest is
  missing or otherwise unreadable
- **When** the command runs
- **Then** the command succeeds with `activeDeadlineSeconds: 999999` in the patched copy — the
  auto-scale computation is never attempted, so an unreadable manifest under this combination of
  flags does not cause a failure

#### Scenario: Auto-scale falls back to a working Python interpreter

- **Given** a `full` invocation where auto-scale is eligible to fire, and `python3` resolves on
  `PATH` but is non-functional (e.g. a Windows App-Execution-Alias stub), while `python` on
  `PATH` is a genuinely working interpreter
- **When** the command runs
- **Then** auto-scale succeeds by falling back to `python` — the script probes each candidate
  by actually invoking it, not merely checking that `PATH` resolution succeeds, and the broken
  `python3` is never used for the real computation

#### Scenario: Auto-scale fails clearly when no working interpreter is found at all

- **Given** a `full` invocation where auto-scale is eligible to fire, and neither `python3` nor
  `python` on `PATH` is a genuinely working interpreter
- **When** the command runs
- **Then** it fails fast with a clear, `die`-style error message before invoking `argo submit`,
  not an uncaught interpreter error

#### Scenario: Auto-scale fails clearly, not with a raw crash, when the manifest is unreadable

- **Given** `cluster/argo/scripts/submit_workflow.sh full --parallelism 2 --no-provision` with a
  `--corpus-dir` that exists but has no `sweep_manifest.json`, and no `--active-deadline-seconds`
- **When** the command runs
- **Then** it fails fast with a clear, `die`-style error message before invoking `argo submit`,
  not an uncaught interpreter traceback

#### Scenario: Auto-scale fails clearly, not with a raw crash, when the manifest exists but is malformed

- **Given** `cluster/argo/scripts/submit_workflow.sh full --parallelism 2 --no-provision` with a
  `--corpus-dir` whose `sweep_manifest.json` exists but is malformed (invalid JSON, missing the
  `"configs"` key, or `"configs"` present but not a list), and no `--active-deadline-seconds`
- **When** the command runs
- **Then** it fails fast with a clear error message before invoking `argo submit`, not an
  uncaught interpreter traceback and not a silently wrong deadline computed from a misread value

#### Scenario: Auto-scale refuses to fire when `--corpus-dir` and `--workspace-hostpath` name different corpora

- **Given** `cluster/argo/scripts/submit_workflow.sh full --parallelism 1 --no-provision` with a
  `--corpus-dir` and `--workspace-hostpath` whose basenames do not match, and no
  `--active-deadline-seconds`
- **When** the command runs
- **Then** it fails fast with a clear error before invoking `argo submit` — `--no-provision`
  skips `provision()`'s own basename-match guard, so auto-scale (which reads `--corpus-dir`'s
  manifest independently of `--workspace-hostpath`) must not silently compute a deadline from
  the wrong corpus's config count

#### Scenario: An explicit deadline never triggers the basename-consistency check

- **Given** `cluster/argo/scripts/submit_workflow.sh full --parallelism 1 --active-deadline-
  seconds 999999 --no-provision` with a `--corpus-dir` and `--workspace-hostpath` whose
  basenames do not match
- **When** the command runs
- **Then** the command succeeds with `activeDeadlineSeconds: 999999` — the basename-consistency
  check is scoped to the auto-scale trigger path only, and an explicit `--active-deadline-
  seconds` never enters that path

#### Scenario: An invalid `--parallelism` is rejected before auto-scale is ever attempted

- **Given** `cluster/argo/scripts/submit_workflow.sh full --parallelism 0` (or `-1` or `abc`),
  no `--active-deadline-seconds`, and a `--corpus-dir` whose manifest exists and is readable
- **When** the command runs
- **Then** it fails fast with a clear "positive integer" error message and no interpreter
  traceback appears in its output — `--parallelism` is validated before it is ever passed to the
  auto-scale computation, not after

#### Scenario: A degenerate config count does not crash the formula

- **Given** `cluster/argo/scripts/submit_workflow.sh full --parallelism 1 --no-provision` with a
  `--corpus-dir` whose `sweep_manifest.json` declares zero configs, and no
  `--active-deadline-seconds`
- **When** the command runs
- **Then** the computed `activeDeadlineSeconds` equals `14400` (just the 4-hour retry margin,
  `ceil(0 * 2.4 / 1 + 4) * 3600`) — the formula degrades gracefully rather than erroring or
  producing a nonsensical value

#### Scenario: A very large parallelism does not overflow or underflow the formula

- **Given** `cluster/argo/scripts/submit_workflow.sh full --parallelism 1000000 --no-provision`
  with a `--corpus-dir` whose `sweep_manifest.json` declares 3 configs, and no
  `--active-deadline-seconds`
- **When** the command runs
- **Then** the computed `activeDeadlineSeconds` equals `18000` (`ceil(3 * 2.4 / 1000000 + 4) *
  3600 = ceil(4.0000072) * 3600 = 5 * 3600` — the config-count term contributes only `0.0000072`,
  but `ceil` still rounds up past that nonzero remainder to `5`, not `4`) — the formula produces
  a sane, correctly-rounded floor rather than a nonsensical tiny, negative, or overflowed value

### Requirement: retryStrategy backoff can cover the full configured retry limit

`cluster/argo/workflow-templates/force-surrogate-single-config.yaml`'s `retryStrategy.backoff` SHALL
cap cumulative retry backoff (`maxDuration`) high enough that all `limit`-configured retries can
actually be attempted before Argo gives up, given the corpus's real per-attempt runtimes and
observed preemption frequency — not a value that exhausts itself partway through the configured
retry budget, as `maxDuration: "30m"` did for `duration: "2m"`/`factor: 2`.

`maxDuration` SHALL be documented and sized as **wall-clock measured from the first attempt's
start**, which includes each attempt's own runtime, not merely the sum of the backoff intervals. At a
per-attempt cost of hours, a value chosen against the backoff series alone silently permits far fewer
attempts than the configured `limit`.

`retryPolicy` SHALL be `"Always"`. `"OnFailure"` sets `retryOnError = false` and cannot cover a pod
deleted by preemption, which Argo surfaces as node phase `Error` with message `pod deleted`.
`"OnError"` is unsuitable in the opposite direction: it sets `retryOnFailed = false`, abandoning
application-level failures, and preemption is not classified consistently as `Error` across
platforms. Only `"Always"` covers both.

#### Scenario: The full retry sequence fits within maxDuration

- **Given** the `force-surrogate-single-config` WorkflowTemplate's `retryStrategy`
- **When** its `backoff` block is inspected
- **Then** `limit: 5`, `duration: "2m"`, `factor: 2` are unchanged, and `maxDuration` accommodates
  `limit + 1` attempts at the documented per-attempt cost plus the cumulative backoff sequence
  (`2m+4m+8m+16m+32m = 62m`), so a config that needs multiple preemption-driven retries is not cut
  off by `maxDuration` before its configured `limit` is exhausted

#### Scenario: A preempted pod is retried

- **Given** the committed single-config WorkflowTemplate
- **When** its `retryStrategy` is inspected
- **Then** `retryPolicy` is `"Always"`, so a pod deleted by preemption (node phase `Error`, message
  `pod deleted`) is retried rather than abandoned

### Requirement: Field-capture plotfile velocity verification (CC-F1)

The module SHALL provide a reusable, standalone check that a given AMReX plotfile's `x_velocity`
field is not silently zero before that plotfile is trusted as training data for any downstream
field-surrogate work. This guards against a known, previously-hit defect: with `ns.init_iter = 0`,
IAMReX computes the induced velocity field internally but never persists it to the plotfile — every
`x_velocity` value in an affected plotfile reads as exactly zero, with no other symptom. The check
is scoped to `x_velocity` specifically (the documented defect signature), not to every velocity
component being non-zero — a physically valid field can have a legitimately-zero component (e.g. a
purely 2D flow's out-of-plane velocity), and a check that rejected any zero component would produce
false positives on real, correct data. Independently, the module SHALL also reject a
NaN- or Inf-contaminated field — but this second check is scoped across ALL THREE velocity
components (`x_velocity`, `y_velocity`, `z_velocity`), not `x_velocity` alone: unlike zero, there is
no physically valid scenario where a converged solve legitimately produces NaN or Inf in any
velocity component, so the reasoning that narrows the zero-check to `x_velocity` does not extend to
NaN/Inf. The check SHALL be built on the existing
`mosquito_cfd.benchmarks.stress_integral.extract_eulerian_box` reader rather than a new plotfile
reader.

#### Scenario: A plotfile with a real, non-zero `x_velocity` field passes

- **Given** a plotfile whose velocity field was captured with `ns.init_iter = 2` (or otherwise
  contains genuinely non-zero `x_velocity` values) — including a plotfile with a legitimately-zero
  other component (e.g. `z_velocity = 0` for a 2D flow), which SHALL NOT cause a false rejection
- **When** the check is run against it
- **Then** it reports the field as valid (non-zero), without raising

#### Scenario: A plotfile with an all-zero `x_velocity` field is rejected

- **Given** a plotfile whose `x_velocity` field is entirely zero (the `ns.init_iter = 0` defect
  signature)
- **When** the check is run against it
- **Then** it raises a clear, actionable error naming the defect (not a generic assertion failure),
  so an operator sees immediately that the deck's `ns.init_iter` setting is the likely cause

#### Scenario: A NaN- or Inf-contaminated field is rejected regardless of which component carries it

- **Given** a plotfile whose `x_velocity`, `y_velocity`, or `z_velocity` field contains NaN or Inf
  in at least one cell — including the case where `x_velocity` itself is clean and genuinely
  non-zero but a different component is contaminated
- **When** the check is run against it
- **Then** it raises, naming the contamination (not the `ns.init_iter=0` defect, a different
  failure mode) — a corrupted/diverged field must never be reported as a passing result solely
  because `x_velocity` happens to look clean

#### Scenario: The check runs cluster-free in CI

- **Given** the committed synthetic AMReX plotfile fixture (already used by the existing
  `extract_eulerian_box` tests, per issue #33)
- **When** the check's own test suite runs
- **Then** it requires no live cluster, GPU, or real plotfile — only the committed fixture

### Requirement: Post-run acceptance gate blocks dataset construction on an unverified corpus

A corpus SHALL pass an acceptance gate **after** run metadata is generated and **before** the tidy
dataset is built, so a truncated, duplicated or unverified run can never reach a committed
`dataset.parquet`.

The gate SHALL fail if, for any configuration: the run's observed interior timesteps fell below the
deck's declared `ns.fixed_dt`; the force CSV's deduplicated row count does not equal the manifest's
`max_step`; or `time` is not strictly increasing.

The gate's physical check SHALL be a **normalized** cycle-symmetry ratio — the magnitude of the
settled-beat mean lab-frame `CF_x` divided by that configuration's settled-beat peak `|CF_x|` —
rather than an absolute mean. It is a backstop behind the timestep and row-count checks above, which
are the gate's primary defences against truncation. The absolute settled-beat mean is not zero on a
healthy corpus: it grows with pitch amplitude, so a tolerance on it confounds pitch amplitude with
truncation. Dividing by the configuration's settled-beat peak reduces that dependence; it does not
remove it. The tolerance and the healthy and materially-truncated magnitudes it separates are
recorded beside `SYMMETRY_RATIO_TOLERANCE` and in `add-fine-corpus-run-verification` design D6; this
requirement states none of them and claims no separation factor.

The gate SHALL additionally fail if a mandatory pre-flight check has **no recorded result** for the
corpus. An absent result SHALL be treated as a failure, not a warning, because an unrecorded check is
indistinguishable from one that was never run.

The gate SHALL recompute at least one of its quantities directly from the raw run output rather than
reading every value back from the metadata file it is gating, so an error in the metadata generator
cannot certify its own corpus.

The gate SHALL be runnable offline against committed artifacts plus the run's output, with no cluster
or Argo access.

#### Scenario: A CFL-limited config fails the gate

- **Given** a corpus in which one configuration's observed interior timesteps fell below its
  declared `ns.fixed_dt` (a CFL-limited run)
- **When** the acceptance gate runs
- **Then** it fails, naming that configuration and its observed minimum timestep

#### Scenario: A corpus with duplicate timesteps fails the gate

- **Given** a corpus whose force CSV deduplicated row count does not equal its manifest `max_step`
- **When** the acceptance gate runs
- **Then** it fails, naming the configuration and both counts

#### Scenario: A sufficiently truncated config fails the normalized symmetry check

- **Given** a configuration whose settled wingbeat is covered only in part (a run that stopped early, or a CFL-limited run whose steps covered less simulated time), enough that its settled-beat mean is no longer near zero relative to its peak
- **When** the acceptance gate runs
- **Then** its normalized cycle-symmetry ratio exceeds the stated tolerance and the gate fails
- **And** the symmetry check is not claimed to catch every truncation: a milder one can stay within the tolerance, and is caught (if at all) by the observed-timestep or row-count check, so a configuration within the symmetry tolerance whose observed timesteps fell below its declared `ns.fixed_dt` still fails the gate

#### Scenario: A missing mandatory-check result fails the gate

- **Given** a field-capture corpus whose provenance records no CC-F1 result
- **When** the acceptance gate runs
- **Then** it fails, stating that the required check has no recorded outcome

#### Scenario: A healthy corpus passes

- **Given** a corpus where every configuration held its declared timestep, has deduplicated
  `rows == max_step`, strictly increasing `time`, a normalized symmetry ratio within tolerance, and a
  recorded CC-F1 result
- **When** the acceptance gate runs
- **Then** it passes

#### Scenario: The gate does not certify itself from the metadata it is gating

- **Given** a corpus whose metadata JSON has been hand-edited to claim a passing row count
  (`timing.timesteps` set to the manifest's `max_step`) while the underlying raw force CSV
  actually has fewer distinct timesteps
- **When** the acceptance gate runs
- **Then** it fails, because it recomputes the row count from the raw force CSV (via the same
  `build_dataset` code path used to build the real dataset) rather than trusting the metadata's
  claim

**Note:** `interior_dt_below_nominal` itself is the one value the gate takes on trust from
`run_metadata_<config>.json` — it cannot be recomputed offline without the run's `run.log`
(not committed to the corpus). The normalized symmetry check (scenario "A sufficiently truncated config fails the normalized symmetry check") is the gate's
defense-in-depth against exactly this metadata-generation risk, not a re-derivation of the
timestep check itself (`add-fine-corpus-run-verification` design D6).

### Requirement: Mandatory pre-flight check results are recorded in corpus provenance

Every mandatory pre-flight or mid-sweep gate defined by the submission runbook SHALL persist its
outcome into the corpus's `sweep_provenance.json` under `cluster_run`, recording at minimum the check
name, the artifact it was run against, the observed value it gated on, and a pass/fail verdict.

The `cluster_run` block SHALL also record the submitted `parallelism` and the effective
`activeDeadlineSeconds`, so a deadline-related claim about a completed run is auditable from the
committed artifacts alone.

A mid-sweep gate evaluated against a partial corpus SHALL record that it was partial, and SHALL NOT
be treated as satisfying the post-run acceptance gate: mid-sweep, configurations that have not yet
finished legitimately report as incomplete, whereas post-run the same signal is a defect.

#### Scenario: CC-F1 is recorded with the value it observed

- **Given** a field-capture corpus whose CC-F1 plotfile-velocity check has been run
- **When** `sweep_provenance.json` is read
- **Then** `cluster_run` records the check name, the plotfile path, the observed `x_velocity` range,
  and a pass verdict

#### Scenario: Deadline provenance is recorded

- **Given** a completed cluster run
- **When** `cluster_run` is read
- **Then** it records the submitted `parallelism` and the effective `activeDeadlineSeconds`

#### Scenario: A partial mid-sweep result does not satisfy the post-run gate

- **Given** a `cluster_run` record whose only completion evidence is a mid-sweep partial check
- **When** the post-run acceptance gate runs
- **Then** it does not treat the partial record as a passing post-run result

### Requirement: Committed corpora are guarded by cluster-free reconciliation tests

Each committed corpus SHALL be guarded by tests that reconcile the committed artifacts against their
**manifest and physical invariants**, not merely against themselves, and that run offline with no
cluster, GPU or Argo access.

The guards SHALL be driven by an explicit registry of committed corpora rather than a directory glob,
so that a corpus which is expected to carry a `dataset.parquet` but does not is a loud failure rather
than a silently skipped test. A corpus that legitimately has no parquet yet SHALL be registered as
such, and the manifest- and deck-level guards SHALL still apply to it.

The guards SHALL assert, per registered corpus: the parquet's column set and order match the
documented schema; each configuration's row count equals its manifest `max_step`; `time` is strictly
increasing within each configuration; no NaN or Inf in any numeric column; the holdout set equals the
manifest's recorded holdout names; the units sidecar's keys match the parquet's measured columns;
each configuration's deck `max_step` equals its manifest `max_step`; and, for corpora that carry
per-config run metadata, that every parquet configuration has a corresponding metadata file.

The guards SHALL include at least one **physical** invariant that internal-consistency checks cannot
provide: the settled-wingbeat normalized cycle-symmetry ratio SHALL be within a stated tolerance,
with the tolerance recorded alongside the measured healthy maximum and materially-truncated minimum that bound
it.

#### Scenario: Row count is reconciled against the manifest, not the data

- **Given** a registered corpus
- **When** the guard runs
- **Then** each configuration's parquet row count is compared against that configuration's
  `max_step` read from `sweep_manifest.json`

#### Scenario: Deck and manifest max_step cannot silently diverge

- **Given** a registered corpus
- **When** the guard runs
- **Then** each configuration's generated deck `max_step` equals its manifest `max_step`

#### Scenario: A sufficiently truncated corpus is caught by the normalized symmetry invariant

- **Given** a corpus containing a configuration whose settled wingbeat is covered only in part, enough that its settled-beat mean `CF_x` is no longer near zero relative to its peak
- **When** the symmetry guard runs
- **Then** it fails, because that configuration's normalized cycle-symmetry ratio exceeds tolerance
- **And** a milder truncation that stays within the tolerance is not claimed to be caught by this guard; the row-count reconciliation against the manifest catches a run that stopped early, and the acceptance gate's timestep check catches a CFL-limited run (whose step count is complete)

#### Scenario: Units sidecar cannot silently drift from the parquet

- **Given** a registered corpus's parquet and its units sidecar
- **When** the guard runs
- **Then** the sidecar's key set equals the parquet's measured (non-categorical) column set

#### Scenario: No NaN or Inf in any numeric column

- **Given** a registered corpus's parquet
- **When** the guard runs
- **Then** no numeric column contains NaN or Inf

#### Scenario: Holdout set matches the manifest exactly

- **Given** a registered corpus's parquet and its `sweep_manifest.json`
- **When** the guard runs
- **Then** the parquet's `split == "holdout"` configuration names equal the manifest's recorded
  holdout names exactly

#### Scenario: The per-config-metadata guard is scoped to corpora that declare it

- **Given** the coarse corpus, which is registered `has_per_config_metadata: false` and carries only
  a dataset-build `run_metadata.json`, no per-config `run_metadata_<config>.json` files
- **When** the guard runs
- **Then** it does not fail on the coarse corpus's absence of per-config metadata files
- **And** it does fail on a corpus registered `has_per_config_metadata: true` that is missing one

#### Scenario: A corpus missing an expected parquet fails loudly

- **Given** a corpus registered as carrying a `dataset.parquet` whose parquet is absent
- **When** the guard runs
- **Then** it fails naming that corpus, rather than skipping

#### Scenario: Guards run without cluster access

- **Given** a checkout with no cluster credentials and no GPU
- **When** the guard tests run
- **Then** they execute and pass against the committed corpora, and the guard module imports no
  cluster, Argo or subprocess surface

### Requirement: Moment coefficients are referenced to the wing hinge

Extracted moment coefficients `CF_mx/CF_my/CF_mz` SHALL be taken about the **wing hinge**, not
about the immersed-boundary particle's own origin as written by IAMReX. Dataset extraction SHALL
apply the parallel-axis shift `M_hinge = M_origin + (r_origin − r_hinge) × F` before
normalization.

**BREAKING**: a corpus extracted before `fix-moment-reference-hinge` (#108) therefore carries different `CF_mx` and
`CF_mz` values; `CF_my` is unchanged wherever the origin-to-hinge offset is purely spanwise.

The reference point is defined canonically in `docs/coordinate-convention.md`
([Coordinate Convention](../coordinate-convention/spec.md)); this capability owns only the
extraction mechanism and SHALL cross-reference rather than restate the definition.

These are **lab-frame moment components taken about the hinge**. The shift relocates the
**origin** only; it does not rotate the axes. A body-frame (wing-frame) moment would additionally
require rotating by `R(t)ᵀ`, which is deferred and not currently tracked. Documentation SHALL NOT
claim the moments are in van Veen's wing frame.

The raw `Mx/My/Mz` columns SHALL retain the solver's as-written values about its own origin,
preserving the audit trail back to CFD output; only the derived `CF_m*` coefficients are referenced to the hinge (and carry the on-wing sign of
"Wing coefficients report the IB force and moment on the wing"; the shift itself is applied to the
solver's own on-fluid `M` and `F`, and the sign afterwards). The applied offset SHALL be recorded in the corpus's dataset-build
provenance so the correction is re-derivable from the committed parquet alone.

#### Scenario: Parallel-axis shift is applied at extraction

- **Given** a run whose CSV `X,Y,Z` columns are a constant `(4, 2, 4)` and whose deck declares `hinge = (4, 0.5, 4)`
- **When** the dataset is extracted
- **Then** the emitted `CF_mx/CF_my/CF_mz` correspond to moments about `(4, 0.5, 4)`, equal to the **negation** of the raw moments shifted by `(0, 1.5, 0) × F`, divided by `m_ref`
- **And** the emitted raw `Mx/My/Mz` columns are bitwise equal to the CSV's values

#### Scenario: A spanwise shift leaves the M_y component invariant

- **Given** a run whose origin-to-hinge offset is purely along the span axis `y`, with all-finite `Fx/Fy/Fz`
- **When** the parallel-axis shift is applied
- **Then** the resulting `CF_my` **compares equal** (`==`, accepting `-0.0 == 0.0`) to the unshifted `CF_my` for every row, because the y-term of `(0, a, 0) × F` is identically zero
- **And** `CF_mx` and `CF_mz` equal `−(Mx + a·Fz)/m_ref` and `−(Mz − a·Fx)/m_ref` exactly — this clause, **not** the `M_y` invariance, is what pins the cross-product **order**, since a reversed `F × d` would also leave the y-component zero
- **And** the y-term arises from evaluating the full three-component cross product, not from special-casing the `y` component

#### Scenario: A non-finite Fx or Fz breaks the M_y invariance

- **Given** a purely spanwise offset `(0, a, 0)` and a row whose `Fx` or `Fz` is NaN or infinite
- **When** the shift is applied
- **Then** that row's `CF_my` is NaN, because the zero-valued coefficient multiplies a non-finite force (`0.0 · NaN = NaN`), and the shift SHALL NOT special-case the term to preserve invariance
- **And** the invariance is conditional on `Fx` and `Fz` specifically, **not** on the forces generally: only those two enter `cross_y = d_z·F_x − d_x·F_z`, so a non-finite `F_y` leaves `CF_my` exactly invariant while contaminating `CF_mx` and `CF_mz`
- **And** no single non-finite force component contaminates all three outputs — each contaminates exactly two

#### Scenario: Committed corpora reconcile against their declared offset

- **Given** a committed `dataset.parquet` and, for each configuration, the origin-to-hinge offset `(0, a, 0)` derived from that configuration's **committed deck** (`particle_inputs.{x,y,z}` − `particle_inputs.hinge_{x,y,z}`) — **not** read back from the dataset-build provenance the same extraction wrote, which would make the check blind to a sign flip (an extractor computing `hinge − origin` records the negated offset and reconciles against it)
- **When** the derived coefficients are recomputed, **per configuration**, from the parquet's own raw `Fx..Mz` columns
- **Then** `CF_mx == −(Mx + a·Fz)/m_ref` and `CF_mz == −(Mz − a·Fx)/m_ref` to `rtol=1e-9`, and `CF_my == −My/m_ref`
- **And** `CF_mx` is **not** `allclose` to `−Mx/m_ref` (a dropped shift) nor to `+(Mx + a·Fz)/m_ref` (a dropped sign), so the check cannot be vacuously satisfied and either regression fails loudly

#### Scenario: Committed moments put the IB-part arm on the wing

- **Given** a committed `dataset.parquet` restricted to settled beats (`wingbeat ≥ 1`), and each configuration's hinge and tip taken from its deck and the wing's vertex file
- **When** the force-weighted spanwise arm is computed per row from the committed **coefficients** scaled back, `b = CF_mx·m_ref / (CF_z·f_ref)` — like-signed, so the sign cancels and a half-flip (only the force or only the moment coefficients negated) fails
- **Then** at least 90% of rows fall in `(0, tip − hinge]` (measured ~97% with the correct shift and under 1% with a sign-flipped **offset**)
- **And** the check is a **calibrated fraction**, not a bound on every row: `b` is a mixed-sign-weighted mean and omits the `−(z_i − z_h)·F_y` term, and `F`/`M` are the spread IB force and moment only, so `b` is the IB-part arm rather than the true centre of pressure

### Requirement: The moment origin offset is derived per configuration and validated

The origin-to-hinge offset SHALL be **derived per configuration** — `r_origin` from the run's own
`X,Y,Z` CSV columns (IAMReX writes `kernel.location` there, which is the origin its moments are
taken about) and `r_hinge` from the configuration's deck (`particle_inputs.hinge_{x,y,z}`) — and
SHALL NOT be hardcoded, so a deck whose particle origin and hinge differ from the committed
corpora is handled correctly rather than silently mis-shifted.

`X`, `Y` and `Z` SHALL become required IB-particle CSV columns. The deck SHALL be located via the
configuration's existing manifest `input_file` entry, resolved relative to the manifest's own
directory; the hinge SHALL be read with the existing ParmParse-aware deck reader rather than a
second parser.

#### Scenario: Offset is derived, not hardcoded

- **Given** a configuration whose particle origin and hinge differ by an offset other than `(0, 1.5, 0)` — for example a deck with `hinge_z` displaced as well
- **When** the dataset is extracted
- **Then** the shift applied is that configuration's own `r_origin − r_hinge`, not the value that happens to hold for the committed corpora

#### Scenario: The offset is derived independently for each configuration

- **Given** a two-configuration manifest whose decks declare **different** hinges, mapped to identical CSVs
- **When** the dataset is extracted
- **Then** the two configurations emit correspondingly different `CF_mx`, proving the offset is derived per configuration rather than derived once and reused

#### Scenario: A moving moment origin is rejected rather than shifted

- **Given** a run whose `X,Y,Z` columns are **not** constant across timesteps under exact equality (the immersed-boundary particle moved, so a single constant offset cannot describe the run)
- **When** the dataset is extracted
- **Then** extraction raises `ValueError` naming the configuration, rather than applying a constant shift that would be silently wrong for every row
- **And** any variation is rejected, however small — the guard is exact equality, not a tolerance

#### Scenario: A NaN moment origin is rejected

- **Given** a run whose `X,Y,Z` columns are NaN
- **When** the dataset is extracted
- **Then** extraction raises `ValueError` naming the configuration, rather than deriving a NaN offset that would silently NaN every moment coefficient

#### Scenario: A CSV lacking the origin columns is rejected

- **Given** an IB-particle CSV with no `X`, `Y` or `Z` column
- **When** the dataset is extracted
- **Then** it raises `ValueError` naming the configuration and the absent columns, via the existing required-column check

#### Scenario: A non-numeric or boolean CSV value is rejected by name

- **Given** an IB-particle CSV whose `iStep`, `time`, `X`, `Y`, `Z`, `Fx..Fz` or `Mx..Mz` column holds a non-numeric value, or is read as boolean
- **When** the dataset is extracted
- **Then** it raises `ValueError` naming the configuration and the column, instead of a bare conversion error with no context, and a boolean column is never silently read as `0.0`/`1.0`

#### Scenario: A header-only CSV contributes no rows without tripping the origin guard

- **Given** a configuration whose IB-particle CSV has the header but **zero** data rows
- **When** the dataset is extracted
- **Then** that configuration contributes zero rows without the constant-origin guard raising on the empty array

#### Scenario: A deck without a declared hinge is rejected

- **Given** a deck that declares no `particle_inputs.hinge_{x,y,z}`, or a non-finite hinge value
- **When** the dataset is extracted
- **Then** extraction raises `ValueError` naming **both** the configuration and the deck path, rather than falling back to the particle origin, which would silently reinstate mid-span moments

#### Scenario: A configuration with no locatable deck is rejected

- **Given** a manifest configuration with no `input_file` entry, or whose declared deck path does not exist on disk
- **When** the dataset is extracted
- **Then** it raises `ValueError` naming the configuration and the resolved path — never a bare `TypeError` from a missing argument, and never a silent emission of particle-origin moments

#### Scenario: A deck edited since its run is rejected

- **Given** a configuration whose per-configuration run metadata (the file named for it in an explicit `run_metadata_paths` mapping — which the acceptance gate passes, so both read the same files, and which `extract_forces.py --run-metadata-name` builds as `<input-dir>/<name>/<run-metadata-name>` — or else `run_metadata_<name>.json` beside the manifest) records a `deck_sha256`, and a working-tree deck whose sha256 differs
- **When** the dataset is extracted
- **Then** it raises `ValueError` naming the configuration, the deck path and both hashes, rather than shifting about a hinge the solver never used
- **And** where the run recorded no `deck_sha256` (no per-configuration metadata found), extraction proceeds and records the deck as **unverified** rather than claiming a verification that did not happen
- **And** a per-configuration metadata file that cannot be decoded or is not a JSON object raises `ValueError` naming the configuration and the file
- **And** with `extract_forces.py --run-metadata-name` given, verification is mandatory: every extracted configuration must be anchored, or extraction fails before writing anything, and a name that is not a bare file name (it contains a path separator or `..`, or is absolute) is rejected

#### Scenario: The acceptance gate reports extraction rejections instead of raising

- **Given** a corpus with a configuration that extraction rejects for a missing deck, absent `X,Y,Z` columns, or a moving moment origin
- **When** `run_acceptance_gate` is run on it
- **Then** it returns `GateResult(passed=False, failures)` whose failure names the configuration, rather than raising a traceback out of an enumerating gate
- **And** a malformed-file error (e.g. unparseable JSON) still raises, as before

### Requirement: Parallel-axis shift helper

The force-surrogate module SHALL expose a pure `shift_moment_reference` helper that applies a
parallel-axis shift to moment components given the corresponding forces and a displacement. It
SHALL be a pure array function (no I/O, no hardcoded geometry), so the reference-frame change is
unit-testable independently of extraction.

#### Scenario: Known-answer parallel-axis shift

- **Given** hand-computed moments `M`, forces `F` and a displacement `d` with a known analytic result
- **When** `shift_moment_reference` is called
- **Then** it returns `M + d × F` exactly, pinning both the cross-product order and the sign convention

#### Scenario: Degenerate shift inputs

- **Given** an empty moment/force array, mismatched `M`/`F` shapes, or a zero displacement
- **When** `shift_moment_reference` is called
- **Then** an empty input yields empty outputs without error; mismatched shapes raise `ValueError`; and a zero displacement leaves all-finite inputs comparing equal (`==`, accepting `-0.0 == 0.0`)
- **And** the shape check SHALL reject a mismatch **within** the moment triple or **within** the force triple, not merely between the two groups — an intra-group mismatch is the broadcasting hazard that would pair a force with the wrong moment row

#### Scenario: Non-finite moments propagate unmasked

- **Given** a moment component that is NaN or infinite, with finite forces and a finite offset
- **When** `shift_moment_reference` is called
- **Then** that component's output is non-finite — the helper SHALL NOT mask, zero or `nan_to_num` its inputs, so a corrupt upstream value stays visible rather than being silently repaired

#### Scenario: A malformed offset is rejected

- **Given** an `offset` that is not exactly three components — including a `(3,1)` or `(1,3)` array, a two- or four-element sequence, or a scalar — or one containing NaN or infinity
- **When** `shift_moment_reference` is called
- **Then** it raises `ValueError` naming the problem, rather than broadcasting a wrongly-shaped displacement or silently producing all-NaN moments
- **And** the check is on the **shape**, not merely the element count, so a `(3,1)` array is rejected rather than reshaped

### Requirement: Committed surrogate artifacts are tied to the dataset they were trained on

Training SHALL record, in the surrogate's `run_metadata.json`, the path and sha256 of the dataset
parquet it consumed (`inputs.file` / `inputs.hash`, via the existing `capture_run_metadata`
`inputs_file` channel), so that which corpus produced a committed `surrogate.pt` is auditable rather
than inferred.

A CI-runnable check SHALL reconcile each committed surrogate — the coarse `examples/prelim_sweep/` and the fine
`examples/prelim_sweep_fine/` — against its own corpus's committed dataset. Outside one pinned state the reconciliation is
unconditional: every `<target>_true` column of `holdout_predictions.parquet`, for all six targets,
equals the corresponding `dataset.parquet` column on `(config_name, time)`, the recorded `inputs.hash`
equals the sha256 of the committed `dataset.parquet`, and the committed phase-baseline skill
recomputes from the committed dataset.

The one pinned state is a surrogate trained before `fix-wing-force-sign-convention` (#109) negated the
coefficients, while its corpus README carries the staleness banner ("are stale against
`dataset.parquet`"). Then every `<target>_true` SHALL equal the **negated** dataset column (and SHALL
NOT be `allclose` to the dataset column, all-zero columns excepted and reported); `inputs.hash` SHALL
equal the pinned sha256 of that corpus's pre-change `dataset.parquet` and SHALL NOT equal the current
one; the phase-baseline skill SHALL recompute against the negated dataset; and the coarse
`seed_variation.json` `datasets.hinge_referenced.dataset_sha256` SHALL equal the same pinned
pre-change sha. The banner SHALL be present
exactly while this state holds, in both corpus READMEs, and SHALL tell a reader that the committed
surrogate predicts the force on the fluid, so its outputs must be negated. No other mismatch is
acceptable.

#### Scenario: Training metadata names the dataset

- **Given** a training run over a dataset parquet
- **When** `build_training_metadata` assembles the run's provenance
- **Then** the record's `inputs.file` names that parquet and `inputs.hash` is its sha256

#### Scenario: A surrogate trained on a different dataset fails CI

- **Given** a committed `holdout_predictions.parquet` whose `<target>_true` values for any of the six targets differ from the committed `dataset.parquet`, or a recorded `inputs.hash` that is not the committed parquet's sha256
- **When** the committed-artifact tests run
- **Then** they fail, naming the target or the hash mismatch

#### Scenario: A surrogate trained before the sign change is stale by exactly a sign flip

- **Given** a corpus whose README carries the staleness banner
- **When** the committed-artifact tests run
- **Then** every holdout `<target>_true` equals the negated dataset value for all six targets and the column is not `allclose` to the dataset value (all-zero columns excepted and reported), `inputs.hash` equals the pinned pre-change sha256, and the phase-baseline skill recomputes against the negated dataset
- **And** when the banner is absent the unconditional reconciliation applies, so the banner can be neither forgotten while stale nor left behind after the retrain

### Requirement: Phase-only baseline skill in metrics.json

The trainer SHALL report, per target, the surrogate's **skill over a phase-only baseline**,
`skill = 1 − SSE(surrogate) / SSE(phase-only baseline)` over the scored holdout rows, in a top-level
`metrics.json` block `phase_baseline_skill`, because pointwise R² alone is dominated by the wingbeat
waveform that a predictor knowing only the phase already captures (CC-4).

The phase-only baseline SHALL be built from the `split == "train"` configurations only (all of them,
independent of the seed's validation carve; never a holdout row) unless the caller passes an explicit
`reference_configs` list, in which case it SHALL be built from exactly those configurations, the
definition block SHALL record `reference_split: "explicit"`, and every listed configuration SHALL
exist in the frame and appear once (else `ValueError`). With no list the result and definition block SHALL be bitwise
identical to the behaviour before this option existed. Built on the converged beat
(`wingbeat ≥ CONVERGED_MIN_WINGBEAT`): each converged beat, sorted by phase, is periodically
interpolated (`period = 1`) to the query phases; a configuration's curve is the mean of its beats'
curves; the baseline is the **equal-weight** mean of the configuration curves. The block SHALL record
the baseline's definition (`kind`, `reference_split`, `reference_configs`, `weighting`,
`converged_min_wingbeat`) under `phase_baseline` and, per target, `skill`, `phase_baseline_rmse` and
`phase_baseline_r2`. Skill SHALL NOT be clipped; if the baseline's SSE is at or below the
scale-relative `_VARIANCE_EPS · Σ t²` floor, skill SHALL be the NaN sentinel serialized as `null`.
The computation SHALL be pure numpy/pandas (torch-free, CI tier) and SHALL reject malformed input
with `ValueError` rather than emit a NaN.

#### Scenario: Baseline is the equal-weight mean of periodic per-config interpolants

- **Given** two reference configurations sampling known periodic curves at different rates (one with three times the rows of the other), with rows supplied out of phase order
- **When** the baseline is evaluated at query phases including one between a configuration's last sample and phase 1
- **Then** it equals the unweighted mean of the two configurations' periodic linear interpolants at each query phase (known answer), including the wrapped query, so the denser configuration does not dominate and row order does not matter

#### Scenario: Beats are averaged within a configuration and the startup beat is excluded

- **Given** a reference configuration with two converged beats and a startup beat (`wingbeat < CONVERGED_MIN_WINGBEAT`), and a second configuration with one converged beat
- **When** the baseline is built
- **Then** the first configuration contributes the mean of its two converged beats' curves, counted once against the second configuration, and the startup rows have no effect

#### Scenario: Holdout rows never enter the baseline

- **Given** a dataset whose holdout configurations carry extreme coefficients
- **When** the baseline is built
- **Then** it is bitwise identical to the baseline built with the holdout rows removed, and `reference_configs` lists exactly the sorted `split == "train"` configurations

#### Scenario: An explicit reference list overrides the split column

- **Given** a dataset and an explicit `reference_configs` list that includes one `split == "holdout"` configuration and omits two `split == "train"` ones
- **When** the baseline is built with that list
- **Then** it equals the equal-weight mean over exactly the listed configurations, the definition records `reference_split: "explicit"` and the sorted list, the call without a list is unchanged bitwise (compared against a frozen copy of the pre-change output on a toy frame), and a list naming a configuration absent from the frame, naming one twice, or an empty list, raises `ValueError`

#### Scenario: Skill known answers, sentinel and degenerate input

- **Given** true values, a phase-only baseline prediction and a surrogate prediction
- **When** skill is computed
- **Then** a surrogate equal to the truth scores 1, a surrogate equal to the baseline scores 0, a surrogate with twice the baseline's squared error scores −1 (unclipped), a baseline equal to the truth yields the `null` sentinel, and zero rows or mismatched array shapes raise `ValueError`

#### Scenario: Malformed reference or query data is rejected

- **Given** a reference set with no configurations, a beat with fewer than 2 rows, a duplicate phase within a beat, a non-finite value, or a reference or query phase that is non-finite or outside `[0, 1)`
- **When** the baseline is built
- **Then** it raises `ValueError` naming the problem rather than returning an interpolant

### Requirement: Multi-seed sweep reported by the trainer

The trainer SHALL accept a **primary seed** and zero or more **sweep seeds** (library default: none;
the training driver's default: the four seeds after the primary, 1235–1238 after primary 1234).
Seeds SHALL be validated before the dataset is read or the output directory is created. The
phase-only baseline SHALL be built before any seed trains. Provenance SHALL be captured before any
artifact is written.
The primary seed SHALL be trained first; only its checkpoint, holdout predictions and inference
timing SHALL be written; sweep seeds SHALL contribute metrics only. All four artifacts SHALL be
written only after every seed has finished, so a failure in any seed writes nothing. `metrics.json`
SHALL carry a top-level `seed_sweep` block with `primary_seed`, `seeds` (primary first), one `runs`
entry per seed (its `val_configs` and, per target, `skill`, `r2`, `rmse` and `config_mean_r2`), and a
per-target `range` holding the NaN-aware `min`/`max` of each of those statistics over **all** seeds,
computed by the trainer so the figure only reads it. The training `run_metadata.json` SHALL record
the seeds as `{"global": <primary>, "sweep": [<sweep seeds>]}`, with `sweep` an empty list when
there are none.

#### Scenario: Sweep seeds do not change the primary seed's outputs (torch tier)

- **Given** the `train` group installed, on each available torch device (CPU, and CUDA when present)
- **When** the trainer runs once with only the primary seed and once with the same primary seed plus sweep seeds
- **Then** the holdout predictions, the checkpoint tensors, and every `metrics.json` value except the wall-clock `inference` timings and the `seed_sweep` block are identical between the two runs, and the sweep run's `seed_sweep.runs[0]` equals the no-sweep run's `seed_sweep.runs[0]`

#### Scenario: A sweep seed in-process equals the same seed run alone (torch tier)

- **Given** the `train` group installed, on each available torch device
- **When** seed `b` is trained as the primary seed of its own run, and separately as a sweep seed after primary `a`
- **Then** each statistic of the sweep run's `runs` entry for `b` equals the corresponding value of the standalone run exactly

#### Scenario: The primary seed is trained before any sweep seed

- **Given** the per-seed fit replaced by a recorder (torch-free)
- **When** the trainer runs with sweep seeds
- **Then** the recorded order is the primary seed followed by the sweep seeds in the given order

#### Scenario: A failing sweep seed writes nothing

- **Given** a run whose second seed raises during training
- **When** the trainer runs into an empty output directory
- **Then** the error propagates and none of the four artifacts exists in the output directory

#### Scenario: Seed-sweep summary is computed from the per-seed runs

- **Given** per-seed metrics for several seeds, one of which carries a `null` statistic
- **When** the `seed_sweep` block is assembled
- **Then** each `range` entry is the min/max over the non-null values of all seeds including the primary, an all-`null` statistic has a `null` range, a single seed has `min == max`, and `seeds` lists the primary seed first

#### Scenario: Duplicate or negative seeds are rejected before anything is read or written

- **Given** a sweep seed equal to the primary seed, a repeated sweep seed, or a negative seed
- **When** the trainer is invoked
- **Then** it raises `ValueError` without reading the dataset or creating any file in the output directory

#### Scenario: A malformed phase-only baseline fails before any seed trains

- **Given** a dataset whose training configurations hold a duplicate phase within a converged beat
- **When** the trainer is invoked
- **Then** it raises `ValueError` naming the duplicate phase before the per-seed fit runs for any seed

#### Scenario: The driver's default sweep follows the primary seed

- **Given** the training driver invoked without `--sweep-seeds`
- **When** the primary seed is `s`
- **Then** the sweep seeds are `s+1` to `s+4`, and `--sweep-seeds` given with no values means none

#### Scenario: The committed sweep is internally consistent with the committed surrogate

- **Given** the committed coarse `metrics.json`, `run_metadata.json`, `holdout_predictions.parquet` and `dataset.parquet`
- **When** the committed-artifact tests run
- **Then** `seed_sweep.seeds` is the primary seed followed by the run_metadata's sweep seeds, each statistic of the primary run entry equals the corresponding top-level value (`per_target`, `config_resolved`, `phase_baseline_skill`), each run's `val_configs` equals the split recomputed from the dataset for that seed, and `phase_baseline_skill` recomputed from the committed dataset and predictions equals the committed values

### Requirement: Fine-corpus surrogate and evidence figure are committed with a reproducibility gate

The fine corpus `examples/prelim_sweep_fine/` SHALL carry a trained force surrogate in
`surrogate/` (`surrogate.pt`, `holdout_predictions.parquet`, `metrics.json`, `run_metadata.json`)
and an evidence figure in `figures/` (`evidence_figure.png`, `evidence_figure_metrics.json`,
`run_metadata.json`), mirroring the coarse corpus's layout. The surrogate was trained by the
trainer as it stood before `add-surrogate-comparison-bench` (that change adds options whose defaults
leave the trainer's output unchanged), with the coarse run's hyperparameters and
seeds (2000 epochs, primary seed 1234, sweep seeds 1235–1238, 3 validation configurations),
differing only in the dataset, the output directory and the container digest, which SHALL be the
fine corpus's own (`examples/prelim_sweep_fine/run_metadata.json` `docker_image`, the image that
produced the data, as for the coarse surrogate). The figure SHALL be generated with the `fine` grid
profile.

Before any fine binary is committed, the full 5-seed training SHALL be run twice from the same
clean, committed tree into two scratch directories outside the repository, and SHALL pass this
gate: `surrogate.pt` and `holdout_predictions.parquet` byte-identical; `metrics.json` equal as
parsed JSON apart from the wall-clock fields of the top-level `inference` block (its `basis` SHALL
also be equal); `run_metadata.json` equal apart from `run_id`; and both records naming the same
40-hex commit with `dirty: false`. A failure SHALL halt the change for a decision; the gate SHALL
NOT be loosened to pass. Passing it is an observed outcome for this run on this host, **not** a
bitwise-reproducibility claim: `reproducibility.bitwise` stays `cpu_only` and the "Training
reproducibility and provenance" requirement is unchanged. The same gate SHALL apply to the fine
corpus's alternative `surrogate_h3/` model.

#### Scenario: The fine surrogate is the committed fine dataset's, trained with the coarse run's settings

- **Given** the committed `examples/prelim_sweep_fine/surrogate/` artifacts, `dataset.parquet` and `run_metadata.json`
- **When** the committed-artifact tests run
- **Then** every holdout `<target>_true` equals the fine dataset on `(config_name, time)` for all six targets, `inputs.hash` is the fine dataset's sha256, the surrogate's `docker_image` equals the fine corpus's, `seed_sweep.seeds == [1234, 1235, 1236, 1237, 1238]`, the recorded epochs are 2000, each run has 3 `val_configs` equal to the split recomputed from the fine dataset, `reproducibility.bitwise == "cpu_only"`, and `phase_baseline_skill` recomputes from the committed predictions and fine dataset

- **And** in the pinned stale-by-sign state of "Committed surrogate artifacts are tied to the dataset they were trained on", only the `<target>_true`, `inputs.hash` and `phase_baseline_skill` clauses above are replaced by that requirement's stale-by-sign clauses; every other clause still holds

#### Scenario: The fine figure is tied to the fine surrogate and regenerates from it

- **Given** the committed fine figure artifacts and the committed fine surrogate outputs
- **When** the committed-artifact tests run
- **Then** the figure's `run_metadata.json` hashes the fine `holdout_predictions.parquet` and `metrics.json` and records `grid == "fine"`, and regenerating the sidecar from the committed fine predictions and metrics with the `fine` profile and the recomputed fine CFD cost reproduces the committed `evidence_figure_metrics.json` (exact for copied values, relative 1e-12 for the two computed quasi-steady RMS values)

#### Scenario: Reruns that differ halt the change

- **Given** two full fine training runs from the same commit whose `surrogate.pt` or `holdout_predictions.parquet` bytes differ, whose `metrics.json` differ outside the `inference` wall-clock fields, whose `run_metadata.json` differ outside `run_id`, or either of which records `dirty: true`
- **When** the gate is evaluated
- **Then** no fine artifact is committed and the change stops for a decision with the user

### Requirement: Fine-grid CFD cost is derived from committed run metadata

A torch-free helper `median_cfd_seconds_per_step(paths)` SHALL reduce per-configuration run metadata
files to the median of `timing.wall_time_s / timing.timesteps`, returning that median with the
configuration count, the single GPU model, and the minimum and maximum. The cost is per timestep, not
per wingbeat: the speedup divides by the cost per row, each row is one timestep, and a wingbeat takes
`1/(f*·dt)` steps, so per-wingbeat time scales with the frequency by construction. It SHALL raise `ValueError`, naming the offending file,
for an empty input, a missing `config` or `gpu_model`, a `wall_time_s` that is missing, `null`,
boolean, a string, non-finite or non-positive, a `timesteps` that is not a positive integer, a
duplicate configuration, or more than one GPU model. A script SHALL print the median for a metadata
directory (reading only `run_metadata_<config>.json`, ignoring a corpus-level `run_metadata.json`) in
a form that `float()` reads back exactly.

The fine evidence figure SHALL take that median over the 27 committed fine
`run_metadata_<config>.json` files as its CFD cost per step, so the speedup's per-row CFD cost is the
per-step cost; the sidecar's `speedup.cfd_seconds_per_wingbeat` SHALL be that cost times the
representative configuration's `rows_per_wingbeat`, and the figure's `run_metadata.json` SHALL record
the per-step cost as `cfd_seconds_per_step`. CI tests SHALL recompute the median and compare it
exactly with both. The fine README's Speedup section SHALL state the fine cost per step, its range
over the 27 runs (from the helper's `min`/`max`), that it is a median, and that the wall time
includes plotfile output and solver start-up, and the README SHALL disclose that the coarse and
fine denominators are not like-for-like: the coarse 144 s per wingbeat is 2.4 min, the rounded wall
time (146 s) of a single A40 run of the 70° validation deck (`examples/flapping_wing/RESULTS.md`,
Performance), while the fine value is the median per-step time over the sweep's own runs; both
include plotfile output and solver start-up. The README SHALL NOT state a ratio between the two
denominators.

#### Scenario: Known-answer median per step

- **Given** metadata files with (wall time, timesteps) of (300, 200), (400, 200), (1000, 200) on one GPU model
- **When** the helper runs
- **Then** it returns `seconds_per_step == 2.0`, `n_configs == 3`, `min == 1.5`, `max == 5.0`, independent of input order, and an even count returns the mean of the middle two

#### Scenario: The per-step cost does not depend on the step count

- **Given** two configurations with the same per-step rate but 4706 and 3478 timesteps (f* 0.85 and 1.15)
- **When** the helper runs
- **Then** both give the same per-step cost, so `min == max`

#### Scenario: Malformed or empty metadata is rejected

- **Given** no files, or a file with a missing `config` or `gpu_model`, a `wall_time_s` that is missing, `null`, boolean, a string, zero, negative, NaN or infinite, a `timesteps` that is missing, `null`, boolean, a string, zero, negative or fractional, a duplicated configuration, or a second GPU model
- **When** the helper runs
- **Then** it raises `ValueError` naming the file (or, for no files, saying none were given)

#### Scenario: The script reads only per-configuration files

- **Given** a directory holding per-configuration `run_metadata_<config>.json` files and a corpus-level `run_metadata.json`
- **When** the script runs
- **Then** its printed value, parsed with `float()`, equals the helper's median over the per-configuration files only

#### Scenario: The committed fine denominator is the recomputed median

- **Given** the committed fine run metadata, the committed fine `evidence_figure_metrics.json` and the fine figure's `run_metadata.json`
- **When** the committed-artifact tests run
- **Then** `median_cfd_seconds_per_step` over the 27 files reports 27 configurations on the A40, `speedup.cfd_seconds_per_wingbeat` equals that median times `speedup.rows_per_wingbeat` exactly, and the figure's `cfd_seconds_per_step` equals the median exactly

### Requirement: Fine README compares coarse and fine skill under a pre-registered overlap rule

The fine README (`examples/prelim_sweep_fine/README.md`) SHALL replace its "Not yet built" statement
with: a one-line definition of skill over the phase-only baseline and a skill table in the coarse
README's format, equal to the fine `metrics.json`; a table of the configuration-resolved (cycle-mean)
R² range over the five seeds, read from `seed_sweep.range.<c>.config_mean_r2`; a coarse-vs-fine table
giving, per target, each corpus's five-seed skill range read from its committed `metrics.json` and
whether the two ranges overlap; the quasi-steady reference's fine-grid ratio and why it is not a
baseline, and the CF_mx/CF_mz panel exclusion with their skill; and the validation status of the fine
CFD — grid convergence checked only at the 70° validation stroke (outside this sweep's 35–55°), on peak
body-frame force components, with the GCI values (written as in the source, "3.7 %" `CF_normal`, "27.6 %" `CF_chord`) and the
quasi-steady-model comparison (per component) cited to `examples/flapping_wing/RESULTS.md`, and no
comparison with measured forces.

Overlap SHALL be computed on the raw `metrics.json` values, with touching ranges counting as
overlapping; a `null` range SHALL make the cell `n/a`. Under the rule stated here, a target whose
ranges overlap SHALL be described, if at all, only as "no shift detected"; only a target whose ranges
are disjoint MAY be described, in the form "`CF_c` … higher on fine across 5 seeds" or "… lower on fine
across 5 seeds". The README SHALL state that each grid is scored against its own corpus's phase-only
baseline, so a difference reflects the data as well as the surrogate, and SHALL NOT attribute a
difference to grid resolution alone. No skill, pointwise R² or cycle-mean R² value SHALL appear as
`CF_c ≈v` / `CF_c = v` prose. Every table SHALL be guarded by a CI test against the committed JSON.

#### Scenario: The comparison table is the two metrics files

- **Given** the committed coarse and fine `metrics.json` and the fine README
- **When** the README tests run
- **Then** each comparison row's two ranges equal the corpora's `seed_sweep.range.<c>.skill` at 3 dp, and the overlap cell equals `yes` exactly when `max(lo_coarse, lo_fine) <= min(hi_coarse, hi_fine)` on the raw values, and `n/a` when either range is `null` (a `null` range cell itself renders `n/a`)

#### Scenario: The cycle-mean and skill tables are the fine metrics file

- **Given** the committed fine `metrics.json` and the fine README
- **When** the README tests run
- **Then** each skill-table row equals the fine `phase_baseline_skill` and `seed_sweep.range.<c>.skill` (3 dp) and each cycle-mean row equals `seed_sweep.range.<c>.config_mean_r2` (2 dp), for all six targets

#### Scenario: Only disjoint ranges are described as a difference

- **Given** the fine README's coarse-vs-fine section
- **When** its prose is checked
- **Then** every "higher on fine" / "lower on fine" sentence has the stated form, appears only in that section, names exactly the targets whose overlap cell is `no`, and states the direction the ranges show; and the section contains no other comparative wording ("shift" other than "no shift detected", "improve", "better", "worse", "increase", "decrease", "drop", "greater", "less", "exceed", "outperform", "rise", "fall", "gain")

#### Scenario: The fine README states what "not validated" means

- **Given** the fine README
- **When** its disclosures are checked
- **Then** it says the figure shows agreement with CFD, not with experiment; that grid convergence was checked only at one wing motion outside this sweep; gives "3.7 %" and "27.6 %" citing `examples/flapping_wing/RESULTS.md`; discloses what the CFD wall-time denominators contain, citing `docs/force_surrogate/fine-grid-pilot-report.md` for the force-only rate; gives the CF_mx/CF_mz skill; and describes moments as lab-frame components about the hinge with the wing-frame conversion not currently tracked

#### Scenario: The fine README discloses the quasi-steady reference

- **Given** the fine README and the committed fine `evidence_figure_metrics.json`
- **When** its quasi-steady disclosures are checked
- **Then** it states the fine-grid RMS ratio equal to the sidecar's `overshoot_factor` at the caption's precision, and that the model is uncalibrated and translational-only, omits rotational/added-mass/LEV lift, assumes symmetric-rotation, is a stroke-plane-normal force compared with the lab-z CFD component, and is not overlaid on the figure; with the ratio and the model description inside its Quasi-steady reference section; and its Speedup section states the fine CFD cost as "<x.xx> s per step", where x.xx is the sidecar's `cfd_seconds_per_wingbeat / rows_per_wingbeat` at 2 dp, the per-step range over the runs, that it is a median, and that it includes plotfile output and solver start-up, with no ratio between the coarse and fine denominators anywhere in the README

### Requirement: Wing coefficients report the IB force and moment on the wing

The force and moment coefficients `CF_x/CF_y/CF_z/CF_mx/CF_my/CF_mz` SHALL be the immersed-boundary
(IB) force and moment **on the wing**: the Newton's-third-law reaction to IAMReX's
`kernel.ib_force` / `kernel.ib_moment` (the IB-particle CSV's `Fx..Mz`), which act **on the fluid**
(issue #109). No corpus coefficient includes the internal-fluid momentum term `ρ_f·SumU`, which the
solver's free-body 6-DOF balance would add. That balance runs only for freely moving bodies, never for
the prescribed-motion wing. For the zero-thickness vertex-file wing, the term is the momentum change of
fluid within about one grid cell of the sheet, so it depends on the grid. Its physical status is an
open follow-up question, not settled here.

Extraction SHALL shift the solver's moments to the hinge with the solver's own forces, exactly as
"Moment coefficients are referenced to the wing hinge" specifies. It SHALL then negate force and
shifted moment through the single-source helper `force_on_wing` in `force_surrogate/normalization.py`,
and only then normalize. Within the wing paths, no other site SHALL apply the sign. The wing paths
are dataset extraction, `benchmarks/flapping_wing.py`, and the figure functions `plot_f1_forces` and
`fig_v1_three_convention`, which compute coefficients directly. The raw `Fx..Mz` columns SHALL keep the solver's as-written values.

The convention SHALL be pinned by a **physics** regression guard, not only by an algebraic one.

- For a rigid wing rotating about a fixed hinge, `M_hinge · Ω = Σ F_i · U_wing(x_i)` is the power the IB
  forcing delivers to the fluid.
- With the diffused-IB forcing `F_i = (U_wing − u*)/dt · dv`, this power is the work done on the fluid
  plus a non-negative slip term.
- So the cumulative work from rest, `W(t) = ∫₀ᵗ M_hinge · Ω dt`, should not go negative. This rests on a
  stated physical assumption, not a theorem: the energy convected out through the open boundaries must
  not exceed what the wing put in. The guard is therefore an empirical check with measured margins.

`Ω` SHALL come from a canonical analytic `wing_kinematics.angular_velocity`, verified against a finite
difference of `rotation_matrix`.

#### Scenario: The sign is applied once, after the hinge shift, through the helper

- **Given** solver forces `F` and moments `M` about the particle origin, and an origin-to-hinge offset `d`
- **When** a configuration is extracted
- **Then** the emitted coefficients equal `force_on_wing(F)/f_ref` and `force_on_wing(M + d × F)/m_ref`, i.e. `−F/f_ref` and `−(M + d × F)/m_ref`
- **And** `force_on_wing` returns the elementwise negation of every array it is given (dtype and shape preserved; `−0.0`, NaN and infinity propagate; empty in, empty out)
- **And** `force_on_wing` is replaced at each use site by an identity spy. With the spy in place:
  - `build_dataset` emits exactly `+F/f_ref` and `+(M + d × F)/m_ref`;
  - every series that is the IB force itself equals the pre-change on-fluid series bitwise, times `ρ_f` where the function takes a density, over the `f_ref` built at that density. These are `cf_*_ib` (`ρ_f·ib_spied/f_ref`), the body-frame `CF_chord`/`CF_normal`, the T4 CFD series, `peak_cf_*_ib` (the peak of `|CF(ρ_f·ib_spied)|`), and the coefficients plotted by `plot_f1_forces` and `fig_v1_three_convention`;
  - every composite equals its formula evaluated on the spied output: `cf_hydro == cf_added + cf_ib`, and `peak_cf_*_6dof` is the peak of `|CF(ρ_f·SumU + ρ_f·ib_spied)|`.
- **And** across all calls, the multiset of arrays passed to the spy equals the expected set of force (and moment) arrays, each passed exactly once (identity-compared, not counted per call). So no wing-path function applies the sign by other means.

#### Scenario: Raw columns satisfy the on-fluid work inequality

- **Given** these runs:
  - all 54 configurations of both committed corpora, with raw moments shifted to each committed deck's hinge;
  - `forces_t2a_newconv.csv`, `forces_medium.csv` and `forces_fine.csv`. Each is mapped to its deck by sha256: the deck's sha equals the `inputs.hash` recorded in `run_metadata_t2a.json`, `run_metadata_t3b.json` and `run_metadata_t3c.json` respectively, and the deck's hinge equals the literal `(4.0, 0.5, 4.0)`. The CSV's `X,Y,Z` matching the deck's `particle_inputs.{x,y,z}` is kept only as a sanity check; it cannot distinguish the decks, which all share `(4, 2, 4)`.
  - Duplicate `iStep` rows are kept last, as the extractor does.
- **When** `W(t) = ∫₀ᵗ M_hinge · Ω dt` is integrated (trapezoidal) from the first row
- **Then** `W(t) ≥ 0` at every row, with no tolerance, in every run
- **And** `W(t) > 0` at every row after the first, so the opposite sign would fail every run (measured margin `min W[1:] / max|W| = 0.0059`)
- **And** with `W₀` the value at the first row after the impulsive-start transient (`t ≥ 0.005`, per the comment on `STEADY_WINDOW_T0`), the increment `W(t) − W₀ ≥ 0` for every later row, so the verdict does not rest on the transient alone. Increments over arbitrary later windows are not asserted: the power dips below zero within a beat.
- **And** the check covers exactly 57 runs, each starting at `t = 0` (from rest) with strictly increasing time and a late window (`t ≥ 0.005`) of at least 0.9 wingbeats. A NaN anywhere in `W`, a zero-row run or a too-short run fails rather than passing.

#### Scenario: Raw force and moment share one convention

- **Given** the same 57 runs
- **When** the solver's **unshifted** (origin-referenced) moments are compared with its forces
- **Then** `corr(Mz, −Fx) > 0` and `corr(Mx, +Fz) > 0` in every run (measured minima +0.870 and +0.740)
- **And** a copy with only `Mx..Mz` negated, or only `Fx..Fz` negated, fails this check

#### Scenario: Coefficients satisfy the on-wing inequalities

- **Given** the 54 configurations of both committed corpora (the validation CSVs carry no committed moment coefficients)
- **When** `W_wing(t) = ∫₀ᵗ CF_m · Ω dt` is integrated and `CF_mz` is compared with `CF_x`
- **Then** `W_wing(t) ≤ 0` at every row and its late increment is `≤ 0`, so the fluid does net negative work on the wing
- **And** `corr(CF_mz, −CF_x) > 0` in every configuration, so a half-flip inside extraction (only the force or only the moment coefficients negated) fails
- **And** the sign predicates signal failure with a dedicated `CoefficientsOnFluid` error, so a corpus carrying on-fluid coefficients fails with exactly that error. The non-vacuity checks use plain assertions: every `CF_*` is finite and equals `|F|/f_ref` or `|M_hinge|/m_ref` in magnitude, so zeroed, NaN or rescaled coefficients fail even under the xfail.

### Requirement: Sign re-extraction and retrain pass pre-registered gates

The re-extraction that applies the sign SHALL be verified against the pre-change corpus by a
purpose-specific operator script, `scripts/verify_force_sign_reextraction.py --baseline-ref <ref>`,
where the ref is the PR branch's merge-base with `origin/main`, recorded in the PR. The retrain of
both surrogates SHALL pass a gate fixed before any GPU run. A gate failure SHALL halt the change for a
decision; no criterion SHALL be loosened to pass.

Retraining on negated targets is not seed-for-seed equivalent to the previous training. It equals
training on the original targets with the output layer's initial weights and bias negated. The gate
therefore:
- compares seed **ranges**, never single-seed metrics;
- does not gate config-resolved R², which is strongly seed-dependent;
- commits the pre-registered intervals and invariants as test literals before the GPU run, so the gate
  survives a depth-1 CI checkout.

Those tests SHALL name this change in their docstrings and MAY be retired by a later change's OpenSpec
proposal.

#### Scenario: Re-extraction changes only the sign of the coefficients

- **Given** a re-extracted corpus and the same corpus at the baseline ref
- **When** the verifier compares them
- **Then** the schema, the row order and every non-`CF_*` column are value-identical, and every `CF_*` column equals the negated baseline exactly, with identical NaN positions
- **And** the corpus `run_metadata.json` differs from the baseline only as follows:
  - `run_id`, `timestamp` and `git` may differ;
  - `hardware` is reported but not compared;
  - exactly one key is added, `force_sign_convention`, with its pinned value;
  - every other key is identical, including `inputs` (`file` and `hash`), `extraction_inputs` (every `csv_sha256`, `input_dir`), `moment_reference`, `docker_image` and `dropped_configs`;
  - `git.dirty` is `false`.
- **And** the sha256 of the baseline parquet equals the committed surrogate's `inputs.hash` and the pinned pre-change literal, so the parquet the verifier negated is exactly the one the stale surrogate was trained on
- **And** each of the following fails the verifier:
  - a changed raw or non-CF column, or a reordered row;
  - a missing, unflipped or off-by-one-ULP coefficient column, or a moved NaN;
  - a changed `csv_sha256`, `input_dir`, `inputs.hash`, `docker_image`, `moment_reference` offset or `dropped_configs`;
  - a wrong `force_sign_convention` value, a removed key, or a second added key;
  - `dirty: true`;
  - a baseline parquet whose sha256 does not match the surrogate's `inputs.hash`.
- **And** a changed `hardware` block is reported and does not fail it

#### Scenario: The trainer is sign-equivariant up to the output-layer initialization

- **Given** a small model and data on the CPU device, in the GPU-marked test tier (the trainer's dependencies are not installed in CI)
- **When** the trainer's own per-seed path (standardizer, training with a validation set, prediction, inverse transform) runs twice: once on `y`, and once on `−y` with only the final linear layer's initial weights and bias negated
- **Then** the second run's predictions satisfy `array_equal(p_neg, −p)`
- **And** each of these fails the check: an output activation appended to the model; the weights negated but not the bias; an asymmetric loss

#### Scenario: Retrained surrogates reproduce and stay within the prior seed ranges

- **Given** the 5-seed retrain of each corpus, run twice in separate processes from one clean committed tree into scratch directories outside the repository. `git status --porcelain` is empty in the training environment, and `git rev-parse HEAD` equals the recorded commit.
- **When** the gate is evaluated
- **Then** across the two runs:
  - `surrogate.pt` and `holdout_predictions.parquet` are byte-identical;
  - `metrics.json` is equal outside the `inference` wall-clock fields;
  - `run_metadata.json` is equal outside `run_id`;
  - both records name one 40-hex commit and `dirty: false`.
- **And** for each corpus and each of the six targets, the new `seed_sweep.range.<target>.skill` interval intersects the pre-change interval committed as a test literal
- **And** the same CI test asserts that the committed surrogate's `inputs.hash` equals the sha256 of the committed `dataset.parquet` and differs from the pinned pre-change sha. So it cannot pass on the pre-change surrogate comparing its intervals with themselves.

#### Scenario: Sign-invariant figure quantities are unchanged and the lift reference now agrees in sign

- **Given** the regenerated evidence-figure sidecars
- **When** they are compared with the pre-change values committed as test literals
- **Then** `overshoot_factor` is exactly equal: 1.3435407346470738 (coarse) and 1.4074274138248275 (fine)
- **And** `baseline_rmse_cf_z` equals its recomputation from the new committed predictions to relative `1e-12`, and `round(baseline_rmse_cf_z, 4)` equals 0.5175 (coarse) and 0.4782 (fine)

### Requirement: Sweep-manifest reading lives in a shared standard-library-only module

The sweep-manifest reader SHALL be defined in `mosquito_cfd._manifest`, a module that imports only
the standard library and `mosquito_cfd._json_loader`, which itself imports only the standard
library (see "Force-surrogate JSON files load through one labelled loader"). It SHALL load the
file through `mosquito_cfd._json_loader.load_json_clear_error` with the label `sweep manifest` and
`require_object=False`, keeping its own non-object check and message.
`mosquito_cfd.force_surrogate.dataset` SHALL re-export `load_manifest_configs` as the **same
object** (`is`), and so does `mosquito_cfd.force_surrogate`, which re-exports it from `dataset`.
Every existing importer therefore keeps working unchanged.

Behavior SHALL be unchanged for every manifest the previous reader accepted. A missing file SHALL
still raise `FileNotFoundError`. Error messages SHALL be unchanged for every manifest that meets all
of the following:

- its top level is a JSON object;
- it is valid UTF-8;
- the JSON parser accepts it;
- the previous reader rejected it.

The cases outside that boundary SHALL each raise `ValueError` naming the path:

- **a non-object top level** (`5`, a string, `null` or an array). This is checked before the
  `configs` lookup. It was a `TypeError`, or for an array the "has no 'configs' key" message.
- **JSON the parser refuses with `ValueError` or `RecursionError`.** That covers an integer beyond
  Python's digit limit (previously Python's own unprefixed message) and nesting beyond the recursion
  limit (previously `RecursionError`). The message begins `sweep manifest <path> is not valid JSON: `.
- **Bytes that are not valid UTF-8.** These were a bare `UnicodeDecodeError`. The message begins
  `sweep manifest <path> is not valid UTF-8: `.

#### Scenario: The re-export is the shared reader

- **Given** `mosquito_cfd._manifest`, `mosquito_cfd.force_surrogate.dataset` and `mosquito_cfd.force_surrogate`
- **When** their `load_manifest_configs` attributes are compared
- **Then** all three are the identical object (`is`)

#### Scenario: Existing rejections keep their messages

- **Given** object-top-level manifests with:
  - no `configs` key;
  - a non-list `configs`;
  - a non-mapping config;
  - a config missing a required key;
  - a duplicate config name;

  and separately, a file of invalid JSON (`{`)
- **When** `mosquito_cfd._manifest.load_manifest_configs` reads each
- **Then** each raises exactly `ValueError` with the literal message the pre-change reader produced
  for it, pinned by a test written before the move

#### Scenario: A missing manifest is still FileNotFoundError

- **Given** a manifest path that does not exist
- **When** `load_manifest_configs` reads it
- **Then** it raises `FileNotFoundError`

#### Scenario: A non-object top level is a ValueError

- **Given** sweep manifests whose top level is `5`, `"configs"`, `null`, and `[]`
- **When** `load_manifest_configs` reads each
- **Then** each raises exactly `ValueError` naming the path and the JSON type, never `TypeError`

#### Scenario: Unparseable manifests are reported as invalid JSON or invalid UTF-8

- **Given** a manifest nested 100000 levels deep, an object manifest whose `configs` holds a
  5000-digit integer, and a manifest of non-UTF-8 bytes
- **When** `load_manifest_configs` reads each
- **Then** each raises exactly `ValueError`. The first two messages begin
  `sweep manifest <path> is not valid JSON: `, and the third begins
  `sweep manifest <path> is not valid UTF-8: `.

#### Scenario: The manifest reader imports only the standard library and the shared loader

- **Given** the source of `mosquito_cfd._manifest`
- **When** every import in it (nested ones included) is inspected
- **Then** each names a standard-library module or exactly `mosquito_cfd._json_loader`, and
  `mosquito_cfd._json_loader`'s own imports all name standard-library modules
- **And** reading a manifest through `mosquito_cfd._manifest` in a fresh interpreter loads none of
  `mosquito_cfd.force_surrogate`, `mosquito_cfd.field_surrogate`, `mosquito_cfd.benchmarks`, pandas,
  pyarrow or `matplotlib.pyplot`

### Requirement: Image digest wording throughout this capability means a digest-pinned reference

The accepted image value SHALL be exactly a reference for which
`mosquito_cfd._provenance.is_pinned_image_ref` is true, wherever a requirement or scenario in this
capability describes the Docker image as a digest "containing `sha256:`", a "pinned container
digest", or a value with "no `sha256:` digest". That is the rule `validate_image_digest` enforces (see "Run provenance with
caller-supplied timestamp and container digest"). A value merely containing `sha256:` SHALL NOT
satisfy those requirements. Examples are a bare `sha256:<64 hex>` and a tag with a digest appended.

This applies to:

- "Dataset build provenance";
- "Per-run cluster provenance with pinned digest";
- "Single-configuration pod run";
- "Cluster-side Argo orchestration of the corpus";
- "Training reproducibility and provenance";
- "Committed evidence-figure artifacts with provenance";

and to every other requirement whose code path reaches `validate_image_digest` or
`capture_surrogate_run_metadata`.

#### Scenario: A bare digest does not satisfy a "containing sha256:" requirement

- **Given** the bare value `"sha256:" + "a" * 64`, which contains `sha256:`
- **When** it is passed as the image digest to any entry point that a requirement in this
  capability describes as taking "a digest containing `sha256:`" (for example `dataset.build_run_metadata`,
  the sweep runner, or `run_one_config`)
- **Then** the entry point raises `ValueError` from `validate_image_digest`, and records no
  provenance for that value. Where an existing requirement already says the digest is validated
  before any computation or file write, that ordering still holds.

### Requirement: Guards on specification text read the effective specification

A test that guards the text of an OpenSpec specification SHALL read its **effective** text: the
live `openspec/specs/<capability>/spec.md` with every active (unarchived) change's delta for that
capability applied. A `MODIFIED` requirement replaces the live block of the same name, a `REMOVED`
one drops it, and an `ADDED` one is appended; a `MODIFIED` or `REMOVED` name absent from the live
specification, or an `ADDED` name already present, SHALL raise. Reading the effective text makes the
guard hold on a proposal branch, where only the delta carries the new text, and after archiving,
where the live specification does.

When more than one active change modifies the same requirement, the effective text SHALL carry
every variant, so a whole-specification scan reads each of them. A requirement whose numbers are
checked individually (see "Data-dependent claims in the live specs are guarded against committed
data") SHALL make building that requirement's text for the per-number check raise, naming both
changes, rather than check one variant.

`RENAMED` sections SHALL raise as unsupported. A delta section other than `ADDED`, `MODIFIED` or
`REMOVED` (for example a cross-reference list) ends the preceding block and is not applied.

#### Scenario: A delta replaces, drops or appends a block

- **Given** a live specification and an active change whose delta has a `MODIFIED`, a `REMOVED` and an `ADDED` requirement
- **When** the effective text is built
- **Then** the modified block replaces the live one, the removed block is absent, the added block is present, and every other live block is unchanged

#### Scenario: Archived changes and other capabilities are ignored

- **Given** a change under `openspec/changes/archive/` and an active change whose deltas are for other capabilities only
- **When** the effective text of this capability is built
- **Then** neither contributes

#### Scenario: Inconsistent deltas raise

- **Given** a delta that modifies or removes a requirement absent from the live specification, adds one already present, or renames one
- **When** the effective text is built
- **Then** it raises, naming the change and the requirement

#### Scenario: Two changes modifying one requirement

- **Given** two active changes that both modify the same requirement
- **When** the effective text is built
- **Then** both variants are present for a whole-specification scan, and building the text of that requirement for a per-number check raises, naming both changes

### Requirement: Data-dependent claims in the live specs are guarded against committed data

A cluster-free test SHALL guard the force-surrogate and flapping-wing-validation specifications
against the failure of issue #115: a number measured from a committed corpus, frozen into a
requirement or scenario, that silently stops matching when the corpus is rebuilt. It SHALL read the
effective text ("Guards on specification text read the effective specification") and have two
parts.

- **Retired claims.** Each retired phrase is a pattern in the test module's `RETIRED` list,
  paired with the stale sentences it was written against (`RETIRED_EXAMPLES`). Every pattern
  SHALL match its stale sentence, SHALL match nothing in the effective text of either
  specification, and SHALL NOT match the corrective sentences that replaced it. Each specification
  SHALL also contain a fixed positive anchor, so the check cannot pass on an empty or wrong file.
  The same check SHALL cover the code docstrings that repeated a retired claim.
- **Enumerated numbers.** For every requirement named in the test module's `GUARDED` list,
  every number in the requirement's effective text SHALL
  be listed in a registry with the phrase that contains it, and each entry SHALL be one of:
  **recomputed** (recomputed from a committed artifact or a code constant, and equal to the printed
  number at its printed precision and notation), **fixture** (recomputed in the same way from the
  synthetic test fixture the scenario names), or **declared** (not a measured result, such as a
  tolerance, a grid size or a synthetic known-answer input, with its reason in the registry). A
  number in the text with no entry, an entry whose number or phrase is absent, or a recomputed or
  fixture value that no longer prints as written SHALL fail the guard, naming the requirement, the
  number and the phrase.

A number SHALL NOT stay in a guarded requirement unless it is recomputed, fixture or declared; a
corpus result whose specific value is not the point SHALL be deleted instead, and the behaviour it
illustrated stated without it.

#### Scenario: A retired claim fails the guard

- **Given** the effective text of either specification, or a guarded code docstring
- **When** a retired claim's stale sentence is inserted into it
- **Then** the guard fails, naming the pattern and the file

#### Scenario: Retired patterns accept the corrective text

- **Given** each corrective sentence recorded in the test module's `MUST_PASS` list
- **When** the retired patterns are applied to it
- **Then** none matches

#### Scenario: The pre-change text fails the guard

- **Given** the stale text of the guarded requirements as it stood before issue #115 was fixed, kept as committed test fixtures
- **When** the retired-claim and enumerated-number checks run on it
- **Then** they report every stale site recorded for those fixtures

#### Scenario: An unregistered, missing or stale number fails the guard

- **Given** a guarded requirement's effective text
- **When** it gains a number with no registry entry, loses a registered number or phrase, or a recomputed or fixture source changes so that its value no longer prints as written
- **Then** the guard fails, naming the requirement, the number and the phrase

#### Scenario: Each source of a recomputed number is load-bearing

- **Given** a recomputed or fixture registry entry
- **When** either the text's number or the source's value is drifted alone (the source through a monkeypatched module attribute read at call time)
- **Then** the guard fails, so the check cannot be re-pointed at a source that happens to agree

### Requirement: Force-surrogate JSON files load through one labelled loader

`load_json_clear_error(path, *, label, require_object=True)` SHALL be defined in
`mosquito_cfd._json_loader`, a module that imports only the standard library.
`mosquito_cfd.force_surrogate.sidecar.load_json_clear_error` SHALL be the **same object** (`is`).
Reading a file through `mosquito_cfd._json_loader` SHALL NOT import `mosquito_cfd.force_surrogate`,
`mosquito_cfd.field_surrogate`, `mosquito_cfd.benchmarks`, pandas, pyarrow or `matplotlib.pyplot`.
`path` MAY be a `str` or a `Path`.

The file SHALL be decoded as strict UTF-8 (`utf-8`, not `utf-8-sig`). Every rejection of the
file's contents SHALL be exactly a `ValueError` (not a subclass) with one of the messages below.
The UTF-8 and JSON rejections SHALL be raised `from` the underlying exception. The non-object
rejection has no underlying exception.

- bytes that are not valid UTF-8: `{label} {path} is not valid UTF-8: {exc}`;
- anything `json.loads` refuses with `ValueError` or `RecursionError`:
  `{label} {path} is not valid JSON: {exc}`. That covers malformed JSON, an empty file, a leading
  UTF-8 byte-order mark, an integer beyond Python's digit limit, and nesting beyond the recursion
  limit. For a `json.JSONDecodeError` this is the message the loader produced before this
  requirement;
- when `require_object` is true, a top level that is not a JSON object:
  `{label} {path} top level is a {Python type name}, not an object` (`list`, `int`, `str`,
  `NoneType`, and so on).

With `require_object=False` the loader SHALL return any JSON value unchecked. A JSON object SHALL
be returned unchanged. Errors opening the path SHALL NOT be wrapped: a missing file SHALL raise
`FileNotFoundError`, and any other `OSError` (a directory, a permission error) SHALL escape as
raised.

#### Scenario: The sidecar name is the shared loader

- **Given** `mosquito_cfd._json_loader` and `mosquito_cfd.force_surrogate.sidecar`
- **When** their `load_json_clear_error` attributes are compared
- **Then** they are the identical object (`is`)

#### Scenario: The loader imports only the standard library

- **Given** the source of `mosquito_cfd._json_loader`
- **When** every import in it is inspected, and a file is read through it in a fresh interpreter
- **Then** every import names a standard-library module, and none of the modules listed in the
  requirement is loaded

#### Scenario: Unparseable files are labelled ValueErrors

- **Given** files of these bytes:
  - `[` × 100000 then `]` × 100000 (deep nesting);
  - `{"a": ` + `9` × 5000 + `}` (digit limit);
  - `\xff\xfe{` (not UTF-8);
  - `{` (malformed);
  - nothing (empty);
  - `\xef\xbb\xbf{}` (a UTF-8 byte-order mark)
- **When** `load_json_clear_error(path, label="probe")` reads each
- **Then** each raises exactly `ValueError` whose `__cause__` is the underlying `RecursionError`,
  `ValueError`, `UnicodeDecodeError` or `json.JSONDecodeError`. The not-UTF-8 message begins
  `probe <path> is not valid UTF-8: `, and every other message begins
  `probe <path> is not valid JSON: `.
- **And** the malformed file's message equals `probe <path> is not valid JSON: ` followed by the
  text of the `json.JSONDecodeError` that `json.loads("{")` raises

#### Scenario: A non-object top level is a labelled ValueError unless opted out

- **Given** files holding `[]`, `5`, `"x"` and `null`
- **When** `load_json_clear_error(path, label="probe")` reads each
- **Then** each raises exactly `ValueError` with the message
  `probe <path> top level is a <name>, not an object`, where `<name>` is `list`, `int`, `str` and
  `NoneType` respectively
- **And** with `require_object=False`, each is returned unchanged

#### Scenario: A valid object is returned unchanged, from a str or a Path

- **Given** a file holding `{"a": [1, 2.5, "x", null]}`
- **When** `load_json_clear_error` reads it, once given a `Path` and once given a `str`
- **Then** both return `{"a": [1, 2.5, "x", None]}`

#### Scenario: Errors opening the path are not wrapped

- **Given** a path that does not exist, and a path that is a directory
- **When** `load_json_clear_error` reads each
- **Then** the first raises `FileNotFoundError`, and the second raises an `OSError` that is not a
  `ValueError`

### Requirement: Callers of the shared JSON loader label every content failure

The loader's callers SHALL use it as follows. The payloads named below are those of the scenario
"Unparseable files are labelled ValueErrors", plus the top levels `[]` and `5`.

- **`acceptance_gate`.**
  - Its sweep-provenance reads (in `run_acceptance_gate` and `record_check_result`) use the object
    check.
  - It reads the sweep manifest through `mosquito_cfd._manifest.load_manifest_configs`.
  - Its own run_metadata read uses the object check as defence in depth. `build_dataset` parses
    the same file first, so a bad run_metadata file's error comes from `dataset` (below).
  - `record_check_result` SHALL leave the provenance file's bytes unchanged when the read fails.
- **`corpus_guards`.** Its sweep-manifest read uses the object check.
- **`dataset`.** Its per-config run_metadata read (deck-hash reconciliation) uses
  `require_object=False`.
  - A non-object top level, and bytes that are not valid UTF-8, SHALL each still raise
    `ConfigExtractionError` with the message they raised before this requirement. That error is
    chained `from` the underlying `UnicodeDecodeError` in the UTF-8 case.
  - Nesting beyond the recursion limit and an integer beyond the digit limit SHALL raise the
    loader's `ValueError` beginning `run_metadata file <path> is not valid JSON: `. That propagates
    out of `run_acceptance_gate`, as malformed JSON always has.
- **`metadata_capture.load_pod_run_metadata`.** Uses the object check with the label
  `pod-side run_metadata.json`.
- **`sidecar.read_units_sidecar`.** Uses the object check with the label `units sidecar`, then
  validates the units as before.

No caller SHALL wrap an error from opening the path.

#### Scenario: Callers see labelled ValueErrors, never RecursionError, AttributeError or TypeError

- **Given** files nested 100000 levels deep, holding a 5000-digit integer inside an object, of the
  bytes `\xff\xfe{`, of `[]`, and of `5`
- **When** each is read, in turn, through each of these entry points:
  - as the sweep provenance of `run_acceptance_gate` on an otherwise valid corpus;
  - as the provenance of `record_check_result`;
  - as `corpus_guards`' sweep manifest, via `check_deck_matches_manifest_max_step`;
  - as a pod-side `run_metadata.json`, via `load_pod_run_metadata`;
  - as a units sidecar, via `read_units_sidecar`
- **Then** each raises exactly `ValueError` naming the path
- **And** `record_check_result` leaves the provenance file's bytes unchanged

#### Scenario: The gate's manifest errors are the shared reader's

- **Given** sweep manifests nested 100000 levels deep, holding a 5000-digit integer inside an
  object, of the bytes `\xff\xfe{`, of `[]`, and of `5`
- **When** `run_acceptance_gate` reads each
- **Then** each raises exactly `ValueError`. The first three messages begin `sweep manifest <path> `,
  and the `[]` and `5` messages are
  `manifest <path> top level is a <list|int>, not an object; not a sweep manifest`.

#### Scenario: Per-config run metadata keeps its extraction errors

- **Given** a config's run_metadata file of non-UTF-8 bytes, and one whose top level is `[]`
- **When** `build_dataset` reads each
- **Then** each raises `ConfigExtractionError` with the message it raised before this requirement.
  The non-UTF-8 one is chained from a `UnicodeDecodeError`.
- **And** `run_acceptance_gate`, given either file, returns a failed `GateResult` naming that
  config rather than raising

#### Scenario: Deep or huge per-config run metadata is a labelled ValueError

- **Given** a config's run_metadata file nested 100000 levels deep, and one holding a 5000-digit
  integer
- **When** `build_dataset` reads each, and when `run_acceptance_gate` reads each
- **Then** each raises exactly `ValueError` beginning `run_metadata file <path> is not valid JSON: `

#### Scenario: Units sidecar messages name the file

- **Given** a units sidecar of `{` and one whose top level is `[]`
- **When** `read_units_sidecar` reads each
- **Then** the first raises exactly `ValueError` beginning `units sidecar <path> is not valid JSON: `,
  and the second raises exactly `ValueError` with the message
  `units sidecar <path> top level is a list, not an object`

#### Scenario: Opening errors are not wrapped by callers

- **Given** a directory passed as the path
- **When** `load_pod_run_metadata` and `read_units_sidecar` read it
- **Then** each raises an `OSError` that is not a `ValueError`

### Requirement: The three JSON loaders reject the same inputs

`mosquito_cfd._provenance.read_run_metadata` SHALL keep its own loader, because its message format and
its contract that every error is a `ValueError` (opening errors included) differ. It SHALL reject
the same contents as `mosquito_cfd._json_loader.load_json_clear_error` and
`mosquito_cfd._manifest.load_manifest_configs`, each as exactly a `ValueError` naming the path.

#### Scenario: Every loader rejects the same inputs

- **Given** files nested 100000 levels deep, holding a 5000-digit integer inside an object, of the
  bytes `\xff\xfe{`, of `[]`, and of `5`
- **When** `mosquito_cfd._json_loader.load_json_clear_error`, `mosquito_cfd._manifest.load_manifest_configs`
  and `mosquito_cfd._provenance.read_run_metadata` each read every file
- **Then** every call raises exactly `ValueError` whose message contains the file's path

### Requirement: The coarse README's quasi-steady paragraph reports both grids' ratios

The coarse README's quasi-steady bullet SHALL state the coarse and fine RMS ratios of the model.
The bullet is the text in `examples/prelim_sweep/README.md` from the first line containing
`The Sane–Dickinson` (matched after whitespace collapse) to the line before the next top-level
`- **` bullet. If the start phrase is absent the guard SHALL raise `AssertionError`. It SHALL state the ratios of the uncalibrated Sane–Dickinson model to the
CFD lift as exactly two tokens of the form `~<x.x>×`, with no markup between `~` and the number,
coarse first, each equal to that corpus's `figures/evidence_figure_metrics.json`
`quasi_steady_reference.overshoot_factor` at 1 dp. Any other multiplier in that bullet SHALL NOT use
the `~<number>×` form. After its whitespace runs are collapsed to one space, the bullet SHALL contain
the phrase `stays above 1 on the fine grid`. It SHALL NOT describe either grid as free of
immersed-boundary bias. A CI test SHALL check this against the two committed sidecars.

#### Scenario: Both ratios are the committed sidecars

- **Given** the committed coarse and fine `evidence_figure_metrics.json` and the coarse README
- **When** the README tests run
- **Then** the quasi-steady bullet holds exactly two `~x.x×` tokens, equal to the coarse and fine `overshoot_factor` at 1 dp in that order, contains `stays above 1 on the fine grid`, and matches no `(?i)\b(ib|immersed[- ]boundary)[- ]bias[- ]?free` pattern

#### Scenario: The guard rejects each defect

- **Given** copies of the bullet with, one at a time: one ratio's digit changed, the two ratios swapped, a third `~2.3×` token, `~**1.3×**` markup, the phrase removed, "IB-bias-free" added, and the start phrase removed
- **When** the guard runs on each copy
- **Then** each fails with an `AssertionError` (never an `IndexError` or `ValueError`) whose message names the defect

### Requirement: Committed phase-harmonics surrogate beside the shipped one

The fine corpus SHALL carry a second trained surrogate with `phase_harmonics = 3` in
`examples/prelim_sweep_fine/surrogate_h3/` (`surrogate.pt`, `holdout_predictions.parquet`,
`metrics.json`, `run_metadata.json`) and its evidence figure, written by the unchanged generator with
the `fine` profile, in `examples/prelim_sweep_fine/figures_h3/` (`evidence_figure.png`,
`evidence_figure_metrics.json`, `run_metadata.json`). It SHALL be trained with the shipped fine
surrogate's settings (epochs, seeds, validation configurations and the fine corpus's container
digest, as that requirement states them), differing only in `phase_harmonics` and the
output paths, and SHALL pass the twice-run gate of "Fine-corpus surrogate and evidence figure are
committed with a reproducibility gate" before it is committed. Both runs SHALL start from a clean
tree whose commit is on `main`. The dataset reconciliation of "Committed surrogate artifacts are tied
to the dataset they were trained on" SHALL apply to `surrogate_h3/` unconditionally (it has no
stale-by-sign state). The fine README SHALL state that the shipped surrogate is the
`phase_harmonics = 1` model and that the `h3` model is an alternative, trained on the same 2-beat
corpus. Its harmonic count was chosen in the exploration after holdout scores had been seen
(holdout-informed), so its result on the labelled holdouts is optimistic.

#### Scenario: The h3 surrogate is self-describing and tied to the dataset

- **Given** the committed `surrogate_h3/metrics.json`, `run_metadata.json` and `holdout_predictions.parquet`
- **When** the CPU-tier provenance test reads them
- **Then** `phase_harmonics_from_features` of the recorded feature list is 3 with 9 entries, the seeds are 1234–1238, epochs 2000, 3 validation configurations per seed equal to the split recomputed from the dataset, `inputs.hash` equals the committed fine `dataset.parquet`'s sha256, every `<target>_true` equals the dataset, and the record names a clean 40-hex commit on a branch other than `main`
- **And** on the GPU tier the checkpoint's `feature_names` equal the recorded list

#### Scenario: The h3 figure is tied to the h3 surrogate

- **Given** the committed `figures_h3/` artifacts
- **When** the committed-artifact tests run
- **Then** the figure's `run_metadata.json` hashes `surrogate_h3/holdout_predictions.parquet` and `surrogate_h3/metrics.json` and records `grid == "fine"`

#### Scenario: The h3 binaries passed the twice-run gate

- **Given** two full 5-seed `phase_harmonics = 3` trainings from the same clean tree into two scratch directories outside the repository
- **When** their outputs are compared under the gate
- **Then** `surrogate.pt` and `holdout_predictions.parquet` are byte-identical and the JSON files equal apart from the documented wall-clock and `run_id` fields, and the comparison is recorded in the fine README and the PR body

### Requirement: Beat-to-beat settling metric

`mosquito_cfd.force_surrogate.settling` SHALL measure how far each wingbeat of one run is from the
periodic state, for each of the six targets `CF_x, CF_y, CF_z, CF_mx, CF_my, CF_mz`.

- **Beats.** Beat `b` is 1-based and is the rows with `wingbeat == b − 1`. The extractor's
  `wingbeat` and `phase` columns SHALL be used as given, never recomputed. The timestep `dt` and
  `stop_time` SHALL be passed in: `dt` is the project timestep `DT` (a test SHALL check it
  equals each settling sweep manifest's `dt`) and `stop_time` is the deck's.
- **Clamped steps.** Rows with `time + dt > stop_time + CLAMP_SLACK` SHALL be dropped before beats are
  formed. Those are steps the solver shortened to land on `stop_time`.
- **Constants.** These SHALL be module constants: `SETTLED_TOLERANCE = 0.01`,
  `COMPLETE_FRACTION = 0.95`, `MIN_BEATS = 5`, `FIRST_RATIO_BEAT = 4`, `NOISE_FACTOR = 3` and
  `MAX_NOISE = 0.0006`, together with the decision and control constants
  `AT_FLOOR_FACTOR = 24`, `CLAMP_SLACK = 1e-9`, `COST_APPROVAL_ABOVE = 6`,
  `COMPARE_RELATIVE_TO_COLUMN = 1e-9`, `COMPARE_PRINT_UNITS = 1.5` and
  `FIELD_CHANGE_THRESHOLD = 0.1`.
- **Complete beats.** A beat is complete when it has at least
  `COMPLETE_FRACTION / (frequency_fstar · dt)` rows. `B` is the number of the last complete beat.
- **Errors.** Each of these SHALL raise `ValueError` naming the configuration and the cause:
  - an incomplete first beat, or a `wingbeat` value that is not a finite integer;
  - an incomplete beat before `B`;
  - a duplicate or non-increasing `phase` within a beat;
  - a missing column, a non-finite value or a zero peak;
  - `B < MIN_BEATS`.
- **Distance.** `dist(a, c)` SHALL be the RMS, over beat `a`'s own samples, of
  `w_a(φ_i) − L_c(φ_i)`, divided by `P = max |w_B|`. `L_c` is periodic linear interpolation of
  beat `c` in `phase`.
- **Steps and distances.** Step change `s_b = dist(b, b − 1)` for `b = 2..B`. Distance to the last
  beat `D_b = dist(b, B)`.
- **Jitter.** `J = rms(w_B[i−1] − 2·w_B[i] + w_B[i+1]) / (8 · P)` over the interior samples of
  beat `B`. The noise floor is `ν = NOISE_FACTOR · J`.
- **Ratios**, for the ratio beats `b = max(FIRST_RATIO_BEAT, B − 2) .. B`:
  - when `s_{b−1} ≤ ν` and `s_b ≤ 2ν`, the ratio is skipped;
  - when `s_{b−1} ≤ ν` and `s_b > 2ν`, the run is not contracting;
  - otherwise `r_b = s_b / s_{b−1}`.
- **Contraction.** `ρ = max r_b + max(0, r_last − r_first)` over the kept ratios in beat order.
  `ρ ≥ 1` means not contracting.
- **Tail bound `T`.**
  - `T` is infinite when the run is not contracting.
  - When every ratio was skipped, `T = AT_FLOOR_FACTOR · max s_b` over the ratio beats.
  - Otherwise `T = s_B · ρ / (1 − ρ)`.
- **Estimated distance.** `E_b = D_b + T`.
- **Reporting.** The maximum absolute difference over samples SHALL be reported beside every RMS
  value and SHALL NOT enter any verdict.

#### Scenario: A geometric approach reproduces its closed form

- **Given** synthetic beats `w_b = w_∞ + a · r^b · g(phase)` with `r = 0.6` and `B = 8`, sampled on
  identical phases in every beat, with `a` large enough that every `s_b` exceeds `ν`
- **When** the metric is computed
- **Then** every `s_b`, `ρ` and `T` equal their closed forms to `rel = 1e-9`
- **And** `E_b` is at least `dist` between beat `b` and `w_∞` for every beat, to `rel = 1e-9`

#### Scenario: Rising ratios widen the bound

- **Given** step changes `s_5..s_8` of `0.0125, 0.0080, 0.0050, 0.0036` and `ν = 6e-5`
- **When** the tail bound is computed with `B = 8`
- **Then** `ρ = 0.72 + (0.72 − 0.64) = 0.80` to `rel = 1e-6`, and `T = 0.0144 > SETTLED_TOLERANCE`

#### Scenario: A slow mode below one percent is not mistaken for noise

- **Given** step changes `s_5..s_8` of `8.1e-4, 7.7e-4, 7.4e-4, 7.0e-4` and `ν = 6e-5`
- **When** the tail bound is computed with `B = 8`
- **Then** no ratio is skipped and `T > SETTLED_TOLERANCE`

#### Scenario: Growth from the noise floor is not contracting

- **Given** step changes `s_5..s_8` of `1e-6, 1e-5, 1e-4, 9e-4` and `ν = 6e-5`
- **When** the tail bound is computed with `B = 8`
- **Then** the run is not contracting and `T` is infinite

#### Scenario: A run at the noise floor is bounded, not stopped

- **Given** step changes `s_4..s_7` of `5e-5, 4e-5, 3e-5, 4e-5` and `ν = 6e-5`
- **When** the tail bound is computed with `B = 7`
- **Then** every ratio is skipped, the run counts as contracting, and
  `T = 24 · 4e-5 = 9.6e-4`

#### Scenario: Two noise-level steps straddling the floor are not growth

- **Given** step changes `s_4..s_7` of `5e-5, 4e-5, 5e-5, 7e-5` and `ν = 6e-5`
- **When** the tail bound is computed with `B = 7`
- **Then** the run counts as contracting (`7e-5 ≤ 2ν`) and `T` is finite

#### Scenario: Too few beats are rejected

- **Given** a run with 4 complete beats
- **When** the metric is computed
- **Then** `ValueError` names the configuration and the number of complete beats

#### Scenario: An incomplete final beat is not the reference

- **Given** an 8-beat run whose eighth beat has 60% of its expected rows
- **When** the metric is computed
- **Then** `B = 7` and beat 8 is listed as incomplete

#### Scenario: Off-integer steps per beat add less than the noise floor

- **Given** an exactly periodic 8-beat signal built by periodic linear interpolation of a committed
  final beat, on the true `step · dt` grid, for each committed `f085` and `f115` configuration
- **When** the metric is computed
- **Then** every `s_b` for `b ≥ 2` is at most `ν` for every target, and `ν ≤ MAX_NOISE`

#### Scenario: A clamped final step is dropped

- **Given** an 8-beat run at `frequency_fstar = 0.85` whose last row is a short final step carrying
  a force spike of `0.1 · P`
- **When** the metric is computed with the manifest's `stop_time`
- **Then** that row is excluded, and every result equals the result for the run without it

### Requirement: Pre-registered settled-beat decision rule

`settling.decide_beat_count(runs)` SHALL apply the following rule.

For a run with `B` complete beats and a candidate `N` with `MIN_BEATS ≤ N ≤ B`, `pass(N)` SHALL
hold only when, for every target:
- **(a)** the metric computed on that run's first `N` beats alone is contracting with
  `T ≤ SETTLED_TOLERANCE`; and
- **(b)** on the full run, `E_N ≤ SETTLED_TOLERANCE` and the run is contracting.

`N*_run` SHALL be the smallest `N` for which `pass(N′)` holds for every `N′` from `N` to `B`, and
`N* = max N*_run`.

The action SHALL be one of these, in this order of precedence:
- `stop`, when any run has no `N*_run`, any run is not contracting on its full length, or any
  target has a `ν` that is not at most `MAX_NOISE` (a NaN stops);
- `regenerate_needs_cost_approval`, when `N* > COST_APPROVAL_ABOVE`;
- otherwise `regenerate`.

The result SHALL name the run, beat and target that set `N*` or caused `stop`; for `N* > MIN_BEATS`, the beat is the one below `N*` that failed and the target is the
worst there; for `N* = MIN_BEATS` (no lower count is evaluated) it is the worst target at
`N*`. No margin SHALL be
added to `N*`.

#### Scenario: The slowest run sets the count

- **Given** runs whose `N*_run` are 5, 6 and 6
- **When** `decide_beat_count` is called
- **Then** the action is `regenerate` and `N* = 6`
- **And** a run, beat and target that set it are named

#### Scenario: The truncated test can fail when the full-run test passes

- **Given** an 8-beat run where `E_6 ≤ 0.01` on the full run but the metric on its first 6 beats
  gives `T = 0.0118` for CF_z
- **When** `pass(6)` is evaluated
- **Then** it is false

#### Scenario: Stop takes precedence

- **Given** one run with no settled beat and another whose `N*_run = 8`
- **When** `decide_beat_count` is called
- **Then** the action is `stop` and no beat count is returned

#### Scenario: A long count needs cost approval

- **Given** runs whose `N*_run` are 6, 7 and 7
- **When** `decide_beat_count` is called
- **Then** the action is `regenerate_needs_cost_approval` with `N* = 7`

#### Scenario: Too much noise stops the decision

- **Given** a run whose CF_y has `ν = 9e-4`
- **When** `decide_beat_count` is called
- **Then** the action is `stop`, naming the run and CF_y

### Requirement: The settling criterion is pre-registered and its precedence is attested

`examples/settling_check/PREREGISTRATION.md` SHALL state the settling constants in a
machine-readable block between `<!-- settling-constants:start -->` and
`<!-- settling-constants:end -->`. A test SHALL fail when any constant in `settling.py` differs
from that block, or when the block is missing. The file SHALL be merged to `main` before any
settling run starts, and SHALL state that the criterion predates the fine-grid and 8-beat data
only.

The gated files are `PREREGISTRATION.md`, the deck generator and `settling.py`.

Every settling run record SHALL carry git provenance derived by `settling.git_provenance`, never
typed in by the operator:
- the launch commit and `git status --porcelain`, written to the run directory just before the
  run starts;
- HEAD at record time;
- whether `origin/main` exists and the launch commit is an ancestor of it (no other
  upstream is accepted);
- whether the checkout was dirty at launch and is dirty at record time. Only new, untracked
  `*.json` files directly in `examples/settling_check/records/` are exempt. A tracked record that
  is modified, deleted or renamed, anything renamed into that folder, and any file hidden from
  `git status` by skip-worktree or assume-unchanged, is dirty. A launch state without its git
  status counts as neither clean nor dirty;
- the SHA-256 of each gated file at the launch commit (from `git show`), and whether the
  working tree still matches it.

A record SHALL be refused unless HEAD equals the launch commit, the launch commit is an
ancestor of `origin/main`, the checkout was and is clean, and every gated file matches the
launch commit. The launch step SHALL refuse, before any run starts, a checkout that is dirty
or whose HEAD is not on `origin/main`, and a run directory inside the checkout that git does not
ignore. The IAMReX label SHALL come from
`docker image inspect`, never from an operator-supplied value.

For every committed run record, a test SHALL fail unless every gated file hashes to the recorded
value, or an entry in a committed `deviations.json` (`file`, `old_sha256`, `new_sha256`,
`reason`, `pr`) accounts for the difference. Malformed JSON SHALL be a named failure, not an
exception.

When a decision or settling report is committed, a test SHALL fail unless the set of run
records equals the set of runs and controls the settling manifest declares, with none missing
and none stray.

No such test SHALL read git history.

#### Scenario: A changed tolerance fails the pinning test

- **Given** the committed `PREREGISTRATION.md`
- **When** `SETTLED_TOLERANCE` in `settling.py` is changed to `0.02`
- **Then** the pinning test fails and names the constant

#### Scenario: An unrecorded edit after the runs fails

- **Given** a run record carrying the pre-registration hash
- **When** `PREREGISTRATION.md` is edited without a `deviations.json` entry
- **Then** the precedence check fails, and with a matching entry it passes

#### Scenario: A decision without run records fails

- **Given** a committed `DECISION.md` and no run records
- **When** the precedence check runs
- **Then** it fails, naming each run and control that has no record

#### Scenario: Control records count, and stray records fail

- **Given** a manifest with long runs and C1 controls, and a record for each
- **When** the precedence check runs
- **Then** it passes
- **And** with one control record removed and a record for an undeclared name added, it fails
  naming both

#### Scenario: A gated file edited after launch blocks the record

- **Given** a run launched from a clean commit
- **When** a gated file is edited before the record is written
- **Then** `git_provenance` reports the working tree no longer matches the launch commit, and
  the record is refused

### Requirement: Settling-check decks differ from the corpus decks by a declared key set

A settling-check deck SHALL be generated from the committed corpus deck of the same configuration
and grid, parsed with `metadata_capture.parse_deck`.
- The set of keys that differ or are added SHALL equal the key set the settling manifest declares
  for that deck.
- `ns.cfl`, `ns.fixed_dt`, `ns.init_iter`, the geometry and the grid SHALL equal the source deck's.
- `max_step` and `stop_time` SHALL equal `derive_run_duration` for the declared beat count.
- The settling manifest SHALL record the SHA-256 of both decks.

#### Scenario: A missing declared key fails

- **Given** a generated deck without `amrex.the_arena_init_size`
- **When** it is compared with its source deck
- **Then** the check fails and names the missing key

#### Scenario: An undeclared change fails

- **Given** a generated deck whose `ns.cfl` differs from the source deck
- **When** it is compared with its source deck
- **Then** the check fails and names `ns.cfl`

### Requirement: A settling report records its controls and its inputs

`scripts/check_settling.py` SHALL write `settling_report.json` containing:
- the constants used, the pre-registration hash, and the git commit;
- each run's metrics per beat and target, its jitter, its mean CF_z per beat, and its near-wing
  field change at matched phase;
- the result of every control the settling manifest declares for that run;
- the decision.

Every record SHALL be checked with `settling.validate_run_record`, which requires:
- clean provenance (see the pre-registration requirement);
- the manifest's digest-pinned image, named in the recorded container command;
- the SHA-256 of the deck in the run directory equal to the committed settling deck;
- a step count equal to the deck's `max_step`, so a run that stopped early fails;
- non-empty hardware and IAMReX label, positive timing, and a boolean result for every
  declared control.

A control counts as passed only when its result is the boolean `true`.

The report's `status` SHALL be one of:
- `controls_incomplete`, when a declared record or control result is missing;
- otherwise `control_failed`, when a record is invalid or a control did not pass;
- otherwise `precedence_failed`, when the precedence check fails;
- otherwise `data_incomplete`, when a run has no dataset rows, fewer complete beats than the
  manifest declares, or a dataset whose extraction metadata does not name the CSV its record
  hashes;
- otherwise `complete`.

The script SHALL exit non-zero unless the status is `complete`.

The force comparison control SHALL:
- de-duplicate the run's force rows with the extractor's validated rule;
- drop rows whose step ends past each side's own `stop_time`;
- match the remaining rows to the configuration's rows of the committed `dataset.parquet` by
  step index `round(time / dt)`.

The comparison covers steps `0 .. n − 1`:
- for C1, `n` is the control deck's declared `max_step`;
- for C3, `n` is the number of reference rows left after the reference's clamped row is dropped.

Each of those steps SHALL appear exactly once in both the run and the reference. A missing or
duplicate step on either side fails, so a gapped or truncated run cannot pass. Run rows after
step `n − 1` (a long run continuing past its 2-beat reference) are not compared.

It SHALL pass only when every raw `Fx..Mz` value is finite on both sides and within
`max(COMPARE_RELATIVE_TO_COLUMN · max |column|, COMPARE_PRINT_UNITS units in the 6th
significant figure of the reference value)`. The column maximum is taken over the matched
reference rows. For a reference value of exactly 0 the second term is 0. A NaN or inf on either
side fails, and a missing column is a failure, not an exception.

The field change is the median, and the fraction above `FIELD_CHANGE_THRESHOLD`, of
`|u_b − u_B| / u_ref` (the vector
difference norm) over the near-wing box, with `u_ref` from `compute_force_reference`. The field
change and the mean-lift drift SHALL be reported and SHALL NOT enter the decision.

#### Scenario: A missing control blocks the report

- **Given** a run record with no result for a declared control
- **When** the report is built
- **Then** it is marked `controls_incomplete` and the script exits non-zero

#### Scenario: Round-off passes the force comparison and a real difference fails

- **Given** a reference force series and a copy perturbed by `5e-13` in one row of `Fy`
- **When** they are compared
- **Then** the comparison passes
- **And** with a perturbation of `1e-4 · max |Fy|` in a row near the peak it fails, naming `Fy` and
  the `time`

#### Scenario: A truncated run fails the comparison

- **Given** a 400-step run whose rows stop at step 380
- **When** it is compared with the reference rows for a declared step count of 400
- **Then** the comparison fails, naming the first missing step

#### Scenario: A non-finite force fails the comparison

- **Given** a run CSV with `nan`, `-nan` or `inf` in one row of `Fz`, otherwise identical
- **When** it is compared with the committed rows
- **Then** the comparison fails and names `Fz`

#### Scenario: A run that stopped early is not a valid record

- **Given** a long run whose force CSV ends after 5 of its declared 8 beats
- **When** its record is validated
- **Then** validation fails, naming `steps` and the declared `max_step`

#### Scenario: Init-iteration duplicates do not fail the comparison

- **Given** a run CSV with the two extra `iStep == 0` rows that `ns.init_iter = 2` writes, and
  otherwise identical values
- **When** it is compared with the committed rows
- **Then** the comparison passes, and a duplicate at any other `iStep` fails

#### Scenario: A uniform field offset is measured in units of the reference speed

- **Given** two velocity arrays differing everywhere by `0.12 · u_ref` in one component
- **When** the field change is computed
- **Then** the median is `0.12` to `rel = 1e-12` and the fraction above 0.1 is 1

### Requirement: The settling figure driver cross-checks the report before writing

The settling figure driver SHALL check every plotted number against the report before it writes
any file. `scripts/make_settling_figure.py --settling-dir <dir> --out-dir <out> --git-commit <sha>
--timestamp <iso>` SHALL read `settling_report.json`, `settling_manifest.json` and each
`<grid>/dataset.parquet` from `<dir>`. It SHALL write four figures, `settling_figure.png`,
`settling_rule_figure.png`, `settling_traces_coarse.png` and `settling_traces_fine.png`, each with
a `<stem>_metrics.json` sidecar (every plotted number, the figure's table view) and a
`<stem>_run_metadata.json` sidecar. The metadata SHALL record the SHA-256 of the report, the
manifest and each parquet it read, of the renderers (`scripts/make_settling_figure.py`,
`src/mosquito_cfd/force_surrogate/settling_figure.py` and `settling.py`), the caller's git commit
and timestamp, and that figure's own PNG. Sidecars SHALL be written with `allow_nan=False`.

The figures are reported only and SHALL NOT enter the decision. The hash-pinned files of the
pre-registration requirement SHALL NOT change; the figures call `settling.py` as committed,
including its private `_split_beats` and `_dist` (their bytes are pinned by the run records).

Besides the per-figure checks below, the driver SHALL check every report field a figure copies.
It SHALL recompute each run with `evaluate_run` and the decision with `decide_beat_count`, exactly
as `build_settling_report` does, and compare:
- per run: grid and configuration (against the manifest), `b_last`, `N*_run`, and every target's
  `steps`, `steps_max_abs` and noise floor at every beat;
- the pre-registered constants (each a number);
- the missing runs:
  - a run is missing when the report's `data_missing` lists it as `<name>: <cause>`;
  - a manifest run absent from the report's runs, or with fewer complete beats than the
    manifest declares, SHALL be listed there;
  - every listed name SHALL be a manifest run;
- the status, which SHALL equal the one `build_settling_report` derives from the report's own
  `missing`, `failed`, `precedence` and `data_missing` lists, in its order of precedence;
- the decision, which is `null` when a run is missing.

A report run absent from the manifest, a manifest entry without `stop_time`, and a configuration
with no dataset rows SHALL each raise `ValueError` naming the run.

Every cross-check SHALL run before any file is written. A failed check SHALL raise `ValueError`
naming the run and the beat or `N` (or the constant or the decision), the driver SHALL exit
non-zero, and no figure or sidecar SHALL be written. The files SHALL be written only after every
figure is rendered, through a staging directory in `--out-dir`, so a failure cannot leave a
half-written file. An unknown `--trace-targets` name SHALL fail the same way, naming the
valid targets. A manifest run absent from the report's `runs` (a `data_missing` run) is not drawn
and is listed under `omitted` in every metrics sidecar. A report whose `status` is not `complete`
is drawn, and every title states the status.

#### Scenario: A report that disagrees with the data stops the driver

- **Given** a report whose `passes[7]` for one run was flipped, in either direction, after it was
  built
- **When** the driver runs into an empty output directory
- **Then** it exits non-zero with a message naming the run and `N = 7`
- **And** none of the four PNGs or eight sidecars exists

#### Scenario: A copied report field that disagrees with the data stops the driver

- **Given** a report in which one of these was changed after it was built: a step of a target
  not drawn in the traces, a beat-2 step, a noise floor, `N*_run`, `b_last`, the grid, the
  configuration, a constant, or the decision
- **When** the driver runs
- **Then** it raises `ValueError` naming the run and the field (or the constant, or the decision),
  and writes nothing

#### Scenario: Each metadata file hashes its own figure and every input

- **Given** a settling directory and a successful driver run
- **When** each `_run_metadata.json` is read
- **Then** its PNG hash equals that PNG's SHA-256, and its input hashes equal the SHA-256 of the
  report, the manifest and each parquet

#### Scenario: An unknown trace target is refused

- **Given** `--trace-targets CF_q`
- **When** the driver runs
- **Then** it exits non-zero naming `CF_q` and the six valid targets, and writes nothing

### Requirement: The rule figure plots the value the rule compares with the tolerance

`settling_rule_figure.png` SHALL plot, for each run, target and candidate `N` in the report's
`passes` keys (`MIN_BEATS .. B`), `v(N)`, the larger of the two quantities that clauses (a)
and (b) of the decision rule bound: `T_trunc(N)`, the tail bound of the run cut at its first `N`
beats exactly as `evaluate_run` cuts it, and the full run's `E_N`. `v(N)` is infinite exactly
when either side is not contracting, so `pass(N)` holds exactly when `v(N) ≤ SETTLED_TOLERANCE`
for every target.

- **Cross-checks.** For every run and `N`, a recomputed `E_N` SHALL equal the report's
  `estimate[N]`: a `null` estimate matches only a non-finite `E_N`, and a finite one matches to
  `rel = 1e-12`. `v(N) ≤ SETTLED_TOLERANCE` for every target SHALL hold exactly when the report's
  `passes[N]` is true.
- **Drawing.** One panel per target, `N` on the x axis, a log y axis and a horizontal line at
  `SETTLED_TOLERANCE`. An infinite `v(N)` SHALL be drawn as a marker artist with
  `gid = "not-contracting"` at the top of the panel. In the sidecar it is `null`, with a `reason`
  naming the side (`cut run`, `full run` or `both`) and the cause (`rho >= 1`, or `growth from the
  noise floor` when a step rises from below `ν` to above `2ν`).
- **Wording.** The y label SHALL call `v(N)` the rule's estimated bound, not a measured change. The
  caption SHALL say that `ρ` is the largest step ratio plus the rise of the ratios, that
  `T_trunc(N)` uses only the first `N` beats, and that `v(N)` need not decrease with `N`.
- **Title.** The title SHALL state the action and `N*`, and the run, beat and target the decision
  names, called the first deciding run in manifest order. Each run's legend entry SHALL state its
  `N*_run`, or `none`.

#### Scenario: The plotted value is the larger of the two bounds

- **Given** a synthetic report in which one run has a rising step ratio, so that
  `T_trunc(N) > 1.1 · E_N` for some `N` and target, and another case where `E_N > T_trunc(N)`
- **When** the rule metrics are computed
- **Then** each `v(N)` equals `max(T_trunc(N), E_N)` to `rel = 1e-12`, with `T_trunc(N)` from
  `settling_metrics` on `frame[wingbeat < N]` with `stop_time = N / frequency_fstar`

#### Scenario: The cut run is not a shortcut over the full run's steps

- **Given** an 8-beat run at `frequency_fstar = 0.85`
- **When** the rule metrics are computed
- **Then** `T_trunc(6)` equals the tail of `settling_metrics` on the cut frame to `rel = 1e-12`

#### Scenario: Non-contraction names its side and cause

- **Given** one run whose step changes stop shrinking from beat 3 (each ratio about 1.02, so
  `ρ ≥ 1` on the full run), and one
  whose full run contracts but whose cut at `N = 5` has `ρ ≥ 1`
- **When** the rule figure is rendered
- **Then** the first run's `v(B)` is `null` with a reason naming the full run and `rho >= 1`, and
  the second run's `v(5)` is `null` with a reason naming the cut run, and its `v(B)` is finite
- **And** each `null` has exactly one `not-contracting` marker point at the top of its panel

#### Scenario: A null estimate matches only an infinite recomputation

- **Given** a report for a run that is not contracting on its full run
- **When** one of its `null` estimates is replaced by a finite number, or one finite estimate of
  another run by `null`
- **Then** the driver exits non-zero naming the run and `N`; unmodified, it exits zero

#### Scenario: A bound at the noise floor is a point, not a marker

- **Given** a run whose ratio beats are all skipped as noise
- **When** the rule figure is rendered
- **Then** `v(B) = max(T, E_B)` with `T = AT_FLOOR_FACTOR · max s_b` is drawn as an ordinary point

#### Scenario: The rule figure shows the tolerance and the decision

- **Given** a report whose decision is `stop` with `N* = null`
- **When** the rule figure is rendered
- **Then** every panel has a horizontal line at `SETTLED_TOLERANCE`, and the title contains the
  action, the run, the beat and the target from the decision

### Requirement: The trace figures show each beat and each beat-to-beat change

`settling_traces_<grid>.png` SHALL have one row per configuration and, for each target in
`--trace-targets` (default `CF_z CF_my`), two panels against `phase`:
- the forces of beats `2 .. B`; beat 1, the start-up transient, is left out, and the caption
  says so, with the largest drawn `max |w_1| / P` (recorded per run and target in the sidecar);
- the step waveform of beats `FIRST_RATIO_BEAT − 1 .. B`: beat `b` minus beat `b − 1`
  interpolated at beat `b`'s phases, over `P`, computed with the beats `settling_metrics` uses
  (`_split_beats` after `drop_clamped_rows` with the manifest's `stop_time` and `DT`) and with
  `_dist`'s interpolation.

Beats SHALL be coloured by one single-hue sequential ramp shared by every run in the figure,
light (early) to dark (late), with a colour bar naming the beats, so a beat has the same colour
in every row. `P` and the phase unit SHALL be defined in the figure. A trace figure SHALL refuse
two runs with the same grid and configuration. Its sidecar and title SHALL hold only its own
grid's runs and omitted runs. The caption SHALL state how the rule uses the step sizes (the last
three ratios, `ρ`, the noise floor), not read meaning into the waveform shapes. The sidecar SHALL record, per run, target and beat, the RMS and the
maximum absolute value of each step waveform. Each SHALL equal the report's `steps[b]` and
`steps_max_abs[b]` to `rel = 1e-12`, or the driver fails as above. The waveforms are not in the
sidecar: they are recomputed from the parquet whose hash the metadata records.

#### Scenario: The step waveform reproduces the reported step

- **Given** a report built from an `f085` run whose last row is a clamped step carrying a spike,
  with a trailing incomplete beat
- **When** the trace metrics are computed
- **Then** every RMS and max-abs equals the report's `steps[b]` and `steps_max_abs[b]` to
  `rel = 1e-12`, and only beats up to `B` appear

#### Scenario: The step waveform is aligned in phase

- **Given** synthetic beats `w_b = w_∞ + a · r^b · sin(2π φ)` sampled on identical phases
- **When** the trace metrics are computed
- **Then** the step waveform of beat `b` at `φ = 0.25` equals `a · r^{b−1} · (r − 1) / P` to
  `rel = 1e-12`

### Requirement: The step figure does not compare steps with the tolerance

`settling_figure.png` SHALL plot the step change `s_b` per beat, one panel per target. Its title
SHALL say that the steps are the rule's inputs and that the tested value is in
`settling_rule_figure.png`. It SHALL NOT draw any line or band at `SETTLED_TOLERANCE`, because
`s_b` is never compared with the tolerance.

#### Scenario: The step figure draws no tolerance line

- **Given** a report whose steps stay away from `SETTLED_TOLERANCE`
- **When** the step figure is rendered
- **Then** no line or collection in any panel lies at `SETTLED_TOLERANCE`, and the title names the
  steps as the rule's inputs and names `settling_rule_figure.png`

### Requirement: Preliminary kinematic sweep grid

The force-surrogate module SHALL build the preliminary kinematic sweep grid as a pure function of
its level inputs, defaulting to the levels of the committed `prelim_sweep` and `prelim_sweep_fine`
corpora: stroke half-amplitude φ₀ ∈ {35, 45, 55}° (70°, 90° and 110° peak-to-peak), dimensionless
frequency f\* ∈ {0.85, 1.0, 1.15}, and pitch half-amplitude α₀ ∈ {30, 45, 60}° (60°, 90° and 120°
peak-to-peak, about α = 0, where the chord lies in the horizontal stroke plane); 27
configurations. Each configuration SHALL carry the documented schema keys `stroke_amp_deg`,
`frequency_fstar`, `pitch_amp_deg` — the same keys as the committed
`tests/fixtures/micro_sweep.json` fixture, so the generator is testable cluster-free against it.

The default levels SHALL be defined as the named constants `PRELIM_GRID_STROKE_AMP_DEG`,
`PRELIM_GRID_FREQUENCY_FSTAR` and `PRELIM_GRID_PITCH_AMP_DEG` in
`mosquito_cfd.force_surrogate.constants`, with the values above. The levels are the project's own
choices and are not anchored on measured mosquito kinematics. No constant in that module SHALL
carry a mosquito genus, a species epithet or the word "mosquito" in its name (the list of names
is in the test), and the comment above the three constants SHALL say that the levels are
half-amplitudes and are not anchored on measured mosquito kinematics.

#### Scenario: Default grid cardinality and levels

- **Given** `build_kinematic_grid` is called with no arguments
- **Then** it returns 27 configurations whose `stroke_amp_deg` values are drawn from {35, 45, 55}, `frequency_fstar` from {0.85, 1.0, 1.15}, and `pitch_amp_deg` from {30, 45, 60}
- **And** every (stroke, frequency, pitch) combination appears exactly once

#### Scenario: Config schema matches the micro-sweep fixture

- **Given** the committed `tests/fixtures/micro_sweep.json` (2 configs with keys `stroke_amp_deg, frequency_fstar, pitch_amp_deg`)
- **When** it is loaded and passed to the generator as the config list
- **Then** the generator accepts it without a schema error and produces exactly 2 input files (cluster-free, no RunAI/GPU/plotfiles)

#### Scenario: Malformed or empty config rejected

- **Given** a config list that is empty, or a config dict missing a required key (e.g. no `pitch_amp_deg`) or carrying an unknown key
- **When** it is passed to the generator
- **Then** it raises `ValueError` naming the offending config/key rather than emitting an underspecified or zero-file sweep

#### Scenario: The constants carry the grid's values under species-free names

- **Given** `mosquito_cfd.force_surrogate.constants`
- **When** its attributes are listed
- **Then** `PRELIM_GRID_STROKE_AMP_DEG == (35.0, 45.0, 55.0)`, `PRELIM_GRID_FREQUENCY_FSTAR ==
  (0.85, 1.0, 1.15)` and `PRELIM_GRID_PITCH_AMP_DEG == (30.0, 45.0, 60.0)`
- **And** the three earlier names are absent, and no attribute name matches the test's list of
  genus, epithet and common names

#### Scenario: Every stroke level is above the measured strokes

- **Given** the smallest stroke level as a peak-to-peak value (twice the level)
- **When** it is compared with the measured mean peak-to-peak strokes
- **Then** it is larger than the *Anopheles coluzzii* mean in the `flight_scale` registry
  (`stroke_amplitude`, whose unit is degrees and whose note says peak-to-peak) and larger than
  that mean plus three standard deviations
- **And** it is larger than the male *Culex* mean of Bomphrey et al. 2017 (39°, peak-to-peak) and
  larger than that mean plus three standard deviations (4° each)

### Requirement: Grid descriptions do not claim a mosquito anchor

Text that describes the preliminary grid SHALL NOT claim that its levels are anchored on, or
surround, measured mosquito kinematics, and SHALL NOT attach a species to them.

The facts behind this requirement SHALL be stated once, in the "Sweep design" section of
`docs/force_surrogate/roadmap.md`. That section SHALL state:

- that the levels are the project's own choices and are not anchored on measured mosquito
  kinematics;
- that the stroke and pitch levels are half-amplitudes (φ₀, α₀), and that the peak-to-peak values
  are twice the levels;
- as a cited measurement, not as a basis of the grid: Bomphrey et al. 2017 (*Nature* 544:92–95,
  doi:10.1038/nature21727), male *Culex quinquefasciatus*, 717 ± 59 Hz, stroke 39° ± 4°
  peak-to-peak. The paper's text says "amplitude"; its Fig. 1d prints 44° on the mosquito's
  stroke sector, and its Fig. 1c, the stroke cycle of one individual, spans a similar range;
- that the peak-to-peak value of every stroke level is above that stroke and above the
  *Anopheles coluzzii* stroke on `docs/mosquito-flight-scale.md`;
- that the frequency levels are dimensionless and carry no value in hertz: the time unit is
  ℓ²ν\*/ν, with ℓ the physical length given to the deck's unit length (the simulated wing's
  maximum chord) and ν the fluid's kinematic viscosity, so once ℓ and the fluid are chosen,
  ν\* fixes the time unit;
- that the pitch half-amplitude levels are centred on the validated α₀ = 45°.

Other descriptions of the grid SHALL NOT repeat those facts. `constants.py` and the two corpus
READMEs SHALL say that the levels are the project's own choices and link to that section or to
`docs/mosquito-flight-scale.md`.

A guard SHALL scan every tracked file (`git ls-files`) except:

- `openspec/changes/` (active proposals and the archive);
- the raw files under `openspec/specs/`, which are scanned as effective text instead (below);
- `docs/CHANGELOG.md` (a dated history);
- `tests/fixtures/` (frozen copies);
- `tests/test_grid_anchor_claims.py`, the only file that may hold the forbidden literals;
- binary files, identified by a fixed extension list.

It SHALL read every other file as UTF-8, and a file that does not decode SHALL fail the test. It
SHALL scan the specifications as effective text (the live requirements with every active change's
delta applied, through `tests/_spec_claims.py`), plus each live spec's text before its first
requirement, and SHALL fail if any non-blank line of a live spec belongs to neither. The guard
SHALL fail if the file set is missing any of a fixed list of sentinel files.

Before the rules are applied, the masculine ordinal indicator and the ring-above character are
mapped to the degree sign, Unicode NFKC normalisation is applied, and line endings are
normalised. A line holding only a block-quote marker or only a comment marker (`#`) counts as
blank, and leading block-quote markers are then stripped from every line. A scan unit is a run of
non-blank lines, except that each Markdown table row (indented or not) and each Markdown list
item (with its continuation lines) is its own unit, also inside a block quote. A label in a
table's header row does not label its body rows.

The guard SHALL apply the rules below. Their exact patterns are in
`tests/test_grid_anchor_claims.py`; this specification describes them without the literals, so
that it passes its own guard. Every rule matches in any letter case, except that the Celsius
"C" is a capital only. "A letter" below means an ASCII letter:

- **species**: the genus name or the species epithet of the yellow fever mosquito, as a whole
  word in any letter case. A (file, phrase) allowlist may excuse a later legitimate mention;
- **identifier**: the genus or the epithet joined to a following underscore, as in the earlier
  constant prefix. The allowlist does not excuse it;
- **stroke label**: a unit in which the number thirty-nine, as a whole token (optionally with a
  trailing ".0", and optionally with a plus-minus sign and a spread before the unit), is followed
  by a degree sign, "deg", "degree", "degrees" or "-degree" and not by a capital C standing alone
  (Celsius), SHALL also contain "peak-to-peak" (its hyphens may be spaces or en dashes) or "total
  stroke";
- **half-amplitude**: thirty-nine, optionally with a trailing ".0", written directly after a
  plus-minus sign, or after a half-amplitude symbol or word (φ₀ and its ASCII spellings,
  "phi_amp", "half-amplitude") with at most one of "=", ":", "≈", "~", "of", "is" or "was"
  between them;
- **enclosure**: the verb "to bracket", in any inflection, in a unit that also holds a
  thirty-nine-degree token as above or the surname of the first author of the *Culex* paper;
- **anchor**: the phrases that called the grid anchored on biology or on a mosquito, written with
  a hyphen or whitespace (a line break included), and the verb "to anchor" with the prefix
  "re" not preceded by a letter (so also after a digit or an underscore, as in a function
  name), with or without a hyphen (any whitespace, a line break included, may follow it), in
  any inflection;
- **frequency**: within one unit, with line breaks treated as spaces, f\* (not preceded by a
  word character: a letter of any script, a digit or an underscore) or `f_star`, `fstar` (not preceded by a letter or a digit,
  so also after an underscore, as in `frequency_fstar`; not followed by a letter) followed
  within 60 characters by a number and "Hz"; either product of an outer f\* level with
  Bomphrey's frequency, as a number not preceded by a letter, a digit or a dot and not
  followed by a digit or a dot (a letter may follow it), within 20 characters of "Hz" not
  preceded by a letter and not followed by a letter or a digit; and Bomphrey's frequency
  itself, as such a number, in a unit that also names f\*.

The rules apply to all scanned text, whichever grid a sentence describes.

For each rule the tests SHALL include a sentence that violates only that rule and makes exactly
that rule fire, and the corrected text this change writes, which no rule may fire on.

#### Scenario: The scanned tree is clean

- **Given** the tracked files and the effective specifications
- **When** the guard runs
- **Then** no rule fires

#### Scenario: A violation is reported with its file and unit

- **Given** a scanned file whose reference line writes Bomphrey's stroke value as a
  half-amplitude
- **When** the guard runs
- **Then** it fails, and the message names the file, the rule and the start of the offending unit

#### Scenario: Rules fire independently

- **Given** the coarse corpus README's earlier note on the kinematics, which named the species,
  said the sweep was anchored anew on its stroke, and wrote the enclosure verb with Bomphrey's
  stroke value and no label
- **When** each rule is applied to it
- **Then** exactly the species, stroke-label, enclosure and anchor rules fire
- **And** for each rule, a sentence that violates only that rule makes exactly that rule fire

#### Scenario: A label in another unit does not excuse a value

- **Given** a table with one row giving Bomphrey's stroke value without a label and another row
  saying "peak-to-peak", or two list items likewise, or two paragraphs separated by a blank line
- **When** the stroke-label rule is applied
- **Then** it fires on the unlabelled row, item or paragraph
- **And** a single paragraph that says "total stroke" on the line before the value passes
- **And** the word "total" without "stroke" does not excuse the value, and neither does a
  following word that merely begins with the letter c

#### Scenario: Look-alike text passes

- **Given** text with a percentage of thirty-nine, a decimal ending in those digits, a
  three-digit angle ending in them, an issue number, a temperature in degrees Celsius, a base64 string holding the genus letters
  inside a longer run of letters, a measured
  frequency in hertz with no f\* in the unit, a table row that gives a frequency in hertz before
  an f\* level, and φ₀ ≈ 19.5° beside the labelled peak-to-peak value
- **When** every rule is applied
- **Then** none fires

#### Scenario: Every listed degree sign is recognised in the scan

- **Given** the unlabelled value written with each degree unit the stroke-label rule lists,
  including the two look-alike characters
- **When** each is passed through the same normalisation and unit splitting as a scanned file
- **Then** the stroke-label rule fires on each

#### Scenario: The allowlist is narrow

- **Given** an allowlist entry for one phrase in one file
- **When** the guard runs with that allowlist
- **Then** the same phrase in another file fails, a different phrase in that file fails, and the
  earlier constant prefix in that file fails

#### Scenario: Excluded locations are not scanned, and nothing else is skipped

- **Given** a forbidden phrase in a file under `openspec/changes/`, in `docs/CHANGELOG.md`, under
  `tests/fixtures/` or in `tests/test_grid_anchor_claims.py`
- **When** the guard runs
- **Then** it passes
- **And** the file set contains every sentinel file, including a source file, a document, a
  solver deck without a file extension, a shell script, `openspec/project.md` and `README.md`
- **And** a file with the guard's basename in another directory is scanned

#### Scenario: Specifications are scanned as effective text

- **Given** a temporary specification tree whose live requirement holds a forbidden phrase and an
  active change that removes that requirement
- **When** the guard scans the specifications
- **Then** it passes
- **And** it fails when the change is absent, when the phrase is in the text before the first
  requirement, and when the phrase is in a second capability
- **And** it fails when a live specification has a section after its requirements that neither
  the effective text nor the text before the first requirement covers

#### Scenario: The corrected documents state the facts

- **Given** the "Sweep design" section of `docs/force_surrogate/roadmap.md`
- **When** it is read
- **Then** it names *Culex quinquefasciatus*, says "peak-to-peak", says the levels are not anchored
  on measured mosquito kinematics, and links to `docs/mosquito-flight-scale.md`
- **And** `openspec/project.md` names *Anopheles coluzzii* as the target species, says
  "quasi-steady" and describes the committed wing as an ellipse

#### Scenario: Corrected passages cannot be restored or deleted unnoticed

- **Given** each corrected passage outside the rules' reach (the project statements, the
  aspect-ratio rows, the convention page's opening sentence, and the roadmap's former grounding
  ranges and rationale)
- **When** the guard's table of (file, stale phrase, required phrase) is checked
- **Then** each stale phrase is absent and each required phrase is present

### Requirement: Single-configuration pod run accepts optional solver arguments

`force_surrogate/run_one_config.py` SHALL accept an optional `--solver-args` string, empty by
default. It SHALL be split with `shlex.split`, and the tokens SHALL be appended to the `mpirun`
argv after the deck path and to the `run_metadata.json` `command` list. The Argo template
`force-surrogate-single-config` SHALL expose it as a `solver-args` input parameter of its
`run-config` template, with an empty default, so that workflows that omit it are unaffected.

The template SHALL pass the parameter through the environment variable
`MOSQUITO_CFD_SOLVER_ARGS`, which `run_one_config` reads as the default of `--solver-args`; an
explicit flag wins. A string that `shlex.split` cannot split SHALL be refused before any run. An
image built before `--solver-args` existed ignores the variable, so a workflow that pins such an
image still runs.

With the default, the argv and the recorded metadata SHALL be identical to the runner's behaviour
before this change, so every existing corpus workflow behaves exactly as before.

#### Scenario: Default is unchanged

- **Given** the injected runner seam and no `--solver-args`
- **When** a config runs
- **Then** the argv is exactly `mpirun --allow-run-as-root -np 1 <binary> <deck>`, and the recorded
  `command` equals the pre-change value

#### Scenario: Overrides are passed and recorded

- **Given** `--solver-args "max_step=400 amrex.the_arena_init_size=34359738368"`
- **When** a config runs
- **Then** the argv ends with those two tokens after the deck path, and `command` records them

#### Scenario: The template passes the parameter

- **Given** the committed `force-surrogate-single-config` WorkflowTemplate
- **When** it is parsed
- **Then** the `run-config` template's `inputs.parameters` declare `solver-args` with an empty
  default, and pass it to `run_one_config` through `MOSQUITO_CFD_SOLVER_ARGS`, not the argv

