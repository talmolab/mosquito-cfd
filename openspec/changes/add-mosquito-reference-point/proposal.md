# Change: Define a mosquito reference point and pre-register a three-grid pilot at it

Advances #201, #237 and #79. Builds on #217 (`docs/mosquito-flight-scale.md`) and #242
(`fix-mosquito-anchor-claims`, change 1 of this work).

## Why

The page `docs/mosquito-flight-scale.md` shows that every corpus run is far from *Anopheles
coluzzii* flight: lower Re and lower k. Its matched configuration (φ₀ 21.33°, ν\* 0.02774 at
f\* 1.0) reproduces the mosquito's k and Re_L, but nothing can run at it today. The sweep never
writes ν\* into a deck, the point has no name in the code, and nobody knows whether the grid
resolves the flow at a viscosity 4.15× below the validated one. The page itself says "Grid
resolution there has not been checked".

There is also a latent defect. `generate_sweep(nu_star=...)` records the ν\* it is given in the
manifest, but `render_inputs` never writes `ns.vel_visc_coef`. A sweep generated at any ν\* other
than 0.115 would have a manifest that disagrees with its decks.

## What Changes

1. **ν\* reaches the deck** (design D1). `render_inputs` gains an optional `nu_star`
   (pass-through when omitted). `generate_sweep` always passes it, so the manifest's value is the
   solver's, and rejects a non-positive or non-finite ν\* before touching the output directory. At
   the default 0.115 the committed coarse and fine corpora regenerate byte for byte, and a new test
   shows the default is byte-neutral on the three corpus base decks.
2. **A named reference point** (D2): four literal constants in `force_surrogate/constants.py`,
   `MOSQUITO_REF_PHI_AMP_DEG = 21.33`, `MOSQUITO_REF_NU_STAR = 0.02774` (the matched point to four
   significant figures), `MOSQUITO_REF_F_STAR = 1.0` and `MOSQUITO_REF_PITCH_AMP_DEG = 30.0` (the
   maintainer's choice). A test requires them to equal the rounded matched point, so a corrected
   sourced value cannot move the point silently. Pilot files use the name `mref`, never a corpus
   configuration name.
3. **An equivalent-frequency table** on the flight-scale page (D3), a new generated block
   `frequency`. A deck frequency has a value in hertz only once a physical length ℓ for the deck's
   unit length and a fluid are chosen; the table states both choices and gives the rows of D3,
   the factor for the other natural choice of ℓ, and why the frequency axis is a Reynolds-number
   axis.
4. **One narrow exemption in the #242 guard** (D4): the frequency rule does not apply strictly
   inside that block of that page. Every other rule still applies there, and a stray, duplicated,
   reversed or unterminated marker fails the guard.
5. **A pre-registered three-grid pilot** (D5–D7): the reference point `mref` and the validated
   point `val`, each on the decided box at dx = 0.125, 0.0625 and 0.03125, all at
   `ns.fixed_dt = 2.5e-4`. The outcome (`AS_RESOLVED_AS_VAL`, `LESS_RESOLVED_THAN_VAL`,
   `INCONCLUSIVE` or `NOT_GRADED`) compares the two points' fine-grid GCIs of the |CF_normal| and
   |CF_chord| peaks in the half-strokes centred at τ = 1.5 and 2.0, by the rule of the
   `mosquito-reference-pilot` spec, fixed in `examples/mosquito_reference/PREREGISTRATION.md`. Two
   short fine-grid probes run first. The pilot has its own tooling, records, pins and freeze, as the
   boundary pilot did. **The runs are not part of this approval:** they need the maintainer's GPU go-ahead and wait until #204
   (`add-production-box-settling`) has finished with gh-04.
6. **Docs:** the page's matched block names the reference point and the pilot's stage; the
   force-surrogate roadmap's "Sweep design" links to the table (no value in hertz there), and its
   CC-7 note says ν\* now reaches the deck; `docs/future-work.md` §1 points to the reference point;
   `docs/coordinate-convention.md` gets the pilot's deck row and the scoped sentences approved by
   the maintainer (D8; #204's session told by the maintainer); the examples tree in
   `openspec/project.md`; CHANGELOG.

## Not in this change

- **Grid levels and any new corpus.** They wait for this pilot's outcome, for #204 and for #142
  (the kinematics input, on hold upstream). A future corpus goes alongside the existing ones,
  never over them.
- **ν\* in the dataset reader.** `dataset._extract_config` and the other definitions pinned by the
  boundary pilot and by #204 stay unedited. The manifest already carries `reynolds`.
- **No change to the IAMReX fork**, to any existing deck, corpus or run record, to any file under
  `examples/boundary_pilot/`, or to `kinematics_deviation_amp` (the solver ignores that key).
- **Reusing #204's tooling.** Its gated module is frozen and has no GCI grader (design D7).
- **Settling at the reference point.** The pilot grades the half-strokes centred at τ = 1.5 and 2.0
  and reports the drift to those centred at τ = 7.0 and 7.5; it does not establish a settling
  length (D5, assumptions).
- **Fixing any outcome in advance.** `LESS_RESOLVED_THAN_VAL` would mean a mosquito-scale corpus
  needs a finer grid or AMR; that is a later decision.

## Impact

- **Specs:**
  - `force-surrogate`, MODIFIED: "Reynolds policy holds ν\* fixed across the sweep";
    "Force-only input generation with minimal diff"; "Grid descriptions do not claim a mosquito
    anchor".
  - `mosquito-flight-scale`, MODIFIED: "The comparison and matched point are computed with caveats
    derived from the values"; "Generated blocks equal their rendering, and every input reaches
    them". ADDED: "The mosquito reference point is the rounded matched point"; "Equivalent
    frequency table".
  - New capability `mosquito-reference-pilot`.
  - No `coordinate-convention` delta: the pilot's decks are new decks in the decided box (D8).
- **Code:** `force_surrogate/sweep.py`; `force_surrogate/constants.py` (four new names only);
  `flight_scale.py` (`equivalent_frequency`); `tests/_flight_scale_blocks.py`; new
  `benchmarks/mosquito_reference.py`, `mosquito_reference_report.py`, `scripts/mosquito_reference.py`.
- **Tests:** `tests/test_force_surrogate_sweep.py`, `test_flight_scale.py`,
  `test_flight_scale_blocks.py`, `test_grid_anchor_claims.py`, `test_grid_anchor_tree.py`,
  `test_boundary_docs.py`; new `tests/test_mosquito_reference*.py`.
- **Data:** new `examples/mosquito_reference/` (decks, manifest, pre-registration, the A40 workflow
  manifest `cluster/fine_runs.yaml`, later the records); one line in `.gitattributes`.
- **Docs:** `docs/mosquito-flight-scale.md`, `docs/force_surrogate/roadmap.md`,
  `docs/future-work.md`, `docs/coordinate-convention.md`, `openspec/project.md`,
  `docs/CHANGELOG.md`.
- **Unchanged and checked:** every committed deck and manifest; `settling.py`,
  `boundary_pilot*.py`, `wing_convergence.py`; the definitions #204 pins.
- **Compute (PR 3 only, after the go-ahead):** about 16–19 h on gh-04, and about 34–44 h of A40
  time, probes included (design D6).
- **Delivery** (D9): PR 1 proposal; PR 2a-i ν\* in the deck; PR 2a-ii reference point, table and
  guard (independent of 2a-i); PR 2b pilot tooling (after 2a-ii); PR 3 runs and decision (after 2b
  and after #204 frees gh-04); archive PR.
