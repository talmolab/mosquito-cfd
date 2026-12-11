## MODIFIED Requirements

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
   | `examples/production_settling/reference/` | the far-field reference runs (boxes `R`, `R2`, `R3`) of `add-production-box-settling` |

   A deck under a study path needs no row of the `## Boundary model` table. Which decks go
   under `examples/production_settling/reference/` is checked by that study's `decks --check`
   (`production-box-settling`).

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
- **And** a deck under `examples/production_settling/reference/` is not checked, while the same
  deck under `examples/production_settling/reference_x/` is checked, and a deck in another box
  under `examples/production_settling/decks/` is refused, naming the deck
- **And** the table test skips every deck under a study path, and only those: a deck under
  `examples/production_settling/reference/` needs no row of the section's table, while the
  same deck under `examples/production_settling/reference_x/` or
  `examples/production_settling/decks/` does
- **And** a file named `inputs.3d.x` without `particle_inputs.geometry_type = 4` is not a
  flapping-wing deck, and one with the key commented out is not either
