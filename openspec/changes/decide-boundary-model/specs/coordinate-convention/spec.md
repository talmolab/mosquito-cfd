## MODIFIED Requirements

### Requirement: Wing geometry, kinematics, and deck are expressed in the new convention

The flapping-wing geometry and kinematics SHALL be re-oriented to the new convention: `wing.vertex`
span along **y** (chord in x, wing flat in the x–y body plane), regenerated via `generate-wing-planform`
with a new **span-axis parameter** (the generator currently hard-codes span along z and cannot emit
span-along-y; the default SHALL preserve the current span-z behaviour), not hand-edited; `WingKinematics.H` composing rotation so **pitch `α` is about the span** and
**stroke `Rz(φ)` is about the lab vertical z, perpendicular to the span**; and
`inputs.3d.validation` using pressure-outflow in x (chord) and z (vertical/lift) and **periodic in
y (span)**, with the domain widened in z and the hinge coordinates updated for the span-along-y
geometry.

The boundary conditions of every flapping-wing deck SHALL be described only in the
`## Boundary model` section of `docs/coordinate-convention.md` (capability
`flapping-wing-boundary-model`).

The first paragraph of this requirement, and the scenario "Deck uses a y-periodic span with z
outflow", describe `examples/flapping_wing/inputs.3d.validation` as committed. That deck is not the
boundary model for new decks, which is the requirement "Decided boundary model".

The live docs, effective specs and tests SHALL NOT use the retired term for the y-periodic box. That
term is the pattern listed in `tests/test_boundary_docs.py`.

These three decks are exempt from the retired-term rule by name, so that no pinned or
identity-checked deck is edited. (This is a different list from the decks that predate the
boundary decision, in the requirement "New flapping-wing decks use the decided box".)
- `examples/flapping_wing/inputs.3d.validation`, which is sha256-pinned to `run_metadata_t2a.json`;
- `examples/flapping_wing/inputs.3d.convergence_medium` and
  `examples/flapping_wing/inputs.3d.convergence_fine`, which `flapping-wing-grid-convergence`
  requires to equal the validation deck except for `amr.n_cell`.

#### Scenario: Regenerated geometry has span along y

- **Given** the regenerated `examples/flapping_wing/wing.vertex`
- **When** its marker extents are measured
- **Then** the span (largest extent) runs along **y**, the chord runs along x, and the wing is flat in
  the x–y body plane (consistent with the hinge/root), matching the documented convention

#### Scenario: Deck uses a y-periodic span with z outflow

- **Given** the rewritten `examples/flapping_wing/inputs.3d.validation` (the committed deck is *already*
  periodic in y with a z wall and x outflow — the change is z-wall→outflow, not "z-wall→periodic")
- **When** its geometry/BC keys are inspected
- **Then** `geometry.is_periodic` is periodic in **y** only (retained, now coinciding with the span),
  `ns.lo_bc`/`ns.hi_bc` are pressure-outflow in x and **z** (z changed from wall → outflow), the domain
  is widened in z for lift clearance, and the hinge coordinates place the span along y — so the span-tip
  is no longer adjacent to a wall

#### Scenario: The retired term is absent from live docs, effective specs and tests

- **Given** every path from `git ls-files -z`, skipping files that contain a NUL byte and decoding
  the rest as strict UTF-8 (a decode error fails the test), except:
  - `openspec/changes/**`;
  - `openspec/specs/**`, which is replaced by the effective text (live plus active deltas, from
    `tests/_spec_claims.effective_text`) of each capability that has a directory under
    `openspec/specs/` or that an active change adds;
  - `docs/CHANGELOG.md`;
  - `tests/test_boundary_docs.py`;
  - the three exempt decks
- **When** each is searched case-insensitively with the pattern `infinite[\s\-‐-―_]*span`
- **Then** there is no match
- **And** the same search finds the term in a temporary positive-control file and in each of the
  three exempt decks, which proves they are exempt by name and not by accident

## ADDED Requirements

### Requirement: Decided boundary model

The boundary model for new flapping-wing decks SHALL be the one decided by the pre-registered pilot
of the change `decide-boundary-model` (#247, #248). The record is
`examples/boundary_pilot/DECISION.md`. The outcome is `DECIDED`, with the tag `confirmed`, and the
choices are y `isolated`, z `outflow_current` and x `current`: no periodic axis, and pressure
outflow (code 2) on every face.

The production box is x [0, 8], y [-4, 8], z [0, 8], 64 × 96 × 64 cells at dx = 0.125. Its deck
keys, with the wing's position and pivot, are:

```boundary-decided
geometry.prob_lo = 0. -4. 0.
geometry.prob_hi = 8. 8. 8.
geometry.is_periodic = 0 0 0
ns.lo_bc = 2 2 2
ns.hi_bc = 2 2 2
particle_inputs.x = 4.0
particle_inputs.y = 2.0
particle_inputs.z = 4.0
particle_inputs.hinge_x = 4.0
particle_inputs.hinge_y = 0.5
particle_inputs.hinge_z = 4.0
```

The cells are cubic: at a grid spacing dx, `amr.n_cell` is 8/dx, 12/dx and 8/dx.

**What the decision rests on.** The limits are listed in `DECISION.md` under "What the pilot does
not establish", and are not restated here. Two of them bound this requirement:
- every pilot run used the coarse grid (dx = 0.125), so applying the box to a finer grid is an
  assumption, not a result;
- the box was measured for one wing (`examples/flapping_wing/wing.vertex`, at the position and
  pivot in the block), two kinematics (stroke amplitude up to 70°, no deviation) and 4 wingbeats.
  A deck with another wing, wing position, pivot, a larger stroke amplitude or a longer run is
  outside that evidence. No test checks the kinematics or the run length of a deck.

No isolated box with a face closer to the wing than the production box's was tested. The y extent
is the reference box's, so a smaller isolated y extent may be enough.

The `## Boundary model` section of `docs/coordinate-convention.md` SHALL state the production box
label, `geometry.is_periodic = 0 0 0` and the code triple `2 2 2`, and SHALL contain the sentence
"New flapping-wing decks follow the requirement "Decided boundary model"".

#### Scenario: The requirement, the section, the report and the confirmation decks agree

- **Given** the effective text of this requirement, the `## Boundary model` section,
  `examples/boundary_pilot/pilot_report.json`, `examples/boundary_pilot/pilot_manifest.json`, and
  the decks `examples/boundary_pilot/decks/inputs.3d.CONFIRM_s55` and `inputs.3d.CONFIRM_val`
- **When** the one fenced block with the info string `boundary-decided` is parsed, and the
  sources are compared by a function of those five inputs
- **Then** each of the block's eleven keys equals the same key of both confirmation decks, as
  numbers
- **And** the block's extents, `geometry.is_periodic`, `ns.lo_bc` and `ns.hi_bc` equal the
  report's `production_box`; both decks' `amr.n_cell` equals the report's; and
  (`prob_hi` − `prob_lo`) / `n_cell` is 0.125 on all three axes
- **And** the block's pivot equals the manifest's `hinge`
- **And** the requirement states the report's `outcome` and `tag`, and each of the report's three
  choices as the axis followed by the label in backticks
- **And** the requirement and the section each contain, after collapsing whitespace, the label
  `production_box_label(report["production_box"])` (a function of `boundary_pilot_report.py`)
- **And** the section contains `geometry.is_periodic = 0 0 0` and `2 2 2`, both rendered from the
  report, and the sentence above. These, and the label, are looked for outside the section's
  tables (with or without leading pipes), fenced and indented code, and HTML comments (closed or
  not), inside a block quote as well as outside, so a table row for a new deck does not stand in
  for the statement
- **And** a key set twice in the block is refused
- **And** the effective text of "Wing geometry, kinematics, and deck are expressed in the new
  convention" names this requirement, which exists in the effective spec
- **And** a copy of any one source with one checked value changed fails, naming the source and
  the key: each of the block's eleven keys, each key of either deck, each key of the report's
  box, the manifest's `hinge`, the requirement's outcome, tag, choices and box label, and the
  section's label, two values and sentence

### Requirement: New flapping-wing decks use the decided box

Every flapping-wing deck SHALL be exactly one of three kinds: a deck that predates the decision,
a boundary-study deck, or a new deck that uses the decided box of the requirement "Decided
boundary model". The kinds are defined in the numbered list below.

A **flapping-wing deck** is a file tracked under `examples/` whose name contains `inputs.3d` and
which sets `particle_inputs.geometry_type = 4` on an uncommented line.
`examples/heaving_ellipsoid/inputs.3d.heaving_ellipsoid` is therefore not one. Decks outside
`examples/` (such as test fixtures), untracked decks, and a file whose name lacks `inputs.3d`, are
not covered by this requirement. Decks are read one `key = value` per line; a deck that sets its
keys another way (two on a line, or through an included file) is not recognised.

1. **A deck that predates the decision.** These keep their boundary keys. They are a closed list of
   72 decks, which SHALL NOT change (no deck added, none removed) without a change to this
   requirement. A path ending in `/` counts every deck below it, at any depth.

   | path | decks |
   |---|---|
   | `examples/flapping_wing/inputs.3d.validation` | 1 |
   | `examples/flapping_wing/inputs.3d.convergence_medium` | 1 |
   | `examples/flapping_wing/inputs.3d.convergence_fine` | 1 |
   | `examples/flapping_wing/inputs.3d.production` | 1 |
   | `examples/flapping_wing/inputs.3d.validation_v2` | 1 |
   | `examples/prelim_sweep/base_inputs.3d.validation` | 1 |
   | `examples/prelim_sweep/inputs/` | 27 |
   | `examples/prelim_sweep_fine/inputs/` | 27 |
   | `examples/prelim_sweep_fine_pilot/base_inputs.3d.fine` | 1 |
   | `examples/prelim_sweep_fine_pilot/inputs/` | 3 |
   | `examples/settling_check/coarse/` | 4 |
   | `examples/settling_check/fine/` | 4 |

   A deck under a listed directory beyond its count is refused even if it uses the decided box.
   The set of the 72 paths is pinned by its sha256 in `tests/test_boundary_docs.py`, so a listed
   deck cannot be swapped for another file under the same directory.
   A deck generated from a listed base deck is a new deck, not a listed one. The boundaries of the
   listed decks stay described by the section's table (scenario "Canonical section and links" of
   `flapping-wing-boundary-model`, and the table test in `tests/test_boundary_docs.py`).

2. **A boundary-study deck.** A deck that exists to measure a departure from the decided box. The
   paths are a closed list, which SHALL NOT grow without a change to this requirement:

   | path | study |
   |---|---|
   | `examples/boundary_pilot/` | the pilot of `decide-boundary-model` |

3. **A new deck**, which SHALL:
   - set each of the eleven keys of the `boundary-decided` block to the block's value, as numbers;
   - have cubic cells on the production box: `amr.n_cell` = 8k, 12k and 8k for a whole number k.

   A new deck also needs its row in the table of the `## Boundary model` section, as every
   hand-maintained deck does.

A later change that needs a deck with another box (a larger domain, or a control in an older box)
adds its path to list 2 in its own delta to this requirement.

#### Scenario: Every deck is listed, a study deck, or uses the decided box

- **Given** a checker that takes the tracked paths and a function that reads a path, so that
  synthetic decks are injected and nothing is written into the repository
- **When** it is given the repository's tracked files
- **Then** it reports no failure, and it finds 72 listed decks, with the count under each listed
  path equal to the table's
- **And** the test's own copy of each list equals the table parsed from this requirement, in both
  directions, and the listed counts sum to the stated 72
- **And** every listed path is a deck path of the section's table
- **And** with injected decks, each failure names the deck and exactly the conditions it breaks:
  - a deck that copies `inputs.3d.CONFIRM_val` under a new directory is accepted, and so is the
    same deck with `amr.n_cell = 256 384 256`;
  - a deck with `geometry.is_periodic = 0 1 0` and all codes 2 is refused for that key only;
  - a deck with code 4, and one with code 3, on each of the six faces in turn is refused for
    `ns.lo_bc` or `ns.hi_bc` only;
  - a deck with one extent moved by one cell, on each of the six faces in turn, is refused, at
    dx = 0.125 and at dx = 0.03125;
  - a deck with `particle_inputs.y` or `particle_inputs.hinge_y` changed is refused for that key;
  - a deck with `amr.n_cell = 64 64 64` on the production extents is refused as not cubic;
  - a deck that lacks any one of the eleven keys or `amr.n_cell`, or gives a key the wrong
    number of values or a value that is not a number, is refused, naming the key, without an
    unhandled error;
  - a key on a commented line is not read; when a key is set twice, the last value is used
- **And** a 28th deck under `examples/prelim_sweep/inputs/` is refused even when it uses the
  decided box, and removing one listed deck is reported
- **And** replacing one listed deck by a file of another name under the same directory is
  refused, because the set of listed paths no longer matches its pinned sha256
- **And** the 8, 12 and 8 of the cubic-cell rule equal the block's extents, and an `amr.n_cell`
  that is not three whole numbers written in digits only (so `inf`, `nan`, `64.0` and `6.4e1`)
  is refused, not an unhandled error
- **And** a tracked deck that cannot be read fails the check with its path
- **And** a deck under `examples/boundary_pilot/` is not checked, while the same deck under
  `examples/boundary_pilot_2/` is
- **And** a file named `inputs.3d.x` without `particle_inputs.geometry_type = 4` is not a
  flapping-wing deck, and one with the key commented out is not either
