# Correct the claims that the corpus kinematics are mosquito-anchored (#201, #237, #79)

## Why

The repo says the 27-configuration sweep grid is "*Aedes aegypti*-anchored" and that its stroke
levels "bracket Bomphrey's 39°". Both statements are wrong:

1. **Species.** Bomphrey et al. 2017 measured male *Culex quinquefasciatus*. The paper never
   mentions *Aedes* (#201).
2. **Amplitude.** Bomphrey's 39° ± 4° is a peak-to-peak stroke, so the half-amplitude is
   φ₀ ≈ 19.5°. The grid levels φ₀ ∈ {35, 45, 55}° are half-amplitudes: 70°, 90° and 110°
   peak-to-peak. They are above the measured stroke, not around it (#201, #237).

Five related claims are also wrong or unsupported:

3. **Frequency.** The docs equate f\* = 1.0 with 717 Hz. The time unit of these runs is
   ℓ²ν\*/ν, where ℓ is the physical length given to the deck's unit length (the simulated
   wing's maximum chord), ν the fluid's kinematic viscosity, and ν\* the deck's dimensionless
   viscosity (`ns.vel_visc_coef`). So ℓ, the fluid and ν\* fix it. ν\* = 0.115 was set from
   Re ≈ 100 at φ₀ = 70°; 717 Hz was never an input.
4. **Grounding ranges.** `docs/force_surrogate/roadmap.md` says the levels sit "within pre-APEX
   35–50°" and "600–800 Hz". The 55° level and the stated 825 Hz are outside those ranges, and
   their source is a file outside the repo.
5. **`arbitrary-geometry` spec.** "600 Hz exactly" gives no source. "Re is in the range 100–300
   for typical tip velocities" gives no tip-speed value or definition, does not say which chord,
   and gives ν without a temperature. Two scenarios give the period as 1/600 s, though every
   committed deck sets a dimensionless frequency (#237).
6. **`heaving_ellipsoid` references.** They write Bomphrey's stroke as "φ₀=39°" and attribute an
   *Aedes aegypti* wing geometry to van Veen et al. 2022 (#237, #79).
7. **Project goal and wing.** `openspec/project.md` says the CFD is validated against van Veen
   et al. 2022's "experimental data" for *Aedes aegypti*, and names that species for the wing.
   van Veen 2022 is a simulation study of the fruit fly and *Anopheles coluzzii*, the project's
   target species; our wing is a parametric ellipse (#79).

#217 (PR #231) sourced the real *A. coluzzii* numbers on `docs/mosquito-flight-scale.md`. This
change makes the rest of the repo agree with that page.

It is the first of two changes; the maintainer set this split on 2026-12-02. The second change,
not yet proposed, will let a sweep set the dimensionless viscosity ν\* per deck, define one
mosquito-like configuration, and propose a single run of it on the fine (256×128×256) grid. New
grid levels and any new corpus wait for #142 (the pitch waveform) and #204 (domain size and beat
count).

## What changes

Nothing about any simulation changes. The grid values, the committed decks and manifests, and both
corpora stay byte-identical.

- **BREAKING: constants renamed, values unchanged** (maintainer's decision, 2026-12-02).
  `AEDES_STROKE_AMP_DEG`, `AEDES_FREQUENCY_FSTAR` and `AEDES_PITCH_AMP_DEG` become
  `PRELIM_GRID_STROKE_AMP_DEG`, `PRELIM_GRID_FREQUENCY_FSTAR` and `PRELIM_GRID_PITCH_AMP_DEG`,
  after the `prelim_sweep` corpora they define. No alias is kept (design D1).
- **One home for the facts.** The "Sweep design" section of `docs/force_surrogate/roadmap.md`
  states once what the levels are, what Bomphrey measured, and why f\* has no value in hertz.
  `constants.py` and the two corpus READMEs say the levels are the project's own choices and
  link there. Every other mention only loses the species word (design D3).
- **Roadmap corrections**: the grounding column is replaced; the "pre-APEX" ranges and the
  "biological fidelity" clause are removed; the three Bomphrey rows of "Verified source numbers"
  are deleted in favour of the one statement, which cites the paper directly, and the section is
  retitled. The 3.0 mm wing length is dropped: the paper's text prints no wing length, and the
  sourced value is on the flight-scale page.
- **A guard**, in two test files, scans every tracked file and the effective specifications
  (design D4).
- **Known-answer tests**: the smallest peak-to-peak grid stroke against both measured strokes;
  every deck that prescribes wing motion sets a dimensionless frequency; the time-unit relation
  reproduces the mosquito's frequency at the flight-scale page's matched point (the
  configuration there that reproduces the mosquito's k and Re_L).
- **Spec deltas**:
  - `force-surrogate`: "Aedes-anchored kinematic sweep grid" is removed and re-added as
    "Preliminary kinematic sweep grid" (design D2); a new requirement, "Grid descriptions do not
    claim a mosquito anchor", specifies the home and the guard; the pilot and full-corpus
    requirements say "unmodified in behaviour", and the latter loses the species word.
  - `mosquito-flight-scale`: two requirements name the constants; identifiers only (6 places).
  - `arbitrary-geometry`: "Reference Kinematic Parameters" names the source that gives 600 Hz,
    says the values are deck-overridable fork defaults, and drops its Reynolds range for a
    pointer to the flight-scale page's definitions; the two period scenarios use the deck's
    frequency, and two scenarios of "Prescribed Sinusoidal Kinematics" name the deck's stroke
    and pitch amplitudes in place of 70° and 45°.
- **Project statements**: `openspec/project.md` (lines 5, 13 and 56) and `README.md:10` say what
  the CFD is checked against and name *Anopheles coluzzii* as the target species (design D3).
- **Other unsourced mosquito claims**: "3:1 matches mosquito wing AR"
  (`examples/heaving_ellipsoid/README.md`, `RESULTS.md`, `benchmarks/METHODS.md`) and "the
  literature the project validates against … Bomphrey" (`docs/coordinate-convention.md`) are
  reworded. The Bomphrey reference is deleted from the heaving-ellipsoid files and from
  `benchmarks/METHODS.md`, which cite nothing from the paper.
- **`docs/future-work.md` §1** says the corpus levels are the project's own choices, and its
  f\*-to-Hz sentence matches the roadmap's; **`docs/CHANGELOG.md`** gets an entry.

## What does not change

- No corpus is regenerated, changed or deleted. The grid is not redefined.
- No kinematics, deck, manifest, run record or solver change. The IAMReX fork is untouched (#142).
- `src/mosquito_cfd/force_surrogate/settling.py`, `examples/settling_check/PREREGISTRATION.md` and
  `examples/settling_check/generate_decks.py` are untouched: #192's records hash them, and #204's
  proposal freezes them. `examples/settling_check/DECISION.md` is read by the guard and not
  edited.
- `examples/heaving_ellipsoid/inputs.3d.heaving_ellipsoid` keeps its comment "Thin aspect ratio
  matching mosquito wing AR=3". The deck's hash is pinned by `run_metadata_t2b.json`, so the
  comment stays, a test records that it is deliberately untouched, and it goes in the follow-up
  draft.
- `openspec/changes/archive/` is untouched.
- `openspec/changes/add-apex-benchmarking/` is untouched (maintainer's decision, 2026-12-02). It
  uses 39° as a half-amplitude in its tip-speed and CFL arithmetic, so correcting it means
  recomputing its numbers. A follow-up issue is drafted for approval (tasks 9.1).
- The comments in `examples/flapping_wing/inputs.3d.production` ("Re = 100 (tip-velocity based)")
  and the "for APEX proposal" lines stay; they go in the follow-up draft.
- "van Veen / Bomphrey" as the name of the axis convention stays where it is a title or is
  pinned by a test or a deck hash (`examples/flapping_wing/RESULTS.md`, `figures/README.md`,
  three deck headers, two `geometry/` docstrings, the convention page's title). Only the
  convention page's opening sentence is corrected. The rest goes in the follow-up draft.
- Reynolds numbers quoted elsewhere without a definition ("Re≈100 at the 70° point" in the
  roadmap and `constants.py`) stay; follow-up draft.
- The existing `docs/CHANGELOG.md` entries are history and keep their wording.
- No GPU run and no cluster submission.

## Impact

- **Specs**: `force-surrogate`, `mosquito-flight-scale`, `arbitrary-geometry`.
- **Code** (identifiers, comments and docstrings only):
  - `src/mosquito_cfd/force_surrogate/constants.py`, `sweep.py`, `__init__.py`;
  - `src/mosquito_cfd/flight_scale.py` (`_corpus_grid`, `comparison`, `MODULE_INPUTS`);
  - `examples/prelim_sweep_fine/generate_full_corpus.py` (docstring);
  - `cluster/argo/scripts/submit_workflow.sh` (comment).
- **Tests**: new `tests/test_grid_anchor_claims.py` and `tests/test_grid_anchor_tree.py`; one new
  test in `tests/test_flight_scale.py`; renamed identifiers or docstrings in
  `test_force_surrogate_sweep.py`, `test_flight_scale.py`, `test_flight_scale_blocks.py`,
  `test_full_corpus_deck.py`, `test_submit_workflow_smoke_guards.py`.
- **Docs**: `docs/force_surrogate/roadmap.md`, `docs/field_surrogate/roadmap.md`,
  `docs/coordinate-convention.md`, `docs/future-work.md`, `docs/CHANGELOG.md`,
  `examples/prelim_sweep/README.md`, `examples/prelim_sweep_fine/README.md`,
  `examples/heaving_ellipsoid/README.md` and `RESULTS.md`, `benchmarks/METHODS.md`,
  `openspec/project.md`, `README.md`.
- **Generated pages**: the blocks of `docs/mosquito-flight-scale.md` and the `headline` block of
  `docs/future-work.md` must come out unchanged (they print values, not constant names).
- **BREAKING**: the three `AEDES_*` names disappear from
  `mosquito_cfd.force_surrogate.constants`. The package does not re-export them, and no code
  outside `src/` and `tests/` imports them.
- **The unmerged local branch `explore-surrogate-experiments`** changes nothing outside
  `experiments/` and `docs/superpowers/`, so the rename does not conflict with it. When it
  merges, the guard will scan its files. Two of them hold base64 data containing the genus
  letters, which is why the species rule matches whole words only; its `.npy` and `.npz` files
  are why those extensions are in the guard's binary list.
- **Overlap with #204** (`add-settling-domain-check`, awaiting approval): both edit
  `openspec/project.md`, `docs/field_surrogate/roadmap.md`, `docs/force_surrogate/roadmap.md`,
  `examples/prelim_sweep_fine/README.md`, `docs/future-work.md` and `docs/CHANGELOG.md`, in
  regions at least 15 lines apart except the changelog, where both add an entry at the top.
  Whichever merges second merges main in. The guard will scan #204's new files, and #204's
  planned edit to `examples/settling_check/DECISION.md` must keep the paragraph that says "total
  stroke"; #204 is told when PR 1 is pushed (tasks P.6).
- **Delivery**: three pull requests, as #230, #231 and #238 did: the proposal, the
  implementation, then the archive (design D7).
- **Issues**: advances #201, #237 and #79. #79's option of a real wing outline stays open.
