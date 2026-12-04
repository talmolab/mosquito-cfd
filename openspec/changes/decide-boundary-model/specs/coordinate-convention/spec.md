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

The live docs, effective specs and tests SHALL NOT use the retired term for the y-periodic box. That
term is the pattern listed in `tests/test_boundary_docs.py`.

These three decks are exempt by name, so that no pinned or identity-checked deck is edited:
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
