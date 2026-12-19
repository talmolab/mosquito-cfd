# Design: add-fly-data-loaders

The spec deltas state what each check does. This file says why, and what the exploration found.
It names checks by id and types no value from a source or a probe.

## Probes and pre-registration

Before this proposal, read-only probes ran on the same data the checks will read. The scripts
were in a session scratch directory, files were extracted into new empty directories, and
everything was read with `python -I`. Most tolerances in the spec were therefore set **after** a
probe and **before** the committed run; they are not blind. The disclosure, per check:

- **Probed in the spec's form and expected to pass:**
  - `s1_robot_steady_force_weight`, `s1_robot_kinematics_table_s1`, `s1_robot_frequency`,
    `s1_body_pitch` (the scalar-last reading);
  - `flybody_evasion_match`, `flybody_wing_pattern_from_fmech`;
  - `melis_ft_out_is_trace_minus_gravity`, `melis_time_base` (the code and supplement sets
    both agree with the probe);
  - `van_veen_span`;
  - `whitehead_grand_means`.
- **Probed in another form:**
  - `s1_robot_constant_offset`: the stroke means were fitted, but not with standard errors or the
    power law.
  - `s1_robot_torque_slopes`: approximately.
  - `melis_wingkin_derivatives`: correlation and ratio only, not the largest pointwise error the
    tolerance grades.
  - `melis_baseline_repeats`: the angle columns only.
  - `van_veen_force_coefficient`: as a hand calculation.
  - the `match` condition of `van_veen_planform_moments`: with a grid spacing taken from rounded
    differences, and graded against `∫x² dA`; the spec's own spacing rule and per-moment bar
    were not run.
  - `s1_fly_wing_angles`: only the deviation's shape was compared with Table S1's, not the
    candidate score.
  - `s1_robot_reynolds_reproduction`: by hand; the printed inputs give a value near, not equal
    to, the printed rounded one, which is why it is a report.
- **Not probed:**
  - `s1_settings_vs_print` (it grades the frame rate and time step only: the article prints no
    wing length or body mass), `s1_robot_operating_point`;
  - the `margin` condition of `van_veen_planform_moments`; its bar was set from the stored
    moments of the closest planform;
  - `flybody_clip_counts`, `flybody_reflection_pairs` (the velocity part), `flybody_timestep`;
  - `melis_camber_column`;
  - `s1_wing_outline_comparison`;
  - `whitehead_frame_rate`, `whitehead_angle_columns`, `whitehead_body_mass_formula`.

A check that is not probed may fail on correct data because its tolerance or definition is
wrong. A tolerance is not loosened after the data run without a new proposal, so such a failure
stops for the user. Three are likely to stop:
- `s1_fly_wing_angles`: the probe saw the fly's deviation differ in shape from Table S1's, and
  the deviation's reference is small, so its score, which bounds the whole candidate's, may
  exceed the bar;
- `van_veen_planform_moments`: one ellipse's stored chordwise moment is nearly zero, so its
  per-moment bar is tiny in absolute terms and was never probed;
- `whitehead_angle_columns`: its near-machine bar assumes the two fields hold the same values,
  which was not probed.

## What the exploration found

### Database S1 (`muijres_2014_s1`)

- **No unit strings.** The file's lengths, angles and times are inferred from their sizes and
  ranges. Until a check settles them (`s1_settings_vs_print` for time, the gate's unit factor
  for body positions), their basis names the new finding `muijres_s1_file_units`. The fly wing
  angles, the quaternion order and the steady-robot angles name `muijres_s1_angle_definitions`
  until the checks the spec's **Settles** lines name settle them. No source in hand prints the
  flies' mass, so that unit stays unresolved. Nothing grades `strokeplane_angle`, so its sign
  and unit stay on `muijres_s1_file_units` even if the angle-definitions finding is settled.
- **Time and spans.** Time zero is the camera trigger, not the article's motor-response
  alignment. Each sequence is one valid span starting at its own time, and the wing spans start a
  little before the body spans.
- **Robot sign.** The robot's angle arrays carry the opposite sign to Table S1 and to the fly
  data.
- **Convention checks.** The robot kinematics were driven from Table S1, and the robot's time
  base from the printed wingbeat frequency. `s1_robot_kinematics_table_s1` and
  `s1_robot_frequency` therefore confirm signs, units and time base, not the measurement.
- **The robot's force traces.** The robot papers (refs 25 and 29) describe a single-axis yaw
  torque sensor, and print no wing mass or density. This proposal assumes the 2014 robot is the
  robot of those papers; its geometry and oil are taken from them.
  - The frequency series is the evidence in hand. Stroke means of the vertical force and the
    pitch torque per frequency level can show whether the traces scale as an aerodynamic force
    alone would.
  - The probe found that they do not scale with the squared frequency ratio alone. A constant
    part, a power law and a drifting force coefficient all describe the series about equally
    well.
  - How the authors scaled each frequency level to fly units is not stated. That procedure decides
    whether a left-in wing weight would show as a constant at all.
  - `s1_robot_constant_offset` is therefore a report that names no cause. The finding stays
    unresolved, and the question goes to the authors.
  - Added mass is a fluid force kept by dynamic scaling, so it is not part of this question. Wing
    inertia averages to zero over a periodic beat and does not bias stroke means.
- **No subtraction recorded.** No field records a tare, an inertia subtraction or a torque
  reference point.

### flybody clips (`flybody_2025_figshare`)

- **The archive.** The zip holds the HDF5 clip set and `wing_pattern_fmech.npy`.
- **Clip frame.** Clip positions read as centimetres, from their size and the flybody code's
  comment on units; the statement `flybody_clip_position_unit` carries this, its note naming
  the lines that set a clip's position in the model unscaled. Each clip starts at the origin in
  x and y, rotated about the vertical so it starts heading along x.
- **The gate probe.** It matched every evasion original clip to one Database S1 sequence, one to
  one, with:
  - a common scale;
  - a pure rotation about the vertical;
  - the body half turn that takes Database S1's forward-right-down axes to MuJoCo's
    forward-left-up axes.

  `flybody_evasion_match` repeats this as a committed check with fixed tolerances.
- **Why the gate's rule is so exact.** The probe reproduced every clip only with the producer's
  exact arithmetic: its count rounds differently from the obvious formula on one clip, trailing
  samples hold the last value, the vertical offset comes from the raw samples, and an evenly
  spaced grid misses by far more than the tolerance. Resampled lengths are shared by several
  sequences, so length alone identifies nothing. The spec states each rule.
- **The wingbeat pattern.** `wing_pattern_fmech.npy` is fmech's `yan_1.txt` converted to
  radians, with the columns reassigned, signs changed and a constant added. Neither clone writes
  this transform, so `flybody_wing_pattern_from_fmech` searches the assignments and signs and
  records the offsets.

### Melis robot (`melis_2024_caltechdata`, `melis_2024_robofly_code`)

- **Runs.** Runs are named by muscle and by a step from baseline to maximum activity, not by
  wingbeat. Every step-1 run commands the same kinematics.
- **Gravity subtraction.** `FT_out` is the fast trace minus a slower replay's trace interpolated
  onto the fast time base. That removes gravity. The slow replay still carries part of the wing's
  inertial force and an aerodynamic force at a lower Reynolds number, so `FT_out` is not purely
  aerodynamic. The new finding `melis_robot_gravity_subtraction` says so.
- **Frame and camber.** The frame is the sensor's, and the robot code converts it to the wing
  frame. The camber column is recorded. Both become code statements. The statements leave out the
  code's own slips: an in-place change of `FT_out`, a mean where the paper says median, and a
  torque added where a force is meant.
- **Force unit.** The unit is inferred only from the code's arithmetic. The MATLAB code that
  converted raw counts is in neither the repository nor its submodules. So
  `melis_robot_force_unit` stays unresolved, the force arrays' basis says so, and no Melis run is
  used.
- **Time base.** The data's time base matches the code's constants, not the supplement's
  (`melis_time_base`).
- **Arrays the loader splits or leaves out.** Each force-torque array stacks three force rows on
  three torque rows, which differ in unit, so the loader returns them as two fields. The filter
  output's last six rows and the bias and filter-gain arrays are raw or internal quantities no
  source explains, and no check needs them, so the loader does not read them.
- **Rate columns.** The code reads only the time column and four angle columns of `wingkin_f`.
  Columns 7 to 12 match the time derivatives of columns 1 to 6 numerically, and columns 4 and 6
  (so also their rates) are zero, but no statement names them. Their unit therefore rests on
  `melis_wingkin_derivatives`, which needs the time base settled first and so calls
  `melis_time_base`.

### van Veen 2019 (`van_veen_2019`)

- **Wing motion.** The simulations are rigid wings revolving and pitching at constant rates,
  with forces read when the pitch reaches a set angle. They are not flapping wingbeats (new
  finding `van_veen_2019_wing_motion`). The design's "published wing CFD" fallback can only
  compare revolving-wing cases.
- **Moments.** The stored planform moments recompute from the planform points.
- **Force coefficient.** The printed coefficient reproduces only loosely, and only if the forces
  were made with unit fluid density, which no source prints. `van_veen_force_coefficient` is
  therefore a report.
- **Span.** The printed span is given to one digit. `van_veen_span` grades every planform at that
  precision and records each extent. One planform's extent stands apart from the others; the
  record shows it, and no cause is guessed. The span grades the points' unit and the spanwise
  sign, but nothing published says which way the chordwise `x` points, so that direction stays
  the file's own and is named as open; it matters for the sign of rotational forces in the
  revolving-wing fallback.
- **Duplicated points.** The `z = 0` layer holds every point twice. The probe rounded before
  taking unique points, so the loader snaps each coordinate to its axis grid first.
- **Rotational force.** One field, `rotational_forces/f_total`, varies in length where a
  3-vector is documented; the loader refuses it.

### Whitehead 2022 (`whitehead_2022`) and its article

- **What it holds.** A few example movies carry per-frame paired wing and body kinematics. The
  opto datasets hold phase-averaged wing kinematics and body accelerations per movie.
- **Stroke sign.** One wing's stroke is negated in `anglesBodyFrame` (`whitehead_angle_columns`).
- **Mass regressions.** The deposit's code applies Fry et al. 2005's mass and area regressions
  with the opposite sign of the constant term to the paper's print (`whitehead_body_mass_formula`).
  This is a question for the authors.
- **Inertia lead.** The code cites Cheng and Deng 2011 for its body moments of inertia, a lead
  for `drosophila_body_inertia_source`.

### Maya 2023 and the hover papers

- Maya et al. 2023 is available only as PDFs. Its printed counts, angle errors, frame rate and
  stroke-plane tilt become registry values.
- Fry et al. 2005 (Table 1) and Berman & Wang 2007 (Table 2) print hover values. These become
  registry values for stage 3.

## Downloads made before this proposal (2026-12-15)

- `melis_2024_code_submodules/` on the share: the submodules of `melis_2024_code` at the commits
  it pins (MIT). They hold no conversion code. Nothing in them is read, so they are not added to
  the manifest.
- `whitehead_2022_paper/` on the share: the published Whitehead article (Science Advances,
  doi:10.1126/sciadv.abo7461, CC-BY 4.0), as Europe PMC's full-text XML and supplementary zip.
  - The PDF routes refused automated download, so the main-text locators are sections, figures
    and paragraphs.
  - The article enters the manifest in PR 4b.

## Decisions

### Loaders return the file's unit; `units.py` converts

A loader that converted would be a second place where units change. Loaders return stored values
with their unit and basis, and every consumer converts through `units.py`.

### Roles

Each check states its role (`convention`, `cross-source`, `internal`, `report`) in its
definition, and the page renders it. So no hand-kept list says which checks are only convention
checks.

### A basis can be unresolved

Some units cannot be settled with the data in hand: the Melis forces, and any field whose check
fails. Rather than leave such a field out, its basis names the finding that would settle it.
`unit_of` refuses a field with such a basis, so no code treats its unit as known. When the
finding is settled, the basis test forces the basis to change in the same commit.

Files without unit strings (Database S1, flybody, van Veen, Whitehead) get one units finding
each, so a loader's first commit has an honest basis for every field: a `file:` basis requires
the file's own unit attribute. Fields no check grades (Database S1 torques and mass, flybody
velocities, van Veen forces, Whitehead accelerations) keep that basis, so those findings stay
open after this change.

A `check:` basis is accepted only on a field the check's definition lists as settled, so a
check cannot settle a field it never reads. The list is checked when the check is defined. Where
a check's settling depends on another check (the planform moments on the span, the Melis rates
on the time base), it calls that check and fails with it, so no rule outside the code says that
both must pass. Integer indices, labels and flags take the `index` basis: they have no unit.

### Angular and cyclic rates stay apart

The registry gives `Hz`, `fps` and `s^-1` one dimension, so an angular rate written `s^-1` would
pass as cyclic. That would put a factor 2π into a reduced frequency. The module therefore:
- reads the frequency's unit before converting;
- accepts only `Hz` or `kHz` in `reduced_frequency`;
- refuses angles and rates in `nondimensionalise`;
- never turns a cyclic rate into an angular one, or the reverse.

### Results of checks are committed, like the inventories

- **CI** checks the results file's form, its canonical serialisation, and that each record still
  matches its check's definition and code: kind, role, conditions, test, code digest, the
  registry values read and the input hashes. A code, tolerance or registry change therefore makes
  CI fail until the results are rewritten on the data. The digest covers `registry.py`, so every
  registry commit after the first records reruns the checks; a rerun that changes anything but
  the digest stops for the user.
- **Where the data is present,** a test rebuilds the results.
- **Why commit them.** Findings, which CI checks, can cite a result, and every check value lands
  on a generated page.
- **Order of commits.** Records land with everything that depends on them (`tasks.md`).

### Evidence and bases read reports differently

A finding may cite a `report` as evidence, because a person reads the values and writes the
answer. A loader basis may not, because a basis is checked by machine and only a pass settles a
unit.

### Candidates, not hidden choices

Where a convention is unknown (sign, unit, quaternion order, column assignment), the spec lists
the candidate readings, and the check evaluates each. The chosen reading must win by a stated
margin, so the data picks the convention and the spec fixes what counts as winning.

In `s1_fly_wing_angles` the phase origin is the stored stroke's maximum, so a stroke stored
reversed puts the origin at the true minimum. Even harmonics move the minimum away from half a
beat after the maximum, so a fixed half-beat shift would misalign it. The reference's start is
therefore a candidate, the maximum or the minimum of the Table S1 stroke, and the three angles
are graded together under one start. The deviation and rotation then decide between the two
starts even when the stroke alone could not. Only a wingbeat whose three angles all consist of
odd harmonics about zero looks the same either way, and the check then fails on its margin
rather than guess.

### Tolerances

The rules are:
- reproductions of a printed number use half its last printed digit, or its printed spread;
- relations inside one file use relative tolerances near machine precision;
- the gate check's limits sit far from both the probe's residuals and its second-best fits;
- a printed number that is a rounded design target (the robot papers' Reynolds number) is
  reported, not graded;
- candidate margins scale with each series' own size.

The spec states each value.

### Names

Check ids are `<source short name>_<what is checked>`. The short names are `s1`, `flybody`,
`melis`, `van_veen` and `whitehead`, and a check that compares two sources takes the first's.
Finding ids keep stage 0a's longer prefixes.

### Extraction once per session

The Melis and Whitehead archives are large. `extract_members` extracts only named members, and
the session fixtures share one extraction cache and one set of loaded results, removed at
teardown.

## Risks

- **Run time.** Three large archives are read in the data tests. The suite's time is measured
  against the baseline `tasks.md` fixes, with the stop point the proposal lists. New registry
  entries also lengthen the test of #279.
- **The Database S1 forces may not be usable as they are.** Then stage 3 takes the fallback,
  which is itself weaker than the design assumed: the van Veen cases are revolving wings, and the
  Melis runs wait on the force unit.
- **Checks that were not probed** may fail on correct data (see the disclosure). Each failure
  stops for the user.
- **The flybody wing mesh's origin is assumed to be its root.** The outline comparison orients
  the mesh's span axis by its origin and cannot tell an origin at the tip from one at the root;
  a tip origin would measure the second-moment radius from the tip. The comparison is a report,
  so this changes no unit or finding.
