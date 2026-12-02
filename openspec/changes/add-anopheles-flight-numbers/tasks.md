# Tasks: add-anopheles-flight-numbers (#217)

## PRs and commits

1. **PR 1 (proposal).** This directory only.
2. **PR 2 (implementation).** One commit per group (C1–C5).
   - Each commit passes ruff and `pytest -m "not gpu"`.
   - Messages end "advances #217". Never use a closing keyword, even negated.
   - Merge main in; never rebase.
   - Before every push, run `git merge-base --is-ancestor origin/main HEAD` and get the user's
     approval.
3. **PR 3.** Archive the change.

Each group is test-first:
1. Write the tests.
2. Run them and record the red. The expected red for new modules or markers is "module or marker
   missing".
3. Implement until green.
4. Commit tests and implementation together.

Run tests from Git Bash:

```
uv sync --frozen --group viz
uv run --frozen pytest -m "not gpu"
```

## 0. Sources (manual; no test reads a PDF or Dryad S1)

- [x] 0.1 Tick each citation against its rendered page:
  - van Veen: A3-6, A3-9, A3-13, A3-14, A3-18, A3-21.
  - Muijres: 3752, 3753, 3755, 3756, 3757, 3758, 3759, 3761.
  - Muijres supplement: Table S3, p. 4.
  - USSA 1976: pp. 2, 3, 9, 15, 19, 100 (PDF 115), and the Table I sea-level ρ.
  - Record the PDF hashes on the page.
- [x] 0.2 Transcribe Dryad S1 `AerialKinematics.wing_length` (`bloodfed == 0`) into a
  `SourcedValue`:
  - n (sequences), mean and s.d.;
  - the file's sha256;
  - the field and filter as the locator;
  - a note that units are inferred and that n counts sequences, not animals.
- [x] 0.3 Overlay the S2 "blocks" series on the rendered Fig. 4A–C (p. 3756). Record in the fixture
  README:
  - that the order is confirmed;
  - that Fig. 4C plots rotation − 90°.

  If the overlay disagrees, stop and report.

## 1. C1: air and Definition L/P functions

- [x] 1.1 Tests for the requirement "Air kinematic viscosity…":
  - μ, ρ and ν at 15 °C, plus the S = 110 K mutant;
  - ν at 28.5 °C;
  - the error paths.
- [x] 1.2 Tests for "Definitions L and P…", except "One call path" and "The page states the
  definitions first", which go in C4:
  - the known answers;
  - the analytic sinusoid at ≥ 10⁵ samples;
  - Definition P against `sweep_manifest.json`, and 100.126;
  - the error paths, including a NaN ν.
- [x] 1.3 Implement these in `src/mosquito_cfd/flight_scale.py`:
  - module imports of `constants` and `sweep`;
  - the USSA module constants, read at call time;
  - explicit `r_mid`;
  - no constant used as a default argument;
  - Google docstrings with units.

  Green.

## 2. C2: fixtures, planforms and registry

- [x] 2.1 Add `tests/fixtures/muijres_2017/`, containing:
  - the S2 `.mat`, unmodified;
  - a README with the source, CC0, sha256, Eqn 7, and the coefficient-order and Fig. 4 verdict
    from 0.3.
- [x] 2.2 Tests for "Planform bases are single and stated":
  - the mosquito values, integrated over all stored samples;
  - the S_yy cross-check;
  - lookup by name;
  - a `tmp_path` missing file and an altered file;
  - the sha256 module constants equal the fixture READMEs' tables;
  - the simulation outline.
- [x] 2.3 Tests for the registry requirement:
  - malformed-entry messages name the field;
  - the primary and context rows' content and tags;
  - each planform row equals `van_veen_mosquito_wing()`;
  - `arena_temperature` and `air_composition` are tagged `assumption`;
  - body mass is tagged `estimated`;
  - the Dryad S1 wing-length row (source, locator, n, tag `take-off aerial phase`).
- [x] 2.4 Tests for "The S2 coefficient order is pinned", including `order="interleaved"` failing.
- [x] 2.5 Implement:
  - `van_veen_mosquito_wing(path=None)`, `sim_planform()` and `mean_wingbeat_s2(path=None,
    order="blocks")`, each with a lazy scipy import;
  - `SourcedValue` and the `SOURCED` dict, including the 0.2 row.

  Green.

## 3. C3: computed results

- [x] 3.1 Tests for "Mosquito comparison values", "Simulation comparison values" and "The matched
  point round-trips", including the generated caveat changing when VALIDATED_NU_STAR is patched.
- [x] 3.2 Tests for "Reversal facts" (the values; the page-literal part goes in C4).
- [x] 3.3 Implement `comparison(registry=None)`, `matched_point(registry=None)` and
  `reversal_summary()`. `matched_point` returns the caveat's comparisons (matched Re_P and ν\* against
  the validated values and the corpus range); `render` turns them into text in C4. The corpus comes from `build_kinematic_grid` with explicit
  `constants.AEDES_*`. Green.

## 4. C4: generated blocks, the page and coverage

- [x] 4.1 Tests:
  - every block exists once with well-formed markers and equals its rendering;
  - "One call path", using 1111/2222/3333;
  - the inputs-block rendering, including an `unknown` row from a synthetic registry;
  - the matched caveat;
  - the reversal conditional literal;
  - "The page states the definitions first";
  - the hand-edit and rewrite scenario: `check` names each block, rewrite is byte-identical with no
    carriage returns, and a second rewrite is idempotent;
  - the prose-literal rule on the page.
- [x] 4.2 Tests:
  - `DRIFTS`, with keys `("SOURCED", name)` or `(module, attr)`, perturbed ×1.1 (tuples element by
    element), with exact declared block sets, including "The pitch levels reach the comparison";
  - completeness;
  - the AST test over both files (every UPPER_CASE name is listed or exempt; listed equals read; no
    UPPER_CASE from-imports; no constant defaults);
  - a subprocess test that importing `flight_scale` loads no scipy.
- [x] 4.3 Implement `MODULE_INPUTS`, plus `tests/_flight_scale_blocks.py` (`render(name,
  registry=None)`, `check(paths)`, `rewrite(paths)`, `__main__`, UTF-8 with LF).
- [x] 4.4 Write `docs/mosquito-flight-scale.md` in this order:
  1. purpose;
  2. sources and hashes;
  3. `inputs`;
  4. definitions (Definition L is the project's own);
  5. `comparison`;
  6. `matched`;
  7. stroke reversal: the `reversal` block, which renders the conditional statement and the
     Fig. 4C − 90° note inside it;
  8. `notes` and caveats (flight state, estimated mass, angle conventions, the temperature and
     dry-air assumption, n counting sequences);
  9. what is still unknown.

  Insert empty `headline` markers in `docs/future-work.md` §1, leaving the rest of §1 for C5. Run
  `python tests/_flight_scale_blocks.py`. The prose-literal rule covers §1 only from C5. Green.
- [x] 4.5 Mutation check. Run with `PYTHONDONTWRITEBYTECODE=1`, restore from saved bytes, and never
  run alongside another suite. Each mutation must turn a named test red:
  - a digit edited in each block;
  - a `DRIFTS` entry deleted;
  - a stale `MODULE_INPUTS` entry;
  - S = 110;
  - Φ read as a half-amplitude;
  - the S2 order interleaved;
  - `R_MID` read instead of R_TIP/2.

## 5. C5: pointer docs and future-work §1

- [x] 5.1 Tests for "Links present, numbers absent", including the synthetic-line guard, matched by
  number token and `format_like` on relevant lines.
- [x] 5.2 Tests for "Future-work §1 is answered", and extend the prose-literal rule to §1.
- [x] 5.3 Edit these files:
  - `docs/future-work.md`:
    - §1: the answer, plus open sentences for anything unknown;
    - the CHORD wording;
    - the intro's copy sentence names the page;
    - move "What we know" and the Kinematics row to the page.
  - `docs/force_surrogate/roadmap.md`: the link and the *Culex* banner.
  - The two sweep READMEs: links.
  - `examples/settling_check/DECISION.md`: a pointer.
  - `force_surrogate/constants.py`: a comment pointer.
  - `geometry/parametric_planform.py`: the docstring (max chord at mid-span).
  - `docs/CHANGELOG.md`: use the update-changelog skill.

  Run `tests/test_t4_stale_claims.py`. Green.

## 6. Wrap-up

- [x] 6.1 Draft follow-up issues; each body says "advances #217", and the user approves before
  filing. Filed 2026-12-02: new issue #237 (stale claims; Bomphrey's 39° is peak-to-peak);
  comments on #207 (R_GYRATION, already tracked there), #204 (matched point), #201 (species, and
  the 39° anchor read as a half-amplitude) and #79 (Dryad fixture). The force-surrogate
  "Aedes-anchored" title and `project.md` "Aedes" were already in #201 and #79.
  - Stale claims:
    - `arbitrary-geometry` spec: "600 Hz exactly", "Re 100–300";
    - `force-surrogate` spec: "Aedes-anchored";
    - `heaving_ellipsoid`: "φ₀ = 39°";
    - `project.md`: "Aedes".
  - The `R_GYRATION` tip-pinning offset (about 2.6% in F_ref).
  - The matched configuration as a #204 candidate.
  - A comment on #201 linking the page. (#142 already has the Option 3 note.) The user approves
    before posting.
- [x] 6.2 Run the CI-equivalent checks:
  - `uv run --frozen pytest -v -m "not gpu"`;
  - `ruff check` and `ruff format --check` on the CI paths;
  - `uv run --frozen python tests/_flight_scale_blocks.py && git diff --exit-code docs/`;
  - `openspec validate add-anopheles-flight-numbers --strict`.
- [x] 6.3 Reconcile the implementation against the proposal, design and spec (new-feature step 9).
  Document any deviation with a "Why N instead of M?" section.
