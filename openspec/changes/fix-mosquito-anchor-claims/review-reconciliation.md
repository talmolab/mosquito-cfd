# Review reconciliation: fix-mosquito-anchor-claims

Three rounds of `/review-openspec` on 2026-12-02. Each round ran five reviewers:

| Lens | Model |
|---|---|
| Spec quality | sonnet |
| Testing | opus |
| CI and build | skipped: no CI, Docker, dependency or packaging change |
| Documentation | sonnet |
| Git workflow | sonnet |
| Math and physics | opus |

Verdicts: round 1 **BLOCKED**; round 2 **NEEDS REVISION**, with two findings labelled blocking;
round 3 **NEEDS REVISION**, with none. In every round the math and physics reviewer recomputed
each value from the sources and found none contradicted, apart from one line citation that
was off by one.

Each entry gives the finding, what was done, and where. "delta" means
`specs/force-surrogate/spec.md` unless another is named. "Changed" means the reviewer's mechanism
was adopted with a stated difference.

## Round 1

### Blocking

| # | Finding (lens) | Disposition | Where |
|---|---|---|---|
| B1 | The guard reads raw `openspec/specs/`, which changes only at archive, so it cannot be green on the implementation branch. "Scan `_spec_claims.effective_text(cap)` … Also scan each live file's text before its first requirement" (testing; also spec quality, physics) | Adopted | delta, "It SHALL scan the specifications as effective text…"; design D4 "Two inputs" |
| B2 | After archive the guard fails on its own requirement, which quoted the banned strings. "Reword the spec scenarios so the stale strings are not literal… simulate archive on a scratch copy and run the guard" (git, testing, documentation) | Adopted. Archive simulated on a scratch copy; no rule fires on the archived specs | delta, "this specification describes them without the literals"; tasks 6.2 |
| B3 | Design told every description to say the levels "were chosen believing they bracketed Bomphrey's 39°", which the guard forbids and which is speculation (testing, documentation, physics) | Adopted: sentence removed | design D3, "History is not written into live docs" |
| B4 | A red commit; the repo has none. "split the guard … helper functions and self-tests …, then the tree test in the final commit" (git) | Adopted | design D7; tasks, rules header |

### Important

| # | Finding (lens) | Disposition | Where |
|---|---|---|---|
| I1 | "Text files only" undefined. "skip by extension …; read everything else with `read_text(encoding='utf-8')` …; a decode error fails the test" (testing) | Adopted. Spec quality suggested skipping undecodable files; failing cannot hide a file | delta exclusions; design D4 "Exclusions" |
| I2 | The 39° rule: token pattern, table rows as units, "total" too broad, half-amplitude forms (testing, spec quality, documentation, physics) | Adopted. Labels accepted are "peak-to-peak" and "total stroke" | design D4 rule table; delta "A scan unit is…" |
| I3 | Nothing caught "f\* = 1.0 ≡ 717 Hz" on its own (all four) | Adopted with the testing reviewer's two patterns. The physics reviewer's wider form (any hertz number in a paragraph naming f\*) was not used: the home must give Bomphrey's frequency near the statement that f\* is dimensionless | design D4 rule table, "frequency" |
| I4 | The anchor claim itself was unguarded (testing) | Adopted | design D4 rule table, "anchor" |
| I5 | Missing tests: scan-set sentinels, `in_scope`, one rule per self-test, must-pass strings, units, allowlist, positive anchors, two known-answer tests (testing, physics) | Adopted | design D4 test lists |
| I6 | POSIX paths, `git ls-files -z`, fail without git (testing) | Adopted | design D4 "Two inputs", "Exclusions" |
| I7 | arbitrary-geometry scenarios restated sourced numbers and overstated the deck claim (spec quality, documentation, physics) | Adopted | `specs/arbitrary-geometry/spec.md`; design D4 known-answer tests |
| I8 | Time-bound scenarios in a permanent spec (spec quality) | Adopted: byte-identity and "empty at merge" moved out of the delta | design D5; design D4 rule table |
| I9 | Errors in "Why 39° is peak-to-peak": the Fig. 1c reading, the printed AR, a fork line number (physics) | Adopted; refined again in round 2 | design, Context |
| I10 | The REMOVED Reason compared a peak-to-peak value with half-amplitudes (physics) | Adopted | delta, REMOVED Reason |
| I11 | Missed documentation: "biological fidelity", the "pre-APEX" ranges, the Location column, "3:1 matches mosquito wing", the convention page, `README.md:10`, `project.md:5`, future-work §1 (documentation, physics) | Adopted | proposal "What changes"; design D3; tasks 3.2–3.6 |
| I12 | The facts were to be restated in about twelve places (documentation) | Adopted: one home | delta, "SHALL be stated once"; design D3 |
| I13 | Inaccurate replacement wording: the goal sentence, the heaving-ellipsoid Bomphrey reference, "peak-to-peak" as an inference, "unmodified" (documentation) | Adopted; the goal sentence and the heaving reference refined again in round 2 | design D3, D6 |
| I14 | "A chosen time scale" understated it: ν\* leaves nothing to choose (physics) | Adopted | design, "Why f\* has no value in hertz" |
| I15 | Tests that read the edited docs (testing) | Adopted: listed per task | tasks 3.1–3.6 |
| I16 | Mutation list and CI's lint commands (testing) | Adopted | tasks 6.1, 6.4 |
| I17 | Two pull requests; the rename atomic; conflicts with #204 (git) | Adopted | design D7; proposal Impact |

## Round 2

### Blocking

| # | Finding (lens) | Disposition | Where |
|---|---|---|---|
| B1 | The rename's new tests ("old names absent", "no species name") put the old identifiers into `test_force_surrogate_sweep.py`, which the guard scans. "move those two tests to `tests/test_grid_anchor_claims.py`" (git, testing) | Adopted | design D4, first test bullet; tasks 1.1 ("No old name is written in these files") |
| B2 | The heaving-ellipsoid van Veen reference was to say "the axis convention", but that example's span is along z. "Delete the phrase 'and the axis convention'" (documentation) | Adopted. The RESULTS.md reference names the added-mass fractions; the README's van Veen bullet is deleted | design D3, "The heaving-ellipsoid van Veen reference" |

### Important

| # | Finding (lens) | Disposition | Where |
|---|---|---|---|
| I1 | NFKC turns two of the listed degree characters into a letter and a space, so those alternatives never match in the scan. "before NFKC, map U+00BA and U+02DA to U+00B0 … each degree-unit self-test runs through `units()` + rule" (testing) | Adopted | design D4 `units`; delta scenario "Every listed degree sign is recognised in the scan" |
| I2 | "The roadmap's earlier combined line" never existed. Use the coarse README's note (testing, spec quality) | Adopted; "fires alone where another rule is disabled" replaced by the one-rule-sentence test | delta scenario "Rules fire independently" |
| I3 | The half-amplitude window caught corrected wording. Pattern supplied (testing) | Adopted verbatim | design D4 rule table |
| I4 | Corrected sentences cannot be in commit 2's must-pass list (testing) | Adopted: added in the commit that writes them | tasks, section 3 lead |
| I5 | Nine mutants would survive (testing) | Adopted: the missing must-fire and must-pass cases and mutants | design D4 test list; tasks 6.1 |
| I6 | The arbitrary-geometry block test was not well defined (testing, spec quality) | Adopted: the scenario no longer quotes the phrase it forbids | `specs/arbitrary-geometry/spec.md`; design D4 |
| I7 | "Every commit green" was never checked; staging hazard (testing, git) | Adopted: explicit paths; scratchpad draft; suite run on every commit | tasks header, 0.1, 6.3 |
| I8 | Corrections with no test; the hash-pinned deck comment "matching mosquito wing AR=3" (testing) | Adopted: a (file, stale, required) table; the deck named as untouched, with a test | design D4; proposal "What does not change" |
| I9 | Incomplete "tests that read this file" lists (testing) | Adopted | tasks 3.1–3.6, 5.1 |
| I10 | Define c in the time unit; "not by a choice of wingbeat frequency" misleads (physics) | Adopted with the reviewer's wording | delta home bullet; proposal Why 3; design |
| I11 | Fig. 1c is one individual's mean over 33 wingbeats; "same individual" and "mean over all sequences" are inferences (physics) | Adopted | design, Context items 1–2 |
| I12 | `DiffusedIB.cpp:1501` should be `:1500` (physics) | Adopted | design, Sources |
| I13 | The goal sentence overstated the check and erased the other validations (documentation, physics) | Adopted: three site-specific statements | design D3, "Project statements" |
| I14 | The convention-page rewording would be wrong: Bomphrey's Fig. 1a gives angle names, not a wing frame (physics) | Adopted with the reviewer's sentence | design D3, "Convention page" |
| I15 | The kept `T = 1/600 s` scenarios and "hardcoded" wording contradict the new deck statement in the same spec (physics) | Adopted: two more requirements modified | `specs/arbitrary-geometry/spec.md` |
| I16 | The delta's frequency rule, as worded, fired on two generated rows (physics) | Adopted: "f\* … followed … by a number and Hz"; rows added as must-pass | delta rule; design D4 |
| I17 | The pilot requirement has the same "unmodified" wording (spec quality) | Adopted | delta MODIFIED; design D6 |
| I18 | The home list in the delta and in the design disagreed; "once described against" is history (spec quality, documentation) | Adopted | delta home list |
| I19 | The species list for constant names was undefined (spec quality, testing) | Adopted | design D4, first test bullet |
| I20 | Notation only partly fixed; roadmap section leftovers; redundant replacement clause; "3:1" replacement vaguer than the facts; `METHODS.md` task conditional (documentation) | Adopted | design D3; tasks 3.2, 3.3, 3.5 |
| I21 | The f\* explanations in the roadmap and future-work §1 would differ (documentation, physics) | Adopted: future-work §1 reworded | design D3, "Elsewhere" |
| I22 | Tasks named no commit for ticking tasks; archive is its own pull request; worktree and branch names; the note to #204 goes with PR 1 (git) | Adopted | design D7; tasks 7, 8, P.6 |
| I23 | The Impact statement about `explore-surrogate-experiments` was wrong; its base64 data trips a species rule without word boundaries (git) | Adopted | proposal Impact; design D4 rule table |
| I24 | Units: a list is one unit, so a label in one bullet excused another (testing, documentation) | Adopted: each list item is a unit; the frequency rule treats line breaks as spaces | design D4 `units`; delta |

## Round 3

Verdict: **NEEDS REVISION** from every lens, with no blocking finding. The math and physics
reviewer again verified every value, quote and line number, and derived why the matched point
returns the mosquito's frequency exactly.

| # | Finding (lens) | Disposition | Where |
|---|---|---|---|
| I1 | The Reynolds scenario claimed every Reynolds number in the repo names its definition; about 18 existing quotes do not, including two in files this change edits (spec quality, testing, documentation, physics) | Adopted: scoped to the requirement itself; the other quotes are named as left, for the follow-up | `specs/arbitrary-geometry/spec.md`; proposal "What does not change"; tasks 9.1 |
| I2 | Neither rule caught the old prefix before `*` or a backtick, as in a docstring in `flight_scale.py` (testing) | Adopted with the reviewer's pattern | design D4 rule table, "identifier"; delta rule |
| I3 | The Celsius exclusion ran case-insensitively, so the value followed by any word starting with c escaped (spec quality, testing) | Adopted | design D4 rule table, "stroke label" |
| I4 | The half-amplitude rule missed the value at the end of a sentence; the anchor rule missed two inflections that the delta names (spec quality, testing) | Adopted | design D4 rule table |
| I5 | "Rules fire independently": the README note fires four rules, not three (testing) | Adopted | delta scenario; design D4 |
| I6 | The coverage assertion on the specification scan had no test and no mutant (testing) | Adopted | delta scenario "Specifications are scanned as effective text"; design D4; tasks 6.1 |
| I7 | Task 0.1 could not run as written, and expected two live specs to fail; the design's hit counts came from an earlier rule set (testing, spec quality, documentation) | Adopted: both guard files drafted untracked in `tests/`; counts restated as 57 hits in 18 files, listed | tasks 0.1; design Risks |
| I8 | The NFKC mutant survived; rule tests must run through `units()` (testing) | Adopted | design D4 test list |
| I9 | The archive check would trip on tracked files the archive moves; the every-commit check was disproportionate and missed the `viz` group (testing, git) | Adopted: missing-file check limited to in-scope paths; one synced worktree, full suite at commit 1 and the head | design D4; tasks 6.2, 6.3 |
| I10 | `.npy` and `.npz` files on an unmerged branch would fail to decode (testing) | Adopted: added to the binary list | design D4 exclusions; proposal Impact |
| I11 | c_max meant both a free choice and the mosquito's measured chord (physics) | Adopted with the reviewer's sentence, using ℓ | delta home bullet; proposal Why 3; design |
| I12 | "The paper does not say" overlooked "(M08; Fig. 1)" (physics) | Adopted | design, Context item 2 |
| I13 | The time-unit test's second equality was a tautology (physics) | Adopted: replaced by an inequality | design D4 |
| I14 | The closing-keyword rule as worded forbade the change id itself (git) | Adopted with the reviewer's wording and check | tasks, rules header |
| I15 | No PR 1 checklist; verification should precede the record commit; three-dot diffs; worktree removal order; pushes by name (git) | Adopted | tasks P, 6, 7, 8; design D7 |
| I16 | An empty `## References` heading; a stale parenthetical in the roadmap note; undefined ν\* in future-work §1 (documentation) | Adopted | tasks 3.2, 3.4, 3.5; design D3 |
| I17 | Same-class claims left in place but not listed: "van Veen / Bomphrey" as the convention's name, further "for APEX" lines, "Physically realistic" (documentation, spec quality) | Adopted: listed as left, with reasons, and in the follow-up draft | proposal "What does not change"; tasks 9.1 |
| I18 | Project statements: grid convergence is reported, not graded; the sphere check follows a confinement correction (documentation, physics) | Adopted | design D3 |

Suggestions taken: the list-item pattern defined; block-quote markers stripped; positive anchors
matched on collapsed whitespace; the deck count as a lower bound; `DiffusedIB.cpp:45-47` and the
density line cited; "about 44° for one individual" in the home statement; process shorthand
removed; the changelog bullet style; this record's "Not taken" wording.

Not taken in round 3: making the two dimensional `arbitrary-geometry` scenarios (a hinge in
metres, a time step in seconds) dimensionless, and trimming the proposal's Why to the length
`openspec archive` warns about. The first is in the follow-up draft; the second is a warning
only, and the seven items are what the change corrects.

## Round 4: focused re-review of the round-3 edits (2026-12-03, after PR #239 opened)

Two reviewers, both on Opus: one on the guard rules of design D4, one on the `arbitrary-geometry`
delta and `tasks.md`. Verdict from both: **NEEDS REVISION**, with no blocking finding. Both
confirmed that exactly the 18 listed files hit, that the deltas and all 15 effective specs trip
no rule, and that every MODIFIED block carries the full live text. The second read the van Veen
page and the fork at the pin and confirmed the cited values and lines.

| # | Finding (reviewer) | Disposition | Where |
|---|---|---|---|
| J1 | The half-amplitude rule's tail refused "39.0", so `phi0 = 39.0` passed (guard) | Adopted with the reviewer's pattern | design D4, `HALF`; delta rule; tasks 6.1 |
| J2 | The stroke-label rule missed the value with its spread before the degree sign, "39 ± 4°", the usual way to cite it (guard) | Adopted with the reviewer's pattern | design D4, `D39`; delta rule; tasks 6.1 |
| J3 | The Reynolds scenario's title allowed a defined Reynolds number, its body forbade any, and it named two itself (spec) | Adopted with the reviewer's rewrite: no numerical value | `specs/arbitrary-geometry/spec.md` |
| J4 | The scenario's test checked four old strings; "Re ≈ 150" would have passed; no mutant (spec) | Adopted: no digit in a sentence that names a Reynolds number, a tested helper, and a mutant | design D4, known-answer tests; tasks 6.1 |
| J5 | Task 6.3 required no Python change in commits that add rows to the guard's tables (spec) | Adopted: the guard file is excepted for commits 4–6 | tasks 6.3 |
| J6 | Task 0.1 wrote the helpers and 2.1 said the tests were seen red without them; the expected failures omitted the positive anchors (spec) | Adopted: split into 0.1 and 0.2 | tasks 0, 2.1, 4.1 |
| J7 | Design D7's worktree sequence had no task, and 8.1 ordered it differently (spec) | Adopted | tasks P.7, 8.1 |

Suggestions taken:
- the hit count restated as 59 (the "re-" verb's inflections added two);
- the patterns moved out of the table into a block, because `|` inside them split the rendered
  table;
- "Bomphrey" and "Hz" matched in any case, and an indented table row made its own unit;
- the anchor phrases matched with a space as well as a hyphen;
- Bomphrey's frequency fires when the unit also names f\*, whichever comes first;
- "peak to peak" and the en-dash form accepted as the label;
- a `#`-only line separates units, so a label in one paragraph of a comment block does not
  excuse a value in another;
- the wording the guard requires stated in D3; the rules' whole-tree scope, their effect on the
  second change, and the unscanned new-capability deltas stated in D4;
- block-quote stripping added to the delta's unit definition;
- the proposal names the two amplitude edits; "a rounded citation" dropped from a scenario
  title; the requirement's subject is the pinned fork;
- the closing-keyword check extended to `owner/repo#N` and issue URLs; tasks P ticked; all of
  section 6 repeated after review fixes; two positive anchors added for the home.

After these edits the rules were simulated again: 37 controls behave as intended, the tree gives
59 hits in the same 18 files with and without the `#` rule, and the deltas, the flight-scale page
and DECISION.md trip nothing outside the REMOVED requirement. These edits were not re-reviewed.

Not taken in round 4:
- **`kinematics_frequency` as an f\* name** (guard): no deck carries a comment in hertz today, and
  the corpus decks are regenerated byte-for-byte by a test.
- **Requiring a letter before a numbered list marker** (guard): the two splits in today's tree
  hold no value; the consequence is stated in D4.
- **A `/` exclusion in the half-amplitude rule** (guard): D3 fixes the wording instead.
- **Tests for the six solver scenarios** (spec): no test here runs the solver; design D6 says so.

## Suggestions taken (rounds 1 and 2)

Round 1: the `**BREAKING**` marker; a species-name check on all of `constants`; α₀ labelled as a
half-amplitude; every tracked file scanned, so `benchmarks/`, `scripts/` and `.claude/` are in.

Round 2: a Migration line on the REMOVED requirement; the rule parameters stated in the delta; an
allowlist argument on `scan`; a coverage assertion on the specification scan; the stroke scenario
compared with the means and with three standard deviations; "about α = 0"; |α| at mid-stroke;
"no committed deck"; a temperature only for dimensional viscosities; the time-unit known-answer
test; process shorthand removed from the design; this record cut to a table.

## Not taken, with reason

- **Wider enclosure and anchor rules** ("straddle", "anchored to Bomphrey"; testing, round 2):
  the positive anchors catch a rewritten home, and a wider anchor rule would fire on the
  requirement's own first sentence.
- **Extending the half-amplitude rule to 40, 42 and 44** (physics, round 1): no text writes those
  as half-amplitudes; they appear only on the generated flight-scale page.
- **A rule for "yellow fever mosquito"** (testing, round 1): the phrase is how the specification
  names the species without the literal.
- **Splitting the guard requirement in two** (spec quality, round 1): the facts moved to the
  roadmap, so the requirement is the rule and its guard.
- **Excluding `.csv` and `.json` from the scan** (documentation, round 2): the whole scan takes
  under three seconds, and data files are where a stale label would be least noticed.
- **Hand-typed peak-to-peak values** (documentation, round 2): declined for the specification,
  which lists them as the definition; taken in the roadmap table ("twice the levels").
- **`README.md`'s "for the APEX supercomputing proposal" clause** and the other deferred comments
  (documentation and physics, round 2): not mosquito-anchor claims; in the follow-up draft,
  tasks 9.1.
