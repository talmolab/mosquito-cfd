# Reconciliation, review round 1 (2026-12-03)

> Line numbers below refer to the round-1 revision. Round 2 revised the files, so they no longer
> match. See `reconciliation-round2.md` for current anchors and for the round-1 items round 2
> changed: R2's `os.path.lexists` became `os.lstat`; R7's message became one template; R6's
> pod-record count became the manifest's config names.

Reviewers:
- 1 Spec quality (sonnet);
- 2 TDD (opus);
- 3 CI/CD: skipped, because no CI, Docker, dependency or packaging file changes;
- 4 Docs (sonnet);
- 5 Git workflow (sonnet);
- 6 Correctness (opus).

`openspec validate --strict` passed before and after.

The user decided two findings on 2026-12-03: F2 → "No .git at or above", and F5 → "Exact
{commit, source}". Each BLOCKING and IMPORTANT finding is quoted, then answered, with the line
where its mechanism now appears.

## BLOCKING

**R1. TDD B1 / Correctness F1.** "The D5 table is wrong for
`examples/flapping_wing/run_metadata_t3c.json`, and the verdict list has no slot for it. ... Make
the verdicts `accept`, `refuse <field>` (the field tag) and `no git object`."
- Verdicts are now `accept`, `refuse <field tag>` and `no git object`. t3c is `refuse git.commit`,
  and the accepted `dirty: false` count is 23, not 24. Every hard-coded count was removed from the
  spec.
- At: `specs/field-surrogate/spec.md:241-242` ("`accept`, `refuse <field tag>`, or `no git object`");
  `design.md:124` (the t3c row); `tasks.md:70` (mutant (l), flip t3c).

**R2. Correctness F2.** "`_collect_git_info` raises `CalledProcessError` from `status`, `ls-files`
or `--show-toplevel` after `git rev-parse HEAD` has already succeeded ... Corrected rule:
'`get_git_info` SHALL use `MOSQUITO_CFD_COMMIT` only when no `.git` entry (file or directory)
exists at or above the directory it was called from. Otherwise it SHALL return the error dict.'"
- Adopted, as the user chose.
- Also added: the `GIT_DIR` condition; a check that fails closed when it raises; and the
  `ValueError` rule kept alongside.
- At: `specs/run-metadata/spec.md:26-33` (the three conditions; "no `.git` entry (file, directory
  or symlink, checked with `os.path.lexists`) exists in the calling directory, made absolute, or in
  any of its parents"); scenario "a visible repository never yields the baked commit" (e)–(h), at
  `specs/run-metadata/spec.md:125-138`; `design.md:57-82` (D3); `tasks.md:109` (`_repository_visible`).

**R3. Git workflow 1.** "Task 4.1 contradicts itself on ordering and its TDD claim ... Move 4.1
into the group 1 red commit, or make it its own first test commit ... Rewrite the claim as a
characterization test." Also **Correctness F4**: "Fix the 4.1 sentence to: 'all rows pass on main;
the table cannot fail for the new branch, which is covered by 1.1.'"
- The table test is now task 1.1, the first commit, labelled a pin that is green on main.
- At: `tasks.md:22-24` ("**Pin (green on main).** ... a regression pin, not red/green");
  `design.md:127-130`.

**R4. Git workflow 2.** "Task 3.1 is mislabelled and mis-ordered ... Put 3.1 in the same commit as
the 1.3 green, or directly after it."
- Now task 2.1, directly after the reader's green commit (1.4), labelled a pin on private
  functions.
- At: `tasks.md:78-88`.

## IMPORTANT

**R5. Spec 1 I-6 / Docs §1 (first).** "Make the field-surrogate delta a MODIFIED requirement that
replaces the bullet at line 1013 in place."
- Now MODIFIED, with the full original text. A diff shows only 3 original lines changed, each on
  purpose.
- At: `specs/field-surrogate/spec.md:32-46` (the new bullet next to the original).

**R6. Spec 1 I-1.** "Specs should state behavior, not how the test suite is organised ... Drop the
counts, or say 'at the time of writing' in design.md."
- Counts, dates and file names were removed from the spec scenarios and kept in the `design.md`
  D5 table.
- The table scenario stays in the spec, stated as an invariant, because the user asked for every
  committed record to be re-checked by a test.
- At: `specs/field-surrogate/spec.md:238-247`; `design.md:118-126`.

**R7. Spec 1 I-2 / TDD S1 / Correctness F9.** "`<detail>` 'SHALL name the `source` value found',
but no scenario asserts it ... Name the absent case explicitly, and test both."
- The detail now names the failed condition, and an absent `source` reads differently from `null`.
- A scenario pins the full messages, with exact string equality.
- At: `specs/field-surrogate/spec.md:40-42`; scenario "The refusal of a missing dirty says why"
  (`:227-236`); `tasks.md:44-45`.

**R8. Spec 1 I-3.** "Add 'in a directory with a Windows `.git` pointer file' to the GIVEN."
- **Not applied literally.** Under the R2 rule, a `.git` pointer file blocks the baked commit by
  itself, so (c)/(d) would pass even with the `ValueError` rule deleted.
- Instead, `_worktree_retry_env` is replaced to return a retry environment, as
  `tests/test_git_dirty.py:706` already does. The directory is asserted to have no `.git` at or
  above it, so the `ValueError` condition alone decides.
- This meets the reviewer's aim, that the retry really runs, without masking the rule under test.
- At: `specs/run-metadata/spec.md:113` and `:130-131`; `tasks.md:100-102`.

**R9. Spec 1 I-4.** "Two scenarios assert the same outcome and can drift ... the cross-reference
'(previous requirement)' ... is wrong or ambiguous. Name it."
- The second requirement's scenario keeps only `MOSQUITO_CFD_COMMIT` unset. The baked behaviour is
  asserted once, in the first requirement.
- The cross-reference now names the requirement in full.
- At: `specs/run-metadata/spec.md:180-181` (named cross-reference).

**R10. Spec 1 I-5 / Docs §1.** "Impact ... is incomplete": `snapshot.py:91`,
`metadata_capture.py:107` and `:19`, the `benchmarks/metadata.py` touch points, `CHANGELOG.md`, the
tests, and the `runner.py` docstring.
- All are now listed.
- `metadata_capture.py:19` stays accurate: its docstring names both source strings as values, and
  it is a docstring, which the AST test excludes.
- At: `proposal.md:51-64`; `tasks.md:50-55, 85-86, 107-114`.

**R11. Docs §2 (DRY).** "The 'why the baked source is safe' rationale appears 4 times ... keep the
full rationale only in `design.md`."
- The proposal now keeps only the problem statement. The specs keep one sentence each and point to
  the other capability or to D4. The full rationale is only in `design.md`.
- At: `proposal.md:3-19`; `specs/surrogate-comparison-bench/spec.md:9-11`.

**R12. Docs §3.** "A spec requirement with two BREAKING (minor) notes from different changes is
confusing ... '**BREAKING (minor, #234):** ...'". Also Docs §5: "They are better marked
`**BREAKING (minor):**` ... belongs under `### Changed`."
- At: `specs/run-metadata/spec.md:46` ("**BREAKING (minor, #234):**"); `proposal.md:37`;
  `tasks.md:143-146` ("`### Changed` ... **BREAKING (minor)**").

**R13. Docs §1 (`benchmarks/metadata.py` text).** "Lines 292-296 say 'If both the direct query and
that retry fail, this checks for `MOSQUITO_CFD_COMMIT`'. That is now wrong."
- At: `proposal.md:54-56` (the docstring line ranges and the backstop comment); `tasks.md:106-113`.

**R14. Correctness F3.** "Correct the D3 rationale everywhere ... a NUL path is exactly the case
where git did not run."
- The "ValueError means git ran" claim is gone everywhere. The wording is now the reviewer's: "A
  `ValueError` is unexpected: either git ran and its output could not be parsed, or the arguments
  were invalid before git started."
- At: `specs/run-metadata/spec.md:27-29`; `design.md:62-65`.

**R15. Correctness F5.** "Corrected rule: 'With no `dirty` key, `run_provenance` SHALL accept `git`
only when its key set is exactly `{"commit", "source"}` and `source` is ... `BAKED_COMMIT_SOURCE`.'"
plus refusal cases `diff_hash`, `branch`, `error`.
- Adopted, as the user chose. `repository` was added as a fourth extra key.
- At: `specs/field-surrogate/spec.md:35-37`; refusal list `:129-134`; `tasks.md:38`.

**R16. Correctness F5(a).** "Recommend: a block that has both `dirty` and `source` is refused."
- **Declined.**
  - A present `dirty` is a measurement and is judged by the existing rule.
  - No writer emits `dirty` with `source` (verified by the reviewer).
  - Refusing it would turn a passing test fixture (`tests/test_field_surrogate_corpus.py:1117`)
    into a failure, on the strength of a shape that cannot occur.
- The accepted case `{commit, dirty: false, source: "cli-override"}` stays pinned as a positive
  scenario, so this decision is visible and changing it takes a deliberate edit.
- At: `design.md:39-41`; `specs/field-surrogate/spec.md:223`.

**R17. Correctness F6 / TDD I5.** "Skip only when the variable is unset or empty; fail when it is
set but is not a directory ... require `pytest -rs` output." And "Factor a predicate like
`_fine_runs_root()` ... unit-test it for unset, `""`, a file path, and a real directory."
- At: `specs/field-surrogate/spec.md:256-257`; `design.md:134-138`; `tasks.md:132-137`
  (`_fine_runs_root()`, `-rs`).

**R18. Correctness F7.** "Replace 'every consumer that requires a commit refuses it' with:
'`run_provenance` and `extract_git_info` refuse it. `sweep._git_commit` records the error string as
the commit (#235). The bench records the error state and runs under `--allow-dirty`.'"
- At: `design.md:84-87`; `proposal.md:67-68`.

**R19. TDD I1.** "Mutant 1.4(c) 'drop the `isinstance(source, str)` check' cannot be killed."
- The `isinstance` check was dropped from the design. The reason is recorded, and the rule for
  listing equivalent mutants is now in the task preamble.
- At: `design.md:42-43`; `tasks.md:18`.

**R20. TDD I2.** "Missing refused case `{commit, source: "docker-image-build-arg", dirty: null}` ...
Add a mutant: detect 'absent' with `.get(...) is None` instead of `"dirty" not in git`."
- At: `specs/field-surrogate/spec.md:128-129` (`true`, `"no"`, `null`, `0` with the baked source,
  and `"false"`); `tasks.md:39`; mutant (d) at `tasks.md:60`.

**R21. TDD I3.** "Add a case with `subprocess.run` raising `FileNotFoundError` (git not installed)
and a valid `MOSQUITO_CFD_COMMIT`, expecting the baked dict. Add a mutant '(e) set the flag on
OSError'."
- At: `specs/run-metadata/spec.md:144`; `tasks.md:97-99`; mutant (d) at `tasks.md:121`.

**R22. TDD I4.** "Add an AST check: no `ast.Constant` equal to `"docker-image-build-arg"` in any
`src/mosquito_cfd/**/*.py` except `_provenance.py`. ... Add a mutant '(f) re-introduce a local
literal under another name'."
- At: scenario "the source string has one definition", `specs/run-metadata/spec.md:149-154`;
  `tasks.md:104-105`; mutant (j) at `tasks.md:127`.

**R23. Git workflow 3.** "Use `from mosquito_cfd import _provenance` plus `getattr`."
- At: `tasks.md:46-48`.

**R24. Git workflow 4.** "Say in 2.2's commit body that the first assertion needs 1.3."
- Superseded. The writer group (now 3) comes after the reader's green (1.4). Its constant test is
  the AST scenario, which is red on main because the literal is present there.
- At: `tasks.md:104-105`.

**R25. Git workflow 5.** "Task 1.2's audit belongs before the red commit ... write 'audit found
none'."
- At: `tasks.md:28-32`.

**R26. Git workflow 6.** "Leave 5.1 for last ... add a `### Changed` (BREAKING) subsection if
absent."
- At: `tasks.md:143-146`.

**R27. Git workflow 7.** "[The Z: test] can only be verified after 1.3 ... Confirm the skip with
the variable unset in the same commit body."
- Task 4.1 comes after both green commits, and its predicate unit tests cover the skip and fail
  conditions in CI.
- At: `tasks.md:131-139`.

## Suggestions taken

- TDD S3: the precedence case (bad commit, no `dirty` → `git.commit`) is in the message scenario,
  and mutant (e) covers it.
- TDD S4: the baked shape was added to `test_refusals_happen_before_any_write`, with a `dirty:
  false` control.
- TDD S5: `-z`, POSIX keys, UTF-8, and git env vars stripped. Mutant (m) flips a `no git object`
  row.
- TDD S7: `_baked_commit_env` is replaced with a function that fails if called.
- TDD S8: verification commands spelled out (`tasks.md:148-151`).
- Correctness F8: recorded in D4 why the pin is on `_validate`'s own rule.
- Correctness F10: both Limits added (`design.md:140-150`).
- Spec S-2: present-`dirty` precedence stated in the spec, at `specs/field-surrogate/spec.md:33-34`.
- Git workflow 9: two PRs, proposal first (`tasks.md:3-7`).

## Suggestions not taken

- Spec S-6 (`[parallel]` markers): the groups share `tests/test_provenance_missing_dirty.py` and a
  constant, so they are sequential.
- Docs: moving "SHALL be defined once" out of the spec. The spec keeps it, because a test enforces
  it (the AST scenario), which makes it observable behaviour of the source tree.
