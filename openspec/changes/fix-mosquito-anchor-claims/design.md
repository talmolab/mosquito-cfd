# Design: correct the mosquito-anchor claims

## Context

### Why Bomphrey's 39° is peak-to-peak

The paper's text says only "amplitudes of just 39°±4°" and never defines "amplitude". Its Fig. 1
settles the question. The figure was read for this change on 2026-12-02; the pixel measurements
were made against the ±100° axis lines of panel c, on an 800-pixel copy (about ±1.2°).

1. **Fig. 1c** is, by its legend, "standardized stroke cycle kinematics from one individual
   (mean±s.d.; n=33 wingbeats)". Its stroke-angle trace (φ, red) runs from about +24° to about
   −19°: a range of about 43°. A half-amplitude of 39° would need a range of about 78°.
2. **Fig. 1d** draws each insect's stroke as one sector with its angle printed: mosquito 44°,
   fruit fly 140°, honeybee 91°, hawkmoth 116°. If these were half-amplitudes the fruit fly would
   sweep 280°. The text's 39° sentence ends by citing this panel. The 44° is within the reading's
   precision of the Fig. 1c range, so it is probably the same individual: the text says "We present one mosquito by way of
   example (M08; Fig. 1)".
   39° ± 4° is the mean ± s.d. the text reports for the mosquitoes measured; whether over
   wingbeats or over sequences is not stated.
3. **The "two chord lengths" sentence.** The text says the low amplitude means "the 75% radial
   position of the wing travels just two chord lengths between stroke reversals". The arc at
   0.75 R over a stroke Φ is 0.75 R Φ. Fig. 1d prints AR = 4.2 under the mosquito.
   - Φ = 39° (0.6807 rad): 0.5105 R, which is 0.5105 × 4.2 = 2.14 chords.
   - Φ = 78° (1.3614 rad): 1.021 R, which is 4.29 chords.
   Only the peak-to-peak reading gives two chords. This depends on AR being R/c̄ for one wing; the
   legend defines Re but not AR. If 4.2 were a two-wing aspect ratio the two readings would swap.
   van Veen's *A. coluzzii* model wing has R²/S = 3.89 on the one-wing definition, close to 4.2,
   which supports it. This item is corroboration; items 1 and 2 do not depend on it.
4. **Muijres et al. 2017**, p. 3758: "similar to Culex mosquitoes (Bomphrey et al., 2017),
   steadily flying unfed malaria mosquitoes operate at exceptionally low wingbeat amplitudes
   (Astroke=42 deg)", where A_stroke is defined peak-to-peak (p. 3755).

### Sources read

Every value below was read from its source for this change.

- **Bomphrey, Nakata, Phillips & Walker 2017**, *Nature* 544:92–95, doi:10.1038/nature21727. Full
  text from the Europe PMC API (`PMC5412966/fullTextXML`, fetched 2026-12-02, sha256
  `a4818ff5818b04e489a2767286b8f803cda259697a213653d4261d5b77fc6b78`); Fig. 1 from a local copy.
  - "…free-flight kinematics of male Culex mosquitoes (Fig. 1A-C) revealed that they flapped
    their wings at frequencies of 717 ± 59 (mean ± one s.d.) Hz and with amplitudes of just
    39°±4°, which is by far the smallest amplitude yet measured for any hovering animal, despite
    operating at similar scales to fruit flies (Fig. 1D)."
  - "the southern house mosquito (Culex quinquefasciatus, Say…)"; Methods: "Culex
    quinquefasciatus 'Muheza' strain".
  - "Aedes" and "aegypti" occur 0 times.
  - No wing length is printed in mm; it appears only as a plot (Extended Data Fig. 1c), which was
    not read.
  - Fig. 1a names the angles: stroke φ, pitch α, deviation θ.
- **Muijres et al. 2017** (*J. Exp. Biol.* 220:3751) and its supplement: A_stroke = φ_max − φ_min
  (p. 3755); 579 ± 38 Hz and 42 ± 5° (supplement Table S3, unfed females, aerial phase of the
  take-off, n = 29); 577 ± 41 Hz (p. 3759, n = 264 wingbeats). These are the values of the
  registry in `src/mosquito_cfd/flight_scale.py` (#217).
- **van Veen et al. 2022** (*J. Fluid Mech.* 936:A3): p. A3-9, "flaps its wings at 600 Hz during
  hovering flight (Muijres et al. 2017a)". Its species are *Drosophila hydei* and *Anopheles
  coluzzii* (pp. A3-4, A3-9, A3-10); p. A3-14 says the two planforms were "based on the wing
  morphology of a fruit fly and malaria mosquito". "Aedes" occurs 0 times.
- **The IAMReX fork** at the pinned `f93dc794` (read only):
  - `Source/WingKinematics.H:36-40`: defaults `frequency = 600.0; // Hz`, `stroke_amplitude =
    70.0; // degrees (±70° = 140° total)`, `pitch_amplitude = 45.0`;
  - `Source/WingKinematics.H:68`: `phi = phi_amp_rad() * std::sin(omega * time)`, so
    `kinematics_stroke_amp` is a half-amplitude; `:71`, pitch is `alpha_amp_rad() * cos(...)`,
    an oscillation about α = 0, where the chord lies in the horizontal stroke plane;
  - `Source/DiffusedIB.cpp:45-47` hold the effective defaults (600, 70 and 45), and
    `:1500-1502` parse the three deck keys.
- **The decks**: 74 tracked `*inputs.3d*` files. 73 set `do_prescribed_motion = 1`, and all 73 set
  `kinematics_frequency`: 22 at 0.85, 27 at 1.0, 23 at 1.15 and one at 0.1
  (`inputs.3d.production`). The 73 include one test fixture. The other file is the heaving
  ellipsoid's deck.

### Why f\* has no value in hertz

The decks are dimensionless. The unit length is the simulated wing's maximum chord (`CHORD = 1`),
and the density is 1 (`ns.fluid_rho = 1.0` in the base deck), so `ns.vel_visc_coef` is the
dimensionless viscosity ν\*. Give the unit length a physical length ℓ and the fluid a kinematic
viscosity ν. Then ν = ν\* ℓ² / t_u, so the time unit is t_u = ℓ² ν\* / ν, and a frequency in
hertz is f\* / t_u. Once ℓ and the fluid are chosen, ν\* fixes the time unit. ν\* = 0.115 came
from Re ≈ 100 at φ₀ = 70° (the base deck's comment, "For Re_eff = 100: ν* = V_tip* / Re", and
`VALIDATED_NU_STAR`, "Re~100 at phi=70"); no frequency in hertz entered.

Worked example, with ℓ set to the *A. coluzzii* maximum chord from the registry (0.9297 mm) and
air at 28.5 °C (ν = 1.5842 × 10⁻⁵ m²/s): t_u = 0.115 × (0.9297 mm)² / ν = 6.27 ms, so f\* = 1 is
about 159 Hz. Reaching 717 Hz at ν\* = 0.115 in air would need ℓ = 0.44 mm, about half the
*A. coluzzii* maximum chord. So the old equivalence was wrong, not just unsourced.

Which length ℓ is matched also matters, because the two planforms differ. At the flight-scale
page's matched point (the configuration there that reproduces the mosquito's k and Re_L:
ν\* = 0.02774 at f\* = 1), setting ℓ so that the mean chords are equal
(ℓ = c̄_mosquito / c̄_sim = 0.9931 mm) returns exactly the mosquito's 579 Hz. This is algebra:
matching k and Re_L makes f\* ν / (ℓ² ν\*) equal to f (c̄_mosquito / (ℓ c̄_sim))². Setting ℓ to
the mosquito's maximum chord returns 661 Hz. That is why the roadmap states the relation and no
number, and why a test pins the first case (D4).

## Decisions

### D1. Constant names: `PRELIM_GRID_*`

The maintainer chose a species-neutral rename with no alias (2026-12-02). The name ties the levels
to the corpora they define, `examples/prelim_sweep` and `examples/prelim_sweep_fine`:

| Old | New |
|---|---|
| `AEDES_STROKE_AMP_DEG` | `PRELIM_GRID_STROKE_AMP_DEG` |
| `AEDES_FREQUENCY_FSTAR` | `PRELIM_GRID_FREQUENCY_FSTAR` |
| `AEDES_PITCH_AMP_DEG` | `PRELIM_GRID_PITCH_AMP_DEG` |

Alternatives considered:
- `CORPUS_GRID_*`: ambiguous once a second corpus with different kinematics exists.
- `MOSQUITO_*`: repeats the false claim.
- `GRID_*`: says nothing about which grid.

A new kinematic set gets its own name; these names belong to the existing set.

### D2. Requirement title: REMOVED plus ADDED, not RENAMED

`tests/_spec_claims.py:173-176` raises `NotImplementedError` on a force-surrogate delta with a
`## RENAMED Requirements` section, and every test that loads the effective force-surrogate spec
would then error. So the delta removes "Aedes-anchored kinematic sweep grid" and adds "Preliminary
kinematic sweep grid" with the same three scenarios. Extending that guard to support RENAMED was
rejected: more code for one use.

What the added requirement drops from the removed one, on purpose: "biologically-anchored" and
"source-attributed constants (Bomphrey 2017)". In their place it requires species-free names and a
comment that says what the levels are.

### D3. One home for the facts

**Home**: the "Sweep design" section of `docs/force_surrogate/roadmap.md`, the document that
defines the grid. It carries the six statements listed in the `force-surrogate` delta, written as
two short paragraphs after the table, so that each value sits in a paragraph with its label:

- a lead and a table with a **Basis** column: stroke half-amplitude φ₀, "own choice"; f\*, "own
  choice; no value in hertz (below)"; pitch half-amplitude α₀, "centred on the validated
  α₀ = 45°". The peak-to-peak values are given as "twice the levels", not retyped;
- **What was measured**: Bomphrey's species, frequency and stroke (39° ± 4° peak-to-peak; the
  paper's word is "amplitude", and its Fig. 1c and 1d show the whole stroke), φ₀ ≈ 19.5°, and
  that every level's peak-to-peak stroke is larger than it and than the *A. coluzzii* stroke on
  the flight-scale page;
- **Why f\* has no value in hertz**: the time-unit relation, in words and with ℓ, ν and ν\*
  defined, and a pointer to the page's Re and k comparison. No f\* and no number in hertz share a
  paragraph.

**Elsewhere.**
- `constants.py` (the comment above the three constants) and the two corpus READMEs: one sentence
  that the levels are the project's own choices and half-amplitudes, and a link.
- `sweep.py`, `force_surrogate/__init__.py`, `generate_full_corpus.py`, `submit_workflow.sh`,
  `docs/field_surrogate/roadmap.md` and the test docstrings: the species word becomes
  "preliminary grid". Nothing is added.
- `docs/future-work.md` §1: one clause that the corpus levels are the project's own choices, and
  "Comparing f\* with Hz needs a chosen time scale" becomes a sentence saying that f\* has no
  value in hertz until a wing size and a fluid are chosen, which with the deck's dimensionless
  viscosity ν\* fix the time unit. The sentence about "the *Culex* numbers the repo used
  before" becomes "Bomphrey et al. 2017 measured male *Culex*, not *Anopheles*".

**History is not written into live docs.** What the old text claimed goes in the changelog entry
only. No statement is made about what anyone believed when the levels were chosen.

**Numbers.** Text written by this change uses integers and sourced values only, and writes no
ratio of grid stroke to measured stroke: the flight-scale page's generated blocks give the
comparison. `test_linking_doc_points_to_the_page_without_restating` fails on a derived decimal on
a line that mentions *Anopheles*, *coluzzii*, reduced frequency or Re_L. Checked against the
repo's `derived_values()`: 1.0, 2.8, 3.0, 3.89, 21.33 and 70.7 collide; 19.5, 0.85, 1.15 and
0.115 do not. So the f\* levels stay off lines that name *A. coluzzii*.

**Wording the guard requires.** The half-amplitude of Bomphrey's stroke is written only as
"φ₀ ≈ 19.5°", never as a division of 39°. The enclosure verb is not used, even negated: the
text says the levels are "above" the measured stroke. Bomphrey's measured frequency
(717 ± 59 Hz) is not written in a paragraph, row or list item that also names f\*.

**Notation.** In the roadmap and the two READMEs, every φ or α that means a stroke or pitch
amplitude becomes φ₀ or α₀: the home, the Reynolds-policy note, the baseline row, the PR table
row, the deck-name templates and the README summaries. The code name `φ_amp` stays. The time unit
is written "time unit" (t_u in this design), not T, which the specs use for the period.

**Removed, not relabelled:**
- the roadmap's "within pre-APEX 35–50° / 600–800 Hz / 30–60°" clauses and the `cfd-approach.md`
  citation;
- the clause "biological fidelity (Re co-varies with kinematics)" in the Reynolds-policy note,
  which is deleted: the parenthesis before it already says Re is a function of the inputs;
- the three Bomphrey rows of "Verified source numbers", whose Location column cites
  `openspec/changes/add-apex-benchmarking/timestep_cfl_analysis.md`, the file where the
  half-amplitude mistake originates, and the banner above them. Bomphrey leaves the section's
  `Citations:` line, since the home now cites it. The remaining rows are all this repo's values,
  so the heading becomes "Validated-baseline provenance (this repo's values)";
- in the provenance note, the stale anchor, the parenthetical saying RESULTS.md attributes the
  70° stroke to van Veen (it no longer does), and the sentence proposing a RESULTS.md
  clarification, which `examples/flapping_wing/RESULTS.md` already carries;
- the Bomphrey reference in `examples/heaving_ellipsoid/README.md` and `RESULTS.md` and in
  `benchmarks/METHODS.md:290`. None of the three cites anything from the paper.

**The heaving-ellipsoid van Veen reference.** That example does not use van Veen's axis
convention (its span is along z). It uses one thing from the paper: the added-mass fractions
(15% lift, 31% drag) quoted as a reference in the "T2b re-validation" section of `RESULTS.md`.
The `RESULTS.md` reference says that. `README.md` cites neither paper in its body, so both
bullets go, and with them the `## References` heading they would leave empty.

**Aspect ratio.** "3:1, matches mosquito wing AR" in `examples/heaving_ellipsoid/README.md:16`,
`RESULTS.md:24` and `benchmarks/METHODS.md:90` becomes "3:1 (span : maximum chord)", with a link
to the flight-scale page, which gives R²/S for this planform beside the mosquito's.

**Convention page.** `docs/coordinate-convention.md:8-10` says the convention matches "the
insect-biomechanics literature the project validates against" and cites both papers. The project
does not validate against Bomphrey, and Bomphrey's Fig. 1a defines angle names, not a wing frame.
New sentence: the wing reference frame (x chord, y span, z normal) is van Veen et al. (2022)'s
(§2.4, fig 1f), and the angle names (stroke φ, pitch α, deviation θ) follow Bomphrey et al.
(2017) fig 1a. van Veen writes the stroke γ and the pitch φ, as the page already notes. The
page's title and its other anchors stay. Elsewhere "van Veen / Bomphrey" remains the name of
the axis convention where it is a title or is pinned by a test or a deck hash (proposal, "What
does not change").

**Project statements (#79).** `examples/flapping_wing/RESULTS.md` and
`docs/aerodynamics_validation/roadmap.md` say what is checked: the literature drag of a sphere
(after a confinement correction), the self-consistency of a heaving ellipsoid, grid convergence
(reported, not graded), and van Veen's quasi-steady force model evaluated on our own
kinematics, graded on the normal-force peak magnitude. The chordwise force is reported and is
not explained by the model. van Veen et al. 2022 is a numerical study, so the current
"experimental data" is wrong too. The sites say that, each at its own length:
- `project.md:13` (goal 1): the four checks; that the last is a consistency check against a
  model, not against measurements; a pointer to the validation roadmap for status.
- `project.md:5` (overview): the target species, a pointer to the flight-scale page, and the
  quasi-steady check in one clause.
- `README.md:10`: the target species and the quasi-steady check. Its "for the APEX
  supercomputing proposal" clause is left as it is; it is not a mosquito claim.
- `project.md:56`: the generator is parametric (rectangular or elliptic); the committed wing is
  an ellipse, not a digitized wing.
`project.md` (lines 5 and 13 together) and `README.md` each name "*Anopheles coluzzii*" and
"quasi-steady". None may contain "(van Veen kinematics)",
and `project.md:39`'s "(generic sinusoidal kinematics, van Veen axis convention)" stays; both
are pinned by `tests/test_kinematics_attribution.py`.

### D4. The guard

Two test files, following the repo's stale-claim pattern (`test_t4_stale_claims.py`,
`test_kinematics_attribution.py`):

- `tests/test_grid_anchor_claims.py` holds the helpers, the rule functions, the forbidden
  literals and every test that needs a literal. It is the one file excluded from the scan. No
  other test may quote the stale strings.
- `tests/test_grid_anchor_tree.py` imports the helpers and holds the tree scan, the
  specification scan, the positive anchors and the known-answer tests. It holds no forbidden
  literal and is itself scanned.

**Two inputs.**
- *Files*: `git ls-files -z` run from the repo root with `check=True`, compared as POSIX paths;
  every tracked file minus the exclusions, filtered before reading. Excluding by list means a
  new top-level directory is scanned without anyone adding it.
- *Specifications*: for each capability under `openspec/specs/`,
  `_spec_claims.effective_text(capability)`, plus the live file's text before its first
  requirement. The guard asserts that those two parts cover every non-blank line of the live
  file, so a section added later cannot go unscanned. The raw spec files are excluded from the
  file scan.

Scanning effective text is what makes the guard hold in both states of this change. Before
archive, the live specs still hold the species and the old constant names, and the deltas remove
them. After archive, the live specs are the effective text. So the new requirement holds no
forbidden literal: it describes each rule in words. A simulation of the rules over the roughly
230 scan units of the deltas' added and modified requirements found none that trips, and so
did a scan of all 15 specs after `openspec archive` on a scratch copy. ("Effective text" is a
live specification with every active change's delta applied.)

**Exclusions**, each with its reason:
- `openspec/changes/`: the archive is history; `add-apex-benchmarking` is a follow-up.
- `docs/CHANGELOG.md`: dated history, and the new entry must name what was wrong.
- `tests/fixtures/`: frozen copies of earlier pages, and the one tracked file that is not UTF-8.
- `tests/test_grid_anchor_claims.py`, by its exact path.
- binary files by extension: png, jpg, jpeg, gif, ico, pdf, xlsx, xls, parquet, pt, pth, ckpt,
  mat (the `binary` entries of `.gitattributes`), and npy and npz, which an unmerged branch
  carries.

Every other file is read with `read_text(encoding="utf-8")`; today all 494 in-scope files decode,
and the scan takes under three seconds. A decode error, a missing `git`, a tree that is not a
checkout, or an in-scope tracked file missing from disk or unreadable (a directory entry, such as
a submodule) fails the test; none skips. A submodule added later must therefore be excluded by
path. Untracked files are not
scanned, so new files are `git add`-ed before the guard is run.

**Structure**, so every part can be tested without a repository:
- `in_scope(posix_path) -> bool`;
- `units(text) -> list[str]`: map U+00BA and U+02DA to the degree sign, apply NFKC (which would
  otherwise turn those two into a letter and a space), normalise line endings, treat a line
  holding only `>` or only `#` as blank (so an empty comment line separates the paragraphs of a
  Python or shell comment block), strip leading block-quote markers, split on blank lines, then
  make each Markdown table row (a line whose first non-blank character is `|`) and each list
  item (a line matching `^\s*(?:[-*+]|\d+[.)])\s+`, with its continuation lines) a unit of its
  own;
- one function per rule, `rule(unit) -> bool`;
- `scan(root, paths, allowlist=ALLOWLIST, scanned=None)` and
  `scan_specs(specs_dir, changes_dir, scanned=None)`; `scanned`, when given, records each file
  or capability whose text was scanned, so a test can compare it with what should be read.

**Rules.** The patterns below are regular expressions, applied case-insensitively to a
normalised unit. `G` stands for the genus, `E` for the epithet and `P` for the old constant
prefix, which this file leaves out so that the description matches the specification.

| Rule | Fires when | Notes |
|---|---|---|
| species | the unit has `SPECIES` | whole words, so base64 data does not match; (file, phrase) allowlist, empty at merge |
| identifier | the unit has `IDENT` | catches the prefix before a letter, `*` or a backtick; never excused by the allowlist |
| stroke label | the unit has `D39` and no `LABEL` | "total" alone does not count; the value may carry its spread before the unit ("39 ± 4°") |
| half-amplitude | the unit has `HALF` | "φ₀ ≈ 19.5° (Bomphrey's 39° peak-to-peak)" passes; "39.0" fires, "39.5" does not |
| enclosure | the unit has `ENCL` and also `D39` or "Bomphrey" | inflections of one verb only |
| anchor | the unit has `ANCHOR` | "anchored to" in tests does not match |
| frequency | with line breaks as spaces, the unit has `FHZ`, or `TOK(609\|825)`, or both `TOK(717)` and `FSTAR` | a row "579 Hz, then f\* 1.0" passes: the hertz comes first. "717 ± 59 Hz" alone passes: it is what Bomphrey measured |

The patterns, in a block so that their `|` characters do not split the table:

```text
SPECIES  \bG\b|\bE\b
IDENT    (?<![a-z0-9])(?:G|E)_
D39      (?<![\w.])39(?:\.0)?(?:\s*±\s*\d+(?:\.\d+)?)?\s*(?:°|deg\b|degrees?\b|-degree)(?!\s*(?-i:C)(?![A-Za-z]))
LABEL    peak[- –]to[- –]peak|total stroke
HALF     ±\s*39(?:\.0)?(?!\d|\.\d)|(?:φ0|φ_0|phi_?0|phi_amp|half-amplitude)\s*(?:(?:=|:|≈|~|of|is|was)\s*)?(?:±\s*)?39(?:\.0)?(?!\d|\.\d)
ENCL     bracket\w*
ANCHOR   biologically[-\s]+anchored|mosquito[-\s]+anchored|(?<![a-z])re(?:-\s*)?anchor\w*
FSTAR    (?:(?<!\w)f\\?\*|(?<![A-Za-z0-9])(?:f_star|fstar)(?![a-z]))
FHZ      FSTAR.{0,60}?\d+(?:\.\d+)?\s*Hz
TOK(n)   N.{0,20}HZ|HZ.{0,20}N   with N = (?<![A-Za-z\d.])(?:n)(?![\d.]) and HZ = (?<![A-Za-z])Hz(?![A-Za-z0-9])
```

Every pattern, including "Bomphrey" and "Hz", is matched case-insensitively; only the Celsius
`C` inside `D39` is case-sensitive. The second character class of `LABEL` holds a hyphen, a
space and an en dash.

`examples/settling_check/DECISION.md:127-128` ("The total stroke sweep is … the 39° measured in
male *Culex*") passes unedited. Wider wordings of the enclosure and anchor claims ("straddle",
"anchored to Bomphrey") are not guarded: the positive anchors below catch a rewritten home, and
widening the anchor rule would fire on this requirement's own first sentence.

**The rules apply to all scanned text, not only to text about the preliminary grid.** A rule
cannot tell which grid a sentence describes. Three consequences, each accepted:
- The second change, which defines a mosquito-like configuration, cannot use the `ANCHOR`
  phrases or the enclosure verb beside Bomphrey's name. It words around them or amends the rule
  in its own proposal.
- Correct text can fire: the enclosure verb negated ("do not bracket Bomphrey's stroke"), and a
  derivation written "φ₀ = 39°/2". D3 therefore fixes the wording: the enclosure verb is not
  used, and the half-amplitude is written only as "φ₀ ≈ 19.5°". Likewise "not biologically
  anchored" fires, and so does a constant named after f\* (such as `FREQUENCY_FSTAR`) within 60
  characters of an unrelated value in hertz.
- A phrase wrapped inside a comment block, with `# ` starting the next line, is not caught.
- The list-item pattern also splits wrapped prose whose line starts with a number and `)` or
  `.`, such as a year closing a citation. A label earlier in that sentence then no longer
  covers a value after the break, and the fix is to rewrap. Today's tree has two such splits
  and neither holds a value.

**Not scanned:** a capability that exists only in an active change's delta (none of this
change's; `add-apex-benchmarking` adds one) is read by the specification scan only once it is
archived into `openspec/specs/`.

**Tests in `test_grid_anchor_claims.py`.**
- The old constant names are absent from `constants`, and no attribute name of `constants`
  matches the list (the genus and epithet above, culex, quinquefasciatus, anopheles, coluzzii,
  gambiae, mosquito).
- Every rule test passes its text through `units()` first, the path a scanned file takes.
- For each rule: a sentence that violates only that rule fires exactly that rule. Must-fire
  strings include the lower-case and upper-case species; the old prefix before `*` and before
  a backtick, and the epithet joined to an underscore; "±39°"; "φ₀ = 39" and the same ending
  a sentence; "phi0 = 39.0" and "the half-amplitude is 39.0"; "the 39° total sweep"; "39°
  Culex stroke" and "39° compared with"; "a stroke amplitude of 39 ± 4° in male Culex" and the
  same as a table row with "39±4°"; the enclosure verb with "Bomphrey's stroke" and no number,
  and with the name in lower case; each anchor phrase, with a hyphen and with a space, and each
  inflection of the "re-" verb; f\* on one line with the hertz value on the next; "(609 hz)";
  and "Bomphrey's 717 Hz corresponds to f\* = 1.0", where the hertz comes first.
- The coarse README's earlier note on the kinematics (its three quoted lines, as one unit)
  fires exactly species, stroke label, enclosure and anchor.
- Every degree unit, including the two look-alike characters, fires through `units()` and then
  the rule, which is the path a scanned file takes.
- Must-pass strings: the look-alikes ("39 %", "~39;", "139°", "1.39°", "#39", "39 °C",
  "1609 Hz", "495.825 Hz", "8250 Hz", "717 ± 59 Hz", "φ₀ ≈ 19.5°", "39.5°", "phi0 = 39.5",
  f\* and a number in hertz more than 60 characters apart, and a base64 run that contains the
  genus letters); "39° ± 4° peak-to-peak" and "Bomphrey's 39° ± 4° is peak to peak"; the
  DECISION.md paragraph;
  the two generated rows that give 579 Hz before an f\* level; "φ₀ ≈ 19.5° (Bomphrey's 39°
  peak-to-peak)" and "the half-amplitude of Bomphrey's 39° peak-to-peak stroke is 19.5°"; and
  every sentence this change writes, added to the list in the commit that writes it.
- Units: a label in another paragraph, table row or list item does not excuse a value, also
  inside a block quote; a header label does not label a body row; a line holding only `>`
  separates units, and so does a line holding only `#`; an indented table row is its own unit;
  `units` returns the same list for `\r\n` and `\n` input.
- `in_scope` over a path table: each exclusion; one path per top-level directory; an
  extensionless deck; a shell script; a binary extension; a file with the guard's basename in
  another directory (in scope); a path under `openspec/changes/` that is not under `archive/`
  (out of scope).
- `scan` on a temporary tree: a violation is reported with file, rule and the first 200
  characters of the unit; a file that is not UTF-8 fails; a binary extension is skipped; the
  allowlist excuses one phrase in one file and never the identifier.
- `scan_specs` on a temporary `specs_dir` and `changes_dir`, built as
  `tests/test_live_spec_claims.py` builds them: a phrase in a live requirement fails; it passes
  once an active change removes the requirement; a phrase before the first requirement fails; a
  phrase in a second capability fails; a live spec with a section after its requirements fails
  the coverage check.
- A table of (file, stale phrase, required phrase) for the corrected passages no rule reaches:
  `README.md` and `openspec/project.md` (the project statements), the three aspect-ratio rows,
  the convention page's opening sentence, and the roadmap ("pre-APEX", `cfd-approach.md`,
  "biological fidelity" absent). The stale phrases here are not forbidden literals, but the
  table lives in this file so that all quoted old text is in one place.
- `examples/heaving_ellipsoid/inputs.3d.heaving_ellipsoid` still carries its aspect-ratio
  comment, with the reason (its hash is pinned), as
  `test_validation_deck_is_deliberately_untouched` does for another deck.

**Tests in `test_grid_anchor_tree.py`.**
- The tree scan and the specification scan find no violation.
- The scan set has more than 400 files, contains the sentinels (`constants.py`, the roadmap, the
  coarse README, the heaving RESULTS, the deck `inputs.3d.s35_f085_p30`, `submit_workflow.sh`,
  `openspec/project.md`, `README.md`, `benchmarks/METHODS.md`) and no excluded path.
- Positive anchors, matched on text with runs of whitespace collapsed. The roadmap section from "## Sweep design" to the next "## " names "*Culex
  quinquefasciatus*", "peak-to-peak", "not anchored on measured mosquito kinematics", "time
  unit", "*Anopheles coluzzii*" and the flight-scale link. The `constants.py` comment says "not anchored" and "half-amplitude".
  `openspec/project.md` says "*Anopheles coluzzii*", "ellipse" and "quasi-steady". Both corpus
  READMEs say "project's own choices" and keep the flight-scale link.
- Known-answer tests:
  - the smallest peak-to-peak stroke level is above the registry's *A. coluzzii* mean and its
    mean plus three standard deviations, and above 39° and 39° + 3 × 4° for Bomphrey's value,
    which the test holds as a named constant with its citation; the registry entry's unit is
    degrees and its note says peak-to-peak;
  - every tracked `*inputs.3d.*` file that sets `do_prescribed_motion = 1` (comments stripped)
    sets `kinematics_frequency` with 0 < f ≤ 2, and there are at least 73 of them;
  - the effective `arbitrary-geometry` "Reference Kinematic Parameters" block gives no
    Reynolds-number value: no sentence of it that matches `\bRe\b`, `Re_\w+` or "Reynolds"
    holds a digit outside those names (a helper, tested on "Re ≈ 150", "Re is 100–300" and
    "Reynolds number of about 100", which it must reject, and on the block's own sentence about
    Re_L and Re_P, which it must accept); the block does not contain "typical tip velocit"; and
    it names `docs/mosquito-flight-scale.md`.

**One test in `tests/test_flight_scale.py`**, `test_time_unit_relation_matches_the_matched_point`:
with the unit chord's length set to the ratio of the mosquito's mean chord to the simulation's,
the registry's air viscosity at the arena temperature and the matched point's ν\*,
`VALIDATED_F_STAR × ν / (ℓ² ν*)` equals the registry's frequency to a relative 1e-12; with the
registry's maximum chord as the length it differs from that frequency by more than 10%, which
shows that the choice of length matters. The first assertion fails if the relation uses ℓ in
place of ℓ², if ν and ν\* are swapped, or if the matched point is solved with another chord.

### D5. Proving the rename changes nothing

Existing tests already pin it:
- `test_committed_sweep_matches_regeneration` and
  `test_committed_fine_corpus_matches_regeneration` regenerate both corpora and compare bytes.
  They, with `test_build_kinematic_grid_default`, are the only guard on `sweep.py`'s default
  arguments, which bind the constants at import.
- `test_every_block_is_present_once_and_current` checks the generated blocks.
- `test_drift_tables_cover_exactly_the_inputs` and the AST tests require `MODULE_INPUTS` and
  `MODULE_DRIFTS` to be renamed together. The AST tests scan `flight_scale.py` and
  `tests/_flight_scale_blocks.py` only, not `sweep.py`.
- `test_pitch_levels_reach_the_comparison` covers the flight-scale scenario of that name; its
  `monkeypatch.setattr` strings are renamed with it and raise if one is missed.

Added: literal pins of the three tuples under their new names, in
`tests/test_force_surrogate_sweep.py`.

### D6. "Unmodified" in two requirements

"Fine-grid pilot decks are reproducibly generated via the unmodified sweep generator" and "Full
fine-grid corpus decks reuse the unmodified sweep generator…" both say "the existing, unmodified
`generate_sweep()`" and "no changes to `sweep.py` itself". This change edits identifiers and
docstrings in `sweep.py`, so both deltas say "unmodified in behaviour" and "no change to the
behaviour of `sweep.py`". The titles stay, because a retitle would need RENAMED (D2). The pilot
scenario's "the existing, unmodified formula" is still true and stays.

**Solver scenarios of `arbitrary-geometry`.** The four scenarios of "Prescribed Sinusoidal
Kinematics" and the two of "Force Output Compatibility" describe the solver's behaviour. No test
in this repository runs the solver, and this change adds none: it changes only how those
scenarios name the period and the two amplitudes (the deck's keys in place of fixed values).
How they are verified is unchanged by this change and is not restated here.

### D7. Delivery and commits

Three pull requests, as #230, #231 and #238 did.

- **PR 1 of 2**, the proposal: the change directory, including `review-reconciliation.md`
  (archived changes carry theirs). Branch `fix-mosquito-anchor-claims`, in the worktree
  directory `.claude/worktrees/add-mosquito-anchored-kinematics` (the directory keeps its
  first name). The branch was created tracking `origin/main`, so it is pushed by name. CI is green with it alone; only `_active_changes` in
  `tests/_spec_claims.py` reads `openspec/changes/`, and it needs only the delta files.
- **PR 2 of 2**, the implementation: branch `fix-mosquito-anchor-claims-impl` in a new worktree
  `.claude/worktrees/fix-mosquito-anchor-claims-impl`, created from `origin/main` after PR 1
  merges. The PR 1 worktree is removed first (`git worktree remove`), then its branch, once its
  tree is confirmed equal to main's. The pull request body says the archive follows.
- **Archive**: its own pull request after PR 2 merges.

Every commit is green; this repo has no red or `xfail` commits. Red-first is a local step whose
failing output goes in the PR description. Commits are staged by explicit path. PR 2:

1. `refactor(force-surrogate)`: the rename in `src/` and `tests/` together, with the value pins.
2. `test(guard)`: `tests/test_grid_anchor_claims.py`.
3. `docs(force-surrogate)`: comments and docstrings in `src/`, `examples/`, `cluster/`, `tests/`.
4. `docs(prelim-sweep)`: the roadmap home, both corpus READMEs, the field roadmap, future-work.
5. `docs(references)`: the heaving-ellipsoid files, `benchmarks/METHODS.md`, the convention page.
6. `docs(project)`: `openspec/project.md` and `README.md`.
7. `test(guard)`: `tests/test_grid_anchor_tree.py` and the time-unit test, green because commits
   1–6 fixed every site.
8. `docs(changelog)`: last of the content commits, to keep the conflict with #204 small.
9. `chore(openspec)`: tick the tasks and record any deviation, as #231 did. It follows the
   verification tasks, so that what they find is recorded.

Review fix commits follow, one concern each, each with its own re-review; merges of main go
between them. Each subject ends "(advances #N)" for the issues it serves. No message puts a
closing keyword directly before an issue reference; the tasks give the check.

## Risks

- **A missed site.** The guard scans the tree, not a list. A simulation of the final rules on
  today's tree found 59 (unit, rule) hits in 18 files, each one a site the tasks fix, and no
  false positive; the specification scan is clean while this change is active. The 18 files:
  `src/mosquito_cfd/flight_scale.py`; `src/mosquito_cfd/force_surrogate/constants.py`,
  `sweep.py` and `__init__.py`; `examples/prelim_sweep_fine/generate_full_corpus.py`;
  `cluster/argo/scripts/submit_workflow.sh`; `tests/test_flight_scale.py`,
  `test_flight_scale_blocks.py`, `test_force_surrogate_sweep.py`, `test_full_corpus_deck.py`
  and `test_submit_workflow_smoke_guards.py`; `docs/force_surrogate/roadmap.md`;
  `docs/field_surrogate/roadmap.md`; `examples/prelim_sweep/README.md`;
  `examples/prelim_sweep_fine/README.md`; `examples/heaving_ellipsoid/README.md` and
  `RESULTS.md`; `openspec/project.md`.
- **A guard that cannot fail.** One-rule sentences, positive anchors, the scan-set sentinels and
  the mutation list in the tasks.
- **The guard at archive time.** The tasks run `openspec archive` in a throwaway worktree, then
  the guard and the spec tests, before PR 2 is pushed.
- **A commit that is red.** The tasks run the suite, or the tests that read the files a commit
  touches, on every commit of the branch before the push.
- **Merge overlap with #204** in six files (proposal, Impact). Resolved by merging main.

## Out of scope, with where it goes

| Item | Where |
|---|---|
| ν\* per deck, one mosquito-like configuration, one fine-grid run | the second change |
| New grid levels, a new corpus | after #142 and #204 |
| Waveform (pitch through vertical, Fourier input) | #142 |
| `add-apex-benchmarking` recomputation | follow-up draft (tasks 9.1) |
| The heaving-ellipsoid deck comment; the production deck's header comments; "for APEX proposal" lines; "van Veen / Bomphrey" as the convention's name; Reynolds numbers quoted without a definition; dimensional values in two `arbitrary-geometry` scenarios | follow-up draft (tasks 9.1) |
| A real wing outline | #79, still open |
| `R_GYRATION` and S_yy | #207 |
