# Add sourced Anopheles coluzzii flight numbers and a like-for-like mapping of our dimensionless values (#217)

## Why

The 2026-11-24 lab meeting asked what our dimensionless wingbeat, chord and Reynolds number
correspond to in a real mosquito (#217, tracked in #222). `docs/future-work.md` §1 answers with a
placeholder table:
- its only measured kinematics are male *Culex* (Bomphrey 2017, mislabelled *Aedes*, #201), not our
  target species *Anopheles coluzzii* (#79);
- reduced frequency is named there but defined nowhere in the repo;
- the repo's one Re formula (`compute_reynolds`) has never been evaluated on a real wing, so there
  is no like-for-like comparison.

#192 ended in `stop`, and #204 decides whether a corpus is regenerated. A sourced comparison says
whether a realistic configuration belongs in a regenerated corpus, and how far our kinematics are
from the mosquito's, including the unrealistic stroke reversal (#142).

## What changes

- **New page `docs/mosquito-flight-scale.md`.** It is the single home of the sourced values, the
  stated definitions and the comparison. It holds:
  - a sourced-inputs table. Every *A. coluzzii* value has its source, page or file locator, and a
    flight-state tag. A value that no source prints reads "unknown" with the reason; no value is
    borrowed from another species. The tag is a flight state, or `CFD model`, `estimated` or
    `assumption`;
  - the two definitions (design D1), stated before any comparison and evaluated by the same
    functions on both sides;
  - a comparison table, a matched-configuration row and its validity caveat;
  - a stroke-reversal section that quantifies how our reversal differs from the measured mean
    wingbeat (Dryad database S2), with the conditional parts marked;
  - a `notes` block of planform cross-checks, and caveats.
- **Derived numbers are generated, not hand-typed.** Every derived number sits in a generated block
  rendered from a new module, following the `tests/_bench_readme.py` pattern. A test requires each
  committed block to equal its rendering, and drift tests prove that every input reaches the
  blocks.
- **New module `src/mosquito_cfd/flight_scale.py`.** It holds pure functions (air viscosity,
  stroke speed, Re under both definitions, reduced frequency, both planforms, the S2 wingbeat, and
  the computed `comparison`, `matched_point` and `reversal_summary`), the
  `SOURCED` registry, and `MODULE_INPUTS`. It reads its constants at call time.
- **New committed fixture: Muijres's Dryad database S2.** It is 1.3 KB, CC0, with its sha256
  pinned. Database S1 (38 MB) is not committed. Its wing-length summary is transcribed into
  `SOURCED`, with the file's sha256 and a field locator.
- **`docs/future-work.md` §1.**
  - The placeholder table is replaced by a generated four-row headline block and a link to the page.
  - "What would answer it" becomes the answer, as the page's keeping-current rule asks; anything
    unresolved stays an open sentence.
  - The CHORD wording changes from "maximum (root) chord" to "maximum chord, at mid-span".
  - The intro's "numbers quoted here are copies" sentence names the page as the source for §1.
- **Pointers instead of restated numbers:**
  - a link from `docs/force_surrogate/roadmap.md`, with a one-line banner on its "Verified source
    numbers" table saying it holds *Culex* numbers;
  - links from `examples/prelim_sweep/README.md` and `examples/prelim_sweep_fine/README.md`;
  - a pointer in `examples/settling_check/DECISION.md`, replacing "still to be sourced";
  - a pointer in the `src/mosquito_cfd/force_surrogate/constants.py` comment on "f\* = 1.0 ~
    717 Hz";
  - the "maximum chord at the wing root" docstring in `geometry/parametric_planform.py` is corrected;
  - a `docs/CHANGELOG.md` entry.

## Impact

- **Affected specs:** new capability `mosquito-flight-scale`. No existing requirement changes.
  `force-surrogate`'s F_ref and `R_GYRATION` are read, not modified.
- **New files:**
  - `src/mosquito_cfd/flight_scale.py`;
  - `tests/test_flight_scale.py`, `tests/test_flight_scale_blocks.py` and
    `tests/_flight_scale_blocks.py` (design D11);
  - `tests/fixtures/muijres_2017/` (S2 `.mat` and a README with its sha256);
  - `docs/mosquito-flight-scale.md`.
- **Modified files:**
  - `docs/future-work.md`, `docs/force_surrogate/roadmap.md` and `docs/CHANGELOG.md`;
  - `examples/prelim_sweep/README.md`, `examples/prelim_sweep_fine/README.md` and
    `examples/settling_check/DECISION.md` (pointer only);
  - `src/mosquito_cfd/force_surrogate/constants.py` (comment only);
  - `src/mosquito_cfd/geometry/parametric_planform.py` (docstring only).
- **Read-only dependencies:**
  - `force_surrogate.sweep.compute_reynolds` and `build_kinematic_grid`, and
    `force_surrogate.constants`;
  - `tests/_spec_claims.py` (`number_tokens`, `format_like`);
  - `tests/fixtures/van_veen_2022/README.md` (sha256 table, test oracle);
  - the committed `tests/fixtures/van_veen_2022/wing_geometry_DB.mat`;
  - `examples/prelim_sweep/sweep_manifest.json` (test oracle).
- **Tests that must keep passing:** `tests/test_t4_stale_claims.py`, whose anchors are on
  future-work.
- **Nothing breaking.** No solver, Docker, CI, dependency, corpus, deck or run-metadata change.
- **Out of scope** (new follow-up issues are drafted in task 6.1; #201 and #142 are existing
  issues):
  - stale real-mosquito claims elsewhere:
    - `openspec/specs/arbitrary-geometry/spec.md` ("600 Hz exactly"; "Re 100–300");
    - `openspec/specs/force-surrogate/spec.md` ("Aedes-anchored");
    - `examples/heaving_ellipsoid/` ("φ₀ = 39°", which is a total read as a half-amplitude);
    - `openspec/project.md` ("Aedes");
  - the #201 relabel;
  - the marker tip-pinning offset in `R_GYRATION` (design D1);
  - a realistic configuration for #204;
  - insect-like reversal kinematics (#142, whose Option 3 input is noted there).
