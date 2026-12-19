# Fruit fly proving ground: a CFD-trained force surrogate in the MuJoCo flight loop — design

**Date:** 2026-12-08
**Status:** Draft for approval. This is an umbrella design. Each stage below becomes its own
OpenSpec change (`openspec/changes/<id>/`) and goes through `/review-openspec` and approval before
implementation. Where a stage's OpenSpec change and this file disagree, the change wins.

Evidence labels used here: **read** means taken from a paper, repository source or repository
landing page on 2026-12-08. **Not run** means nothing was executed. Nothing in this document has
been run. Since stage 0 (`add-fly-data-inventory`), each paper value is named here by its entry in
the fly registry, whose value, unit and locator are on `docs/fly/sourced-values.md`, and each
answered question by its finding id in `examples/fly_data/findings.json`. Stage 0b's checks
are running, and their results are on `docs/fly/loader-checks.md`.

## Intent

Show, on the fruit fly, that a surrogate trained on CFD can supply a virtual animal's aerodynamic
forces inside a reinforcement-learning loop: with the physics of the CFD, at a cost the loop can
afford. The fruit fly is a proving ground. The method is meant to extend to the mosquito and to
other virtual animals, and to physics that quasi-steady formulas leave out.

**The claim, in three parts.**

1. The CFD reproduces measured wing forces for fly wingbeats. The comparison with measured forces
   waits on the Database S1 authors' answer and the Melis force unit; until then the published
   revolving-wing CFD is what remains to compare against.
2. The surrogate reproduces the CFD at a small fraction of its cost.
3. A flight controller trains with the surrogate in the loop at a usable speed.

Flying more like a real fly than the existing hand-tuned model is a bonus, not a requirement. It
can only appear in manoeuvres where quasi-steady models are wrong, and it is reported whichever
way it comes out.

**Why the fly.** It is the only animal for which all of these are public (read):

- A hand-tuned baseline: the `flybody` flight model (Vaxenburg et al. 2025, Nature,
  doi:10.1038/s41586-025-09029-4) uses MuJoCo's ellipsoid fluid model on each wing with five
  coefficients (`flybody_fluidcoef_blunt_drag_code`, `flybody_fluidcoef_slender_drag_code`,
  `flybody_fluidcoef_angular_drag_code`, `flybody_fluidcoef_kutta_lift_code`,
  `flybody_fluidcoef_magnus_lift_code`), tuned until hovering was stable.
- Real free-flight trajectories: body-pose clips of *Drosophila hydei* from Muijres et al. 2014
  and 2015 (`flybody_flight_clips_total`, half of them mirrored copies), packaged by flybody
  (figshare doi:10.25378/janelia.25309105, GPL 3.0+).
- Measured robot forces for fly wingbeats: the robotic-wing data in Muijres et al. 2014 (Science
  344:172, Database S1, journal supplement), for modulated model wingbeats rather than the clips'
  own (`muijres_s1_force_set_count`), and in Melis, Siwanowicz & Dickinson 2024 (CaltechDATA
  doi:10.22002/aypcy-ck464, CC0; robot runs of one wing, `melis_robot_run_count`). The Melis
  robot wing is made of hinged panels; whether the runs record a commanded camber is open
  (`melis_robot_commanded_camber`).

## Goals

- A fruit fly flight task in `vnl-playground` on the MuJoCo Warp backend that reproduces the
  flybody baseline.
- A force-injection path in that task: a JAX network writes each wing's aerodynamic force and
  moment every physics step, with MuJoCo's own fluid force on the wings switched off.
- A measured answer to "is a per-step network fast enough?", before any new CFD is spent.
- A written surrogate interface (inputs, outputs, frames, units, rate) that the loop defines and
  the CFD side builds to.
- CFD of one rigid, fly-shaped wing replaying measured kinematics, compared with the robot forces
  against thresholds fixed before the runs.
- A training set and a surrogate that cover wingbeats which change from beat to beat, at several
  body air speeds.
- A final comparison of the fly flying on the CFD surrogate against the fly flying on the
  hand-tuned model.

## Non-goals

- Two-wing or wing-plus-body CFD. Each wing is treated as isolated (see "Assumptions").
- A flexible or cambered wing. It is the planned second physics target, not part of this design.
- Field surrogates and flow-field validation. No public PIV of a fly wing was found; the Morley
  et al. 2012 head PIV is of a loudspeaker field around a wingless fly and cannot validate wing
  aerodynamics.
- Wing-generated sound or antennal sensing.
- Methods that differentiate through the physics. The Warp backend has no automatic
  differentiation (read).
- Any change to the mosquito work order (boundary model, #204, change 2), which continues
  separately, or to existing corpora. New runs go alongside existing ones.

## Anti-goals

These would make the project a failure even if every piece runs.

- A surrogate too slow to train with.
- A realism claim the evidence does not support. If the two flies are indistinguishable, the
  write-up says so.
- Aerodynamics counted twice (surrogate plus MuJoCo fluid force on the same wing).
- A controller trained where the surrogate has no training data, without anyone noticing.
- Breaking the existing walking tasks in `vnl-playground`.

## Constraints

- **Backend.** MJX-JAX has only the inertia-box fluid model; the ellipsoid model needed for the
  baseline exists on MJX-Warp and CPU MuJoCo (read). The fly imitation task in `vnl-playground`
  already defaults to `mujoco_impl="warp"`.
- **Platform.** The pinned JAX CUDA extras are Linux-only and Warp needs an NVIDIA GPU, so the
  loop work runs on Linux or WSL2 (read).
- **Rate.** flybody flight's physics step (`flybody_physics_timestep_paper`) gives about 92 steps
  per wingbeat at its wingbeat frequency (`flybody_wingbeat_frequency_paper`). A per-step
  surrogate is evaluated twice per physics step, once per wing.
- **Versions.** The stack pins MuJoCo and MJX 3.11.0 and Warp 1.14.0; upstream is at 4.1 and
  MuJoCo Playground has moved its main line to PyTorch (read). This design stays on the pinned
  versions.
- **The fly model as cloned.** `fruitfly_fast.xml` in `vnl-playground` (`c154805`) has the wing
  meshes, the wing fluid and inertial geoms and the air density and viscosity, but the six wing
  joints are commented out and there are no wing actuators, no wingbeat pattern generator and no
  flight task. The wing fluid geoms set no fluid shape, so MuJoCo's ellipsoid model is off for
  the wings (`vnl_wing_fluidshape_code`). The existing fly imitation task's step
  (`vnl_fly_imitation_sim_dt_code`) is four times flybody's flight step, so flight needs its own
  finer substep loop. Units are centimetre-gram-second (`vnl_gravity_code`).
- **The solver.** Our IAMReX fork takes three sinusoidal wingbeat parameters and one elliptical
  wing. Time-series kinematics is the pending #142 work, which is moving to the upstream parallel
  variant through a collaboration that has not yet replied.
- **Species.** The flight clips and the Muijres forces are *D. hydei*; the body model and the
  Melis data are *D. melanogaster*. flybody already tracks hydei clips with the melanogaster body.
- **Licences.** The flybody datasets are GPL 3.0+; the Muijres 2014 supplement has no open
  licence. Neither is redistributed from this repository.
- **Repository rules.** Each stage is an OpenSpec change with the review gate; surrogate results
  are compared over at least five seeds; thresholds are fixed before the runs they judge.
- **Schedule.** There is no deadline (user, 2026-12-08).
- **Cluster runs follow the existing runbook.** `.claude/commands/submit-cluster-sweep.md`,
  `openspec/runai-dev-workflow.md` and `openspec/specs/runai-cluster-skill/spec.md` already hold
  the rules, and they apply to fly runs unchanged:
  - the user's explicit go-ahead before the smoke run, before the full run, before overriding any
    committed default, and before acting on the mid-run check in either direction;
  - a live image digest, never a remembered one;
  - the worst-case configuration run first, and checked through the acceptance gate, before the
    rest;
  - a check after the first two or three runs finish, not at the end;
  - a new stability pilot whenever geometry, grid or kinematic range changes. The fly wing and
    fly kinematics change all three, so no mosquito pilot result transfers.

  The runbook and its scripts are written for the two 27-configuration mosquito corpora (corpus
  names, per-configuration hours, deadline arithmetic). Stage 3's proposal extends them to fly
  decks; it does not submit around them. No CFD budget has been set, so each stage that spends
  cluster time states its measured pilot cost in its proposal. (Extending the runbook instead of
  writing a second one is my call.)

## Approaches

Three were considered.

**A. Loop first, with a stand-in surrogate (chosen).** Build the flight task and the
force-injection path before any new CFD. The first injected model is a small network trained to
copy MuJoCo's own ellipsoid fluid force, so the fly should fly the same with it as with the
built-in model. That is a pass/fail test of the plumbing and a speed measurement. The CFD track
runs alongside and its surrogate swaps in at the end. Trade-off: two tracks at once, and work in a
repository other people use.

**B. CFD first.** Solver changes, validation, training runs and surrogate, then integration.
One track, all in this repository. Trade-off: whether the surrogate's inputs and speed suit the
loop is discovered last, when changing them means regenerating runs.

**C. First surrogate from measured robot forces, no CFD.** Fastest route to a fly flying on a
learned force model. Trade-off: the Melis runs (`melis_robot_run_count`) of one wing in still
fluid with no body motion are thin,
and it skips the CFD-to-surrogate method this project exists to prove.

**Chosen: A** (user, 2026-12-08). The claim rests on the surrogate being fast enough for the loop
and general enough to extend. A tests speed first and lets the loop define the interface.

## Design

### How the surrogate plugs in

The surrogate is a single-wing model called twice per physics step, once per wing. The right
wing's inputs are mirrored into left-wing convention and its outputs mirrored back. Inside the
flight task's step function, each physics step:

1. Read each wing's orientation and angular rate relative to the thorax, and the body's linear
   and angular velocity.
2. Build each wing's input: its recent motion, held in a rolling history in the environment
   state, plus the air velocity at its hinge caused by body motion.
3. Evaluate the network. It returns the aerodynamic force and the moment about the hinge, in a
   frame attached to the wing.
4. Rotate to world axes, write to that wing body's `xfrc_applied`, and step the physics.

MuJoCo's fluid force is disabled on the wing geoms and kept elsewhere. MuJoCo continues to supply
wing and body inertia, joints, actuators and gravity. The CFD supplies aerodynamic force only
(pressure, viscous and added-mass effects together); the wing's own inertia is not in it.

`track-mjx` trains on the task with PPO, unchanged. The surrogate's weights are fixed during
controller training.

### Assumptions

- **The wings do not affect each other, and the body does not affect the wings.** A later
  two-wing CFD run compared with the mirrored single-wing sum would measure this
  (`docs/future-work.md` §6, step 3).
- **Training runs represent an isolated wing.** The current CFD domain is periodic along the
  span, so each run includes a copy of the wing. Stage 3 states which boundary model it uses and
  why, taking the outcome of the boundary-model work (#247/#248) into account.
- **Body rotation enters through the air velocity at the hinge** in the first version. A wing
  sweeping through air that the body's rotation has changed along the span is approximated by
  that one velocity. Stage 4 says how this is tested or bounded.

### The wing

The CFD wing is built from the outline of the fly model's wing mesh
(`xmls/assets/wing_left_membrane.obj`) and uses the model's hinge position, so the CFD and the
virtual fly share one wing. Stage 3 also records how that outline compares with the robot wings
the forces were measured on, because the validation compares against those.

### Stages

Stages 1 and 2 (the loop) and stage 3 (the CFD) proceed in parallel after stage 0. Stage 4 needs
both.

**Stage 0. Data in hand.** Download and inspect the Muijres 2014 Database S1, the Melis deposit
and the flybody flight set. Record, from the files themselves, what each holds: variables, units,
frames, sampling, counts. Resolve the open items listed under "Not yet confirmed". Start the fly
registry and verify every paper value this document quotes. See "Rules for data, numbers and
tests". Stage 0 is split in two OpenSpec changes:

- **0a, `add-fly-data-inventory`:** the sources manifest, a generated data inventory of what each
  file holds, the registry with recorded second reads, and findings on the open items. No data
  content and no PDF is committed, whatever the licence.
- **0b, `add-fly-data-loaders`:** a tested loader for each source, planned from the 0a
  inventory, with each convention confirmed by reproducing something published; unit conversion;
  frames and sampling read from the data.

**Stage 1. Flight task on Warp (`vnl-playground`).** Port flybody's flight imitation task:
restore the wing joints and actuators, the wingbeat pattern generator, the reward and the
reference clips, with the built-in ellipsoid fluid model and flybody's coefficients. Done when a
trained controller tracks the flybody test clips with errors comparable to the paper's
(`flybody_flight_median_position_error`, `flybody_flight_median_orientation_error`), with the
tolerance on "comparable"
fixed in the stage's proposal, and the walking tasks still pass.

**Stage 2. Injection path, parity and speed (`vnl-playground`).** Add the per-step injection
described above. Train a small stand-in network to copy the ellipsoid fluid force on a wing. Done
when:

- per-step force and moment from the stand-in agree with the built-in model within a stated
  tolerance over the states a flying fly visits;
- rollouts under a fixed controller stay within a stated distance of the built-in rollouts over a
  stated horizon;
- throughput with injection is measured against throughput with the built-in model, with batch
  size and hardware recorded.

The output that matters most is the **surrogate interface specification**: inputs, outputs,
frames, units, non-dimensionalisation, history length and evaluation rate, written down and
versioned. If per-step evaluation is too slow, this stage is where the fallback is chosen (for
example, evaluating at the control rate, or predicting a stretch of the force trace at once).

**Stage 3. CFD of a fly wing against measured forces (this repository).** Time-series wing
kinematics with all three angles; the fly wing from the mesh; the domain and boundary choice;
the mapping between the fly's physical units and the solver's dimensionless ones through the
Reynolds number and reduced frequency. Replay the Muijres 2014 steady and manoeuvre wingbeats and
compare forces with the robot measurements. Stage 3 compares forces only: the point the torques
are taken about is unresolved (see the stage 0 gate below). The comparison with measured forces
waits on the Database S1 authors' answer and the Melis force unit; until then the published
revolving-wing CFD is what remains. Thresholds, the components graded and the
beats compared are fixed before the runs. How time-series kinematics reaches the solver (the
upstream route chosen for #142, or a narrower change in our fork) is decided in this stage's
proposal.

**Stage 4. Training runs (this repository).** Single-wing runs whose wingbeat changes mid-run, at
several inflow speeds. The ranges are chosen from the wing motions and body speeds that the
stage 1 and 2 controllers actually visit, so coverage follows use. Each changing run has matched
runs that do not change, so history effects are separable from ordinary beat-to-beat drift. Cost
is estimated from a pilot before the full set is submitted.

**Stage 5. Surrogate (this repository).** A model built to the stage 2 interface, trained on
stage 4. Judged on held-out runs against a per-component CFD uncertainty, over at least five
seeds, with a quasi-steady model as the comparison. It ships with a check that reports when an
input lies outside the training range. Output: weights plus the interface specification version
they satisfy.

**Stage 6. Swap in and compare.** Train the controller with the CFD surrogate injected. Report,
against the stage 1 baseline: training throughput; body-tracking error on the test clips; and how
close the controller's wing motion is to the measured wing motion for the same manoeuvres, which
is the measurement most likely to separate the two aerodynamic models. Report how often the
controller left the surrogate's training range.

### Gates, fallbacks and rules across stages

All of these are my calls, for the user to correct.

- **Speed bar.** "Usable" means training throughput with injection is no worse than half the
  throughput with the built-in fluid model, at the same batch size on the same GPU. Stage 2
  reports the measured factor. Missing the bar triggers the stage 2 fallback, before stage 4
  designs any runs.
- **Stage 0 is a gate, with fallbacks.**
  - If Database S1 has no usable robot force traces, stage 3 validates against the Melis runs
    with the least commanded camber and against published fruit fly wing CFD (van Veen et al.
    2019, doi:10.1098/rsif.2019.0118), and says plainly that the measured comparison is weaker.
    **Outcome:** Database S1 holds robot force and torque traces (`muijres_s1_force_sets_exist`),
    divided by fly weight and by fly weight times wing length (`muijres_s1_force_scaling`). The
    traces are present and normalised. Stage 0b's checks mapped the stored wing angles onto
    the Table S1 convention (`muijres_s1_angle_definitions`) and recomputed the robot's operating point from the robot
    papers as reports. Whether the robot wing's own inertial and gravitational forces were
    removed stays unresolved (`muijres_s1_force_inertial_and_gravity_subtraction`): the
    frequency-series report names no cause, so the question goes to the authors. Under the agreed
    rule, this fallback is taken unless the authors explain the series. The point the torques are
    taken about is unresolved too (`muijres_s1_force_reference_point`), so stage 3 compares forces
    only. The robot's wing outline is compared later in stage 0b and stays unresolved
    (`muijres_robot_wing_outline`). The fallback's Melis half waits on stage 0b too: the Melis
    supplement and code scale the robot with different constants
    (`melis_robot_scaling_disagreement`), and the scaling in the data files, the force frame, the
    force unit, the commanded camber and the source of the wing's outline are unresolved
    (`melis_robot_scaling_in_data_files`, `melis_robot_force_frame`, `melis_robot_force_unit`,
    `melis_robot_commanded_camber`, `melis_robot_wing_planform`). So no
    Melis run is used, and the least-cambered runs are not chosen, until stage 0b has settled
    these. If the Melis runs also stay unusable, stage 3 compares against the published wing CFD
    alone and says so; the van Veen data are in hand with force traces
    (`van_veen_2019_available`, `van_veen_2019_force_traces`).
  - If no source pairs wing and body kinematics for the test clips, stage 6 drops the wing-motion
    comparison and the realism bonus is reported as untested. **Outcome:** Database S1 and
    Whitehead et al. 2022 pair wing and body kinematics in free flight
    (`paired_wing_body_free_flight`), but which Database S1 sequence each flybody clip comes from
    is not stated (`flybody_clips_map_to_muijres_sequences`). The gate is held open, not failed
    (user, 2026-12-14): stage 0b (`add-fly-data-loaders`) matches each evasion clip to its
    Database S1 sequence; the wing-motion comparison stays for the evasion clips if the match
    holds, and this fallback is taken only if it fails. The saccade clips' source data are not in
    hand, so they have no recorded wing motion to compare against.
- **Stage 1 is not a hard gate at paper-level error.** A stable fly that tracks the clips, with
  its errors reported, unblocks stage 2. Stage 6 compares against whatever baseline stage 1
  achieved under the same training setup.
- **Stage 3 is a hard gate.** If the CFD misses its thresholds, stages 4 to 6 wait for a
  diagnosis.
- **Two wing outlines, each for one job.** The forces were measured on the robot's wing, and the
  surrogate will stand in for the virtual fly's wing (the mesh in the fly model). These are not
  the same outline.
  - Validation runs (stage 3) simulate the robot's wing outline with the robot's kinematics. Then
    a disagreement with the measurement is the CFD's, not a difference in wing shape.
  - Training runs (stage 4) simulate the virtual fly's wing outline, because that is the wing the
    surrogate replaces in the loop.
  - One extra run puts both outlines through the same kinematics, to show how much the outline
    alone changes the forces.
- **Operating point.** Training runs sit at the virtual fly's own Reynolds number and reduced
  frequency (the model's wing, air properties and wingbeat frequency). Validation runs sit at the
  robot experiment's. Reynolds number is not a surrogate input in the first version.
- **No force scale at swap-in.** If the fly cannot support its weight on the CFD surrogate, the
  wingbeat pattern generator and actuator gains may be retuned, and the changes are reported. The
  surrogate's output is never multiplied by a fitted factor, and body mass is not changed.
- **Out-of-range inputs** during stage 6 training are logged and penalised in the reward, so the
  controller is not rewarded for exploiting extrapolation.
- **One top-up round is planned.** If the stage 6 controller leaves the training range often,
  add runs where it went, retrain the surrogate once, and repeat stage 6. A second miss is
  reported, not chased.
- **`vnl-playground` changes are additive.** Flight gets its own model file and task; the walking
  model and tasks are not edited.
- **Controller comparisons use at least five seeds per aerodynamic model** in stage 6, because a
  single reinforcement-learning run cannot separate the two models from seed noise. Stage 1
  measures what one controller run costs.

### Rules for data, numbers and tests

Required by the user (2026-12-08): plans must match the data actually in hand, tests must be in
place, and literature numbers must be quoted accurately, so that nobody has to search the
repository for mistakes later. The mechanisms below are my proposal for meeting that. They reuse
what `openspec/specs/mosquito-flight-scale/spec.md` already enforces for the mosquito.

**Plans follow the data.**

- The implementation plan written after this design covers stage 0 only. Stages 1 to 6 are
  planned after stage 0 finishes, from its inventory.
- The inventory is generated by a script from the downloaded files (variable names, shapes,
  units as stated in the file, sampling, counts) and records each file's SHA-256. It is not
  written from a paper's description of the data.
- A later proposal may rely only on fields that appear in the inventory. If a stage needs
  something the inventory lacks, that is a finding that changes the stage, not a gap to fill
  with an assumption.

**Every number has one home and a locator.**

- Each literature value is one entry in the fly registry: value, unit, source from an allowlist,
  a locator (page, table, figure, equation or file field), and a tag for species and condition
  (*D. hydei* or *D. melanogaster*; hovering, free flight, robot, model).
- A value is taken from the primary source. A value seen only in a paper that quotes another is
  tagged as secondary until the primary is read.
- A value is never borrowed across species, or from the robot to the animal, without a tag that
  says so.
- Where two sources disagree (the Melis supplement and its code already do), both values are
  entered with their locators. Neither is silently chosen.
- Before an entry merges, a second reader is given only the source and the locator, reports the
  value found there, and the two are compared.

**Numbers in pages are generated, not typed.**

- Fly pages and the numeric parts of proposals are rendered from the registry, with a test that
  the committed text equals the rendering and that every registry input reaches it.
- Other documents point to the fly page instead of restating its numbers.

**Loaders are tested against physics, not only against themselves.**

- Each loader pins its input by hash and has tests for units, frames and sign conventions.
- Each convention is confirmed by reproducing something published before the data is used: for
  example, a value read from a named figure, or mean vertical force over hovering wingbeats
  against body weight within a stated band.
- Where a licence forbids committing the file, the test reads it from outside the repository,
  and reports a visible skip with the reason when it is absent.

**Tests come first and are shown to be able to fail.**

- Each stage's proposal lists its tests before its tasks, and implementation is test-first.
- Each guard is run against a seeded error to show it fails, not only read.

### Where things live

- **Proposals.** Every stage's OpenSpec change lives in this repository, including the two
  stages whose code is in `vnl-playground`, which has no OpenSpec setup (user, 2026-12-08). Those
  changes name the `vnl-playground` pull request and commit they describe.
- **Flight task, injection path and stand-in.** Pull requests to `vnl-playground`, aimed at being
  merged to its main branch and reviewed by its maintainers (user, 2026-12-08). Stage 1 and
  stage 2 are separate pull requests.
- **CFD, training runs, surrogate training and the data inventory.** This repository, exporting
  weights and the interface specification. (My call.)
- **Downloads** go outside both repositories; nothing with a restrictive licence is committed.

### Keeping fly values apart from mosquito values

All of this is my call. The repository already has a pattern for real-animal numbers: the
registry `SOURCED` in `src/mosquito_cfd/flight_scale.py`, where each *Anopheles coluzzii* value
carries its source, locator and tag, and the page `docs/mosquito-flight-scale.md` is generated
from it. The fly follows the same pattern in its own namespace, and nothing of the mosquito's is
edited.

| What | Mosquito (unchanged) | Fly (new) |
|---|---|---|
| Sourced animal and robot values | `src/mosquito_cfd/flight_scale.py` | `src/mosquito_cfd/fly/`, its own registry with its own value class `FlyValue` (`SourcedValue` is not reused, so `flight_scale.py` is not edited) |
| Decks, runs, corpora | `examples/prelim_sweep*`, `examples/boundary_pilot`, ... | `examples/fly_*` |
| Specs | `openspec/specs/mosquito-flight-scale`, ... | new capabilities named `fly-*` |
| Pages | `docs/mosquito-flight-scale.md`, ... | `docs/fly/`, numbers generated from the registry |
| Small fixtures | `tests/fixtures/<source>/` | `tests/fixtures/<source>/`, where the licence allows |

- **Shared code takes the animal's values as arguments.** Force extraction, surrogate training
  and the comparison bench are reused. Where one of them reads a mosquito constant from a module
  today, the fly's proposal adds a parameter whose default is the present behaviour, with a test
  that the mosquito outputs do not change.
- **Units are converted in one place.** The fly model is in centimetre-gram-second and the solver
  is dimensionless. The fly registry stores each value in the unit the source prints; one module
  (stage 0b) converts to the model's units and to solver units.
- **Existing guards are checked first.** Some tests scan the tree for species and grid-anchor
  wording. The first fly proposal lists which guards its new files fall under and shows they
  still pass.
- **The package and repository keep their names.**
- **Separate worktrees.** The fly work is done in its own git worktree on its own branches, and
  does not edit files owned by the mosquito work.

## Corrections from stage 0

Stage 0 (`add-fly-data-inventory`) entered every paper value this document quoted into the fly
registry, each with a locator and a second read. The numbers themselves matched: flybody's five
fluid coefficients, its physics step, its clip count, its two median tracking errors, the
imitation task's step and the Melis run count. What changed is what some of them describe, and
one claim:

- **The flybody clips.** The total (`flybody_flight_clips_total`) counts four sets: evasion and
  saccade trajectories, each with a mirrored copy. Half the clips are reflections, not separate
  flights. The clips hold body position and orientation only, no wing angles
  (`flybody_clips_have_wing_angles`).
- **The Muijres 2014 forces.** This document said Database S1 had measured forces "for those
  wingbeats", meaning the clips'. It has robot forces for modulated model wingbeats in three
  series, not for the recorded sequences (`muijres_s1_force_sets_exist`,
  `muijres_s1_force_set_count`). Stage 3 replays those wingbeats; the comparison with their
  measured forces waits on the authors' answer and the Melis force unit, and until then the
  published revolving-wing CFD is what remains.
- **The Melis robot wing.** This document called it cambered, bent by a commanded amount. The
  supplement describes panels joined by hinge lines; whether the runs record a commanded camber
  is open (`melis_robot_commanded_camber`), so "the Melis runs with the least commanded camber"
  in the stage 0 fallback cannot yet be chosen.
- **The Melis scaling disagreement.** This document named wing radius, wingbeat frequency and
  viscosity. The wing length, the reference frequency and the air's viscosity differ between the
  supplement and the code; the oil's viscosity agrees (`melis_robot_scaling_disagreement`).
- **The fly model's wing fluid.** This document said the wing fluid default carries no ellipsoid
  coefficients. It sets no fluid shape at all, so the ellipsoid model is off for the wings until
  stage 1 sets it (`vnl_wing_fluidshape_code`).
- **The van Veen download** is in hand, with force traces (`van_veen_2019_available`,
  `van_veen_2019_force_traces`).

## Decided by the user

- Fruit fly first, as a proving ground for a method meant for other animals (2026-12-08).
- The claim is speed and extensibility; realism is a bonus (2026-12-08).
- Approach A (2026-12-08).
- The mosquito work continues separately, in files owned by the mosquito work.
- First physics target: single-wing forces under changing kinematics, with body air speed as an
  input. Proposed by me and accepted ("yes makes sense").
- One single-wing surrogate, mirrored for the second wing. Proposed by me and accepted.
- No deadline (2026-12-08).
- Plans must match the data in hand, appropriate tests must be in place, and literature numbers
  must be quoted accurately (2026-12-08).
- OpenSpec changes for all stages are kept in this repository; the `vnl-playground` work aims to
  be merged to its main branch (2026-12-08).

## Left to the builder

- Network architectures, history length, and whether the surrogate predicts per step or per
  stretch of a beat, within what stage 2 measures.
- Tolerances for stage 1 and 2 parity, fixed in those stages' proposals.
- The sampling design for stage 4.
- Whether to move the stack off its pinned versions; the default is no.

## Not yet confirmed

- That a JAX network writing `xfrc_applied` every step works under `jit`, `vmap` and `scan` with
  the Warp backend. The fields are wired through in source; not run.
- Whether MJX-JAX silently falls back to the inertia-box model when given ellipsoid parameters.
- Which Database S1 sequence each flybody clip comes from, and the clips' length unit
  (`flybody_clips_map_to_muijres_sequences`, `flybody_clip_scale`). Stage 0b settles both.
- Whether the wing outline in Database S1 is the robot's, and how the Muijres 2014 robot wing is
  defined (`muijres_robot_wing_outline`, `muijres_robot_wing_planform`). The article's refs 25
  and 29 are in hand; ref 29 bases its robot wing on a *D. melanogaster* planform
  (`dickson_2010_robot_wing_planform`), and whether the 2014 robot used it is not stated.
- About which point the Database S1 torques are taken, and whether the robot wing's inertial and
  gravitational forces were removed (`muijres_s1_force_reference_point`,
  `muijres_s1_force_inertial_and_gravity_subtraction`). Stage 0b's checks did not settle either;
  both are questions for the authors.
- The Melis robot wing's outline, whether its runs record their scaling constants and camber,
  and the frame and unit of its forces (`melis_robot_wing_planform`,
  `melis_robot_scaling_in_data_files`, `melis_robot_commanded_camber`,
  `melis_robot_force_frame`, `melis_robot_force_unit`). Stage 0b settles the last four from the
  robot code.
- Drosophila body inertia values from primary sources (`drosophila_body_inertia_source`).
- Which physical direction each Table S1 angle's sign stands for: forward or back for the
  stroke, up or down for the deviation, pronation or supination for the rotation. The
  checks match the stored angles to the table's signs, not to directions.
- Which world axis the Database S1 body quaternion takes as up. `s1_body_pitch` assumes
  the world z axis is up and the body x axis points forward; another convention would
  change the reading it chooses.

Resolved in stage 0, each by its finding:

- The flybody flight zip holds no wing angles (`flybody_clips_have_wing_angles`); its clips are
  *D. hydei* (`flybody_clip_species`); the baseline wingbeat pattern is a recorded pattern of
  hovering *D. melanogaster* and is in hand (`flybody_wingbeat_pattern_source`,
  `flybody_wingbeat_pattern_data_in_hand`).
- Database S1 holds body and wing kinematics for each sequence and robot forces for three
  series of modulated wingbeats, normalised by body weight (`muijres_s1_body_kinematics`,
  `muijres_s1_wing_kinematics`, `muijres_s1_sequence_count`, `muijres_s1_force_sets_exist`,
  `muijres_s1_force_set_count`, `muijres_s1_force_frame`, `muijres_s1_force_unit`,
  `muijres_s1_force_scaling`, `muijres_s1_filtering_and_averaging`, `muijres_s1_wing_side`,
  `muijres_s1_time_base`); it gives one body mass for all sequences
  (`muijres_s1_body_mass_per_sequence`).
- The Melis supplement and code disagree on their scaling constants
  (`melis_robot_scaling_disagreement`).
- Database S1 and Whitehead et al. 2022 (Cornell eCommons doi:10.7298/6jdx-1j29) hold wing and
  body kinematics together in free flight; the Maya et al. 2023 sources in hand are PDFs with no
  kinematics files (`paired_wing_body_free_flight`).
- The van Veen et al. 2019 deposit is in hand, with force traces (`van_veen_2019_available`,
  `van_veen_2019_force_traces`).

Resolved in stage 0b so far:

- How the Database S1 wing angles map onto the Table S1 convention (their signs, zeros and
  units) and which reading of the body quaternion matches the printed pitch
  (`muijres_s1_angle_definitions`), by the checks on `docs/fly/loader-checks.md`.

## Data still to find

What stage 0 could not get, what each item holds up, and what goes ahead without it. Asking an
author for data is the user's decision; none of these items blocks stage 0b. Sources in
hand but not yet read for their numbers (the robot papers' wing size, frequency and oil, and the
hovering studies `fry_2005_paper` and `berman_wang_2007_paper`) are stage 0b's and stage 3's
work, not listed here.

- **The Melis et al. 2024 main text** (`melis_2024_nature_main_text`, not obtained: the journal
  copy needs a subscription; the preprint `melis_2024_preprint` and the supplement are in hand).
  Holds up: checking the preprint's wording and figures against the published article. Goes
  ahead without it: every Melis value and statement in the registry comes from the
  supplementary files (the supplement and the reporting summary) or the robot code, not
  from the main text.
- **The recording behind flybody's baseline wing pattern.** The paper calls it hovering
  *D. melanogaster* kinematics and cites `dickson_2008_paper` and `fry_2005_paper`, a study of
  hovering flight that is in hand (`flybody_wpg_results_citations`, `fry_2005_recorded_flight`);
  the pattern in hand matches, by a check by hand, the file the fmech code names
  (`fmech_default_wing_kinematics_file`, `flybody_wingbeat_pattern_data_in_hand`), converted to
  radians with two columns swapped and negated and one offset by a constant; but no source says
  which recording the file holds (`fmech_wing_kinematics_origin`,
  `flybody_wingbeat_pattern_source`). Holds up: saying in stage 1 which flight the pattern is.
  Goes ahead without it: stage 1 plays the pattern as flybody does, and the pattern itself is in
  hand (`flybody_wingbeat_pattern_data_in_hand`).
- **The saccade study's wing data.** Muijres et al. 2015 is in hand but names no data deposit
  (`muijres_2015_data_deposit`); only its authors could provide it. Holds up: comparing wing
  motion for flybody's saccade clips, part of stage 6's realism bonus. Goes ahead without it:
  the evasion clips through Database S1 (`flybody_clips_map_to_muijres_sequences`), the
  surrogate pipeline of stages 1 to 5, and the speed claim.
- **The wing angles behind the flybody paper's Fig. 2e.** The paper compares its model's wing
  motion with real flies' only qualitatively (`flybody_wing_trajectory_comparison`), and its
  clips hold no wing angles (`flybody_clips_have_wing_angles`); only its authors could provide
  them. Holds up: only the fallback, if stage 0b cannot match the evasion clips to Database S1.
  Goes ahead without it: everything else; the gate stays held open until that match runs.
- **The Melis robot wing's outline** (`melis_robot_wing_planform`), from the authors or the
  robot's design files. Holds up: the Melis half of the stage 3 fallback, with the other open
  Melis findings. Goes ahead without it: the fallback compares against the van Veen CFD alone.
- **A primary measurement of the fly's body inertia** (`drosophila_body_inertia_source`), for
  a literature search. Holds up: calling the model's body inertia measured. Goes ahead without
  it: stage 1 compiles the flybody model and uses the values MuJoCo computes from its mesh and
  masses.
- **The question for the Database S1 authors.** Were the robot wing's own inertial and
  gravitational forces removed from the force and torque traces, how was each frequency level
  scaled to fly units, and about which point are the torques taken? Refs 25 and 29 of Muijres et
  al. 2014 each describe a sensor that measures the yaw torque only
  (`elzinga_2012_robot_torque_sensor`, `dickson_2010_robot_torque_sensor`), and stage 0b's
  frequency-series report names no cause (`muijres_s1_force_inertial_and_gravity_subtraction`,
  `muijres_s1_force_reference_point`). Holds up: the comparison with the Database S1 forces, and
  the torques. Goes ahead without it: stage 3 takes the Database S1 fallback and compares forces
  only.
