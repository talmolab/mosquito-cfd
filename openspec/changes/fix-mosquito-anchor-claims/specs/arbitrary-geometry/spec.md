## MODIFIED Requirements

### Requirement: Prescribed Sinusoidal Kinematics

IAMReX SHALL update wing marker positions each timestep according to **generic sinusoidal validation
kinematics**: stroke `φ(t) = φ₀·sin(ωt)` and pitch `α(t) = α₀·cos(ωt)`, so the wing pitches through
horizontal at each stroke reversal. This waveform is the project's own. It is **not** taken from van Veen
et al. (2022), whose simulations hold the angle of attack constant within each single stroke (§2.5).

#### Scenario: Stroke angle varies sinusoidally

**Given** a simulation running with prescribed kinematics
**When** time = T/4 (quarter period, T = 1/f, with f the deck's `particle_inputs.kinematics_frequency` in deck time units)
**Then** the stroke angle φ = φ₀, the deck's `particle_inputs.kinematics_stroke_amp` (maximum stroke)

#### Scenario: Pitch leads stroke by 90°

**Given** a simulation running with prescribed kinematics
**When** time = 0 (start of wingbeat)
**Then** stroke angle φ = 0° AND pitch angle α = α₀, the deck's `particle_inputs.kinematics_pitch_amp` (pitch at maximum when stroke crosses zero)

#### Scenario: Markers rotate about hinge

**Given** a wing with hinge at (0.015, 0.015, 0.015)
**When** kinematics are applied
**Then** all markers rotate about the hinge point (not the domain origin)

#### Scenario: Marker positions are updated each timestep

**Given** a simulation with Δt = 1×10⁻⁷ s
**When** advancing from step n to step n+1
**Then** marker positions are recomputed based on the new time t = (n+1)×Δt

### Requirement: Force Output Compatibility

Force data from moving bodies SHALL be extractable using the existing analysis pipeline.

#### Scenario: Force components available in particle data

**Given** a completed simulation with flapping wing
**When** reading the plot file with yt
**Then** `particle_real_comp3/4/5` contain force components (Fx, Fy, Fz)

#### Scenario: Forces vary periodically

**Given** a simulation running for multiple wingbeats
**When** extracting force time series
**Then** forces show periodic behavior with period T = 1/f, with f the deck's `particle_inputs.kinematics_frequency` in deck time units

---

### Requirement: Reference Kinematic Parameters

The pinned IAMReX fork SHALL default to the project's reference kinematic parameters. They are the
project's own choices. They are not a parameter set simulated by van Veen et al. (2022), whose simulations hold the
angle of attack constant over single strokes, and they are not measured mosquito kinematics. How they
compare with *Anopheles coluzzii* flight is on `docs/mosquito-flight-scale.md`. They are the defaults of
the pinned IAMReX fork (`Source/WingKinematics.H` and `Source/DiffusedIB.cpp` at the `IAMREX_COMMIT` of
`docker/build-args.env`), which a deck overrides; the fork is outside this repository, so the three
default scenarios are verified by inspection at the pin.

#### Scenario: Default frequency is 600, the value van Veen et al. cite

**Given** the kinematics defaults in the pinned IAMReX fork
**When** the default wingbeat frequency is read
**Then** it is 600 (labelled Hz in `WingKinematics.H`)
**And** 600 Hz is the hovering frequency van Veen et al. (2022, p. A3-9) give for *Anopheles coluzzii*,
citing Muijres et al. (2017), whose measured values are on `docs/mosquito-flight-scale.md`
**And** every committed deck that prescribes wing motion sets `particle_inputs.kinematics_frequency` to a
dimensionless f\*, so no committed deck uses the default

#### Scenario: Stroke amplitude is ±70°

**Given** the kinematics defaults in the pinned IAMReX fork
**When** the default stroke amplitude is read
**Then** stroke amplitude = ±70° (140° peak-to-peak)

#### Scenario: Pitch amplitude is 45°

**Given** the kinematics defaults in the pinned IAMReX fork
**When** the default pitch amplitude is read
**Then** the pitch half-amplitude is 45°, so |α| = 45° at mid-stroke (+45° and −45° on alternate
half-strokes)

#### Scenario: This requirement gives no Reynolds-number value

**Given** this requirement
**When** it is searched for a numerical Reynolds number or range
**Then** it contains none
**And** it points to `docs/mosquito-flight-scale.md`, where Re_L and Re_P are defined with their speed,
their length and their viscosity (with the air temperature, for a dimensional value)
