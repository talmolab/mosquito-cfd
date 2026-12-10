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
than 0.115 would therefore have a manifest that disagrees with its decks.

## What Changes

1. **ν\* reaches the deck.** `render_inputs` gains an optional `nu_star` (pass-through when
   omitted). `generate_sweep` always passes its `nu_star`, so the manifest's value is the
   solver's. `generate_sweep` rejects a non-positive or non-finite ν\* before writing. At the
   default 0.115 every committed deck and manifest stays byte-identical.
2. **A named reference point.** Four literal constants in `force_surrogate/constants.py`:
   - `MOSQUITO_REF_PHI_AMP_DEG = 21.33` and `MOSQUITO_REF_NU_STAR = 0.02774`, the matched point
     rounded to four significant figures;
   - `MOSQUITO_REF_F_STAR = 1.0`;
   - `MOSQUITO_REF_PITCH_AMP_DEG = 30.0`, the maintainer's choice on 2026-12-10.

   A test requires them to equal the rounded matched point, so a change to a sourced value
   cannot move the point silently. The decks and files built from them use their own name,
   `mref`, never a corpus configuration name.
3. **An equivalent-frequency table** on the flight-scale page, as a new generated block,
   `frequency`. A deck's frequency has a value in hertz only once a length ℓ for the deck's unit
   and a fluid are chosen. The table states both choices: ℓ = 0.99309 mm, so that the mean chords
   are equal, and air at 28.5 °C (USSA 1976). Under those choices:
   - the exact matched point gives 579.0 Hz, the measured frequency;
   - the reference deck point gives 579.06 Hz;
   - the validated point gives 139.68 Hz;
   - the corpus levels give 118.73, 139.68 and 160.63 Hz.

   The table also gives the factor (×1.1411) for the other natural choice of ℓ, which makes the
   maximum chords equal. It says that only the frequency-to-ν\* ratio and φ₀ set Re, and that k
   does not depend on frequency.
4. **The #242 guard gets one narrow exemption.** Its frequency rule forbids giving a deck
   frequency a value in hertz anywhere. The rule SHALL NOT apply strictly inside the generated
   `frequency` block of that one page, whose text a rendering test fixes. Every other rule still
   applies there. A stray, duplicated or unterminated marker fails the guard.
5. **A pre-registered three-grid pilot** (maintainer's choice on 2026-12-10: three grids at
   once). It has six runs: the reference point `mref` and the validated point `val`, each on the
   decided box at dx = 0.125, 0.0625 and 0.03125. It uses ν\* per kinematics,
   `ns.fixed_dt = 0.0005` and `ns.cfl = 0.6`. Coarse and medium runs cover 8 beats on gh-04;
   fine runs cover 2 beats on the cluster's A40.

   The outcome is `RESOLVED`, `UNDER_RESOLVED`, `INCONCLUSIVE` or `NOT_GRADED`. It is decided by a
   rule fixed in `examples/mosquito_reference/PREREGISTRATION.md`:
   - at beat 2, for both peak body-frame |CF_normal| and |CF_chord|, the reference point's
     fine-grid GCI (from the existing `wing_grid_convergence_3grid`) must not exceed
     max(the validated point's GCI on the same three grids, 5%);
   - both triples must be monotone.

   Settling, the Stokes-layer cells, beat 1 and cost are reported, not gated. The pilot has its
   own tooling, `benchmarks/mosquito_reference.py` (gated) and `mosquito_reference_report.py`,
   with records, pins and a freeze, as the boundary pilot did. **The runs are not part of this
   approval:** they need the maintainer's GPU go-ahead, and they wait until
   `add-production-box-settling` (#204) has finished with gh-04.
6. **Docs.**
   - The page's matched block names the reference point and the pilot.
   - The roadmap's "Sweep design" section links to the table and gives no value in hertz itself.
   - `docs/coordinate-convention.md` gets a deck-table row for `examples/mosquito_reference/decks/`.
   - CHANGELOG.

## Not in this change

- **Grid levels and any new corpus.** They wait for this pilot's outcome, for #204
  (`add-production-box-settling`) and for #142 (the kinematics input, on hold upstream). A future
  corpus goes alongside the existing ones, never over them.
- **ν\* in the dataset reader.** `dataset._extract_config` and the other definitions pinned by the
  boundary pilot and by #204 stay unedited during #204's freeze. The manifest already carries
  `reynolds`; a per-config ν\* column can follow later.
- **No change to the IAMReX fork**, to any existing deck, corpus or run record, or to
  `kinematics_deviation_amp`. The solver ignores that key, and the pilot decks leave it as the
  base has it.
- **Fixing any outcome in advance.** `UNDER_RESOLVED` would mean that a mosquito-scale corpus
  needs a finer grid or AMR. That is a later decision.

## Impact

- **Specs:**
  - `force-surrogate`, MODIFIED:
    - "Reynolds policy holds ν\* fixed across the sweep";
    - "Force-only input generation with minimal diff";
    - "Grid descriptions do not claim a mosquito anchor" (the exemption and the roadmap link).
  - `mosquito-flight-scale`, MODIFIED:
    - "The comparison and matched point are computed with caveats derived from the values";
    - "Generated blocks equal their rendering, and every input reaches them".
  - `mosquito-flight-scale`, ADDED:
    - "The mosquito reference point is the rounded matched point";
    - "Equivalent frequency table".
  - New capability `mosquito-reference-pilot` (six ADDED requirements).
- **Code:**
  - `src/mosquito_cfd/force_surrogate/sweep.py` (`render_inputs`, `generate_sweep`);
  - `force_surrogate/constants.py` (four new constants; no existing definition changes);
  - `src/mosquito_cfd/flight_scale.py` (`equivalent_frequency`);
  - `tests/_flight_scale_blocks.py`;
  - `tests/test_grid_anchor_claims.py` and `tests/test_grid_anchor_tree.py` (the exemption);
  - new `src/mosquito_cfd/benchmarks/mosquito_reference.py`, `mosquito_reference_report.py` and
    `scripts/mosquito_reference.py`;
  - new tests `tests/test_mosquito_reference*.py`.
- **Data:** new `examples/mosquito_reference/` (`PREREGISTRATION.md`, `README.md`, `decks/`,
  `mref_manifest.json`; records, report and `DECISION.md` in the results PR).
- **Docs:** `docs/mosquito-flight-scale.md`, `docs/force_surrogate/roadmap.md`,
  `docs/coordinate-convention.md`, `docs/CHANGELOG.md`.
- **Unchanged and checked:** every committed deck and manifest (byte-identical regeneration),
  `settling.py`, `boundary_pilot*.py`, `wing_convergence.py`, the definitions pinned by #204.
- **Compute (results PR only, after the go-ahead):**
  - gh-04: about 7.9 h for two coarse runs (0.65 h each) and two medium runs (3.3 h each);
  - A40: about 12 h for two fine runs (6.0 h each).

  These are estimated per cell from the boundary pilot's records (design D6).
- **Delivery:**
  1. PR 1: this proposal.
  2. PR 2a: ν\*, reference point, table and guard.
  3. PR 2b: the pilot tooling, pre-registration and decks.
  4. PR 3: the runs, records, report and decision.
  5. An archive PR.
