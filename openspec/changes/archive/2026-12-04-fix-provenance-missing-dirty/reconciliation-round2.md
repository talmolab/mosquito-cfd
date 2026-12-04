# Reconciliation, review round 2 (2026-12-03)

> Anchors regenerated after round 3. Where round 3 changed a round-2 answer (the `abspath`
> reasoning, the deleted-cwd classification, the pins), see `reconciliation-round3.md`.

Round 2 reviewed the round-1 revision:
- 1 Spec quality (sonnet): no BLOCKING;
- 2 TDD (opus): 1 BLOCKING;
- 6 Correctness (opus): 1 BLOCKING, the same defect.

Docs and git workflow were not re-run: their round-1 findings were reconciled in round 1, and this
revision changed no commit structure beyond what round 1 settled. CI/CD stays skipped.
`openspec validate --strict` passes. Diffs of every MODIFIED requirement against the live specs show
only intended changes.

Each BLOCKING and IMPORTANT finding is quoted, then answered, with the line where its mechanism now
appears. Line numbers below were computed from unique phrases by a script, not typed by hand.

## BLOCKING

**S1. TDD B1 / Correctness B1.** "`os.path.lexists` never raises, so 'fail closed' can't happen,
and test (h) / mutant 3.3(h) cover a path production never takes." The specified replacement: "Each
candidate is checked with `os.lstat` (symlinks not followed): `FileNotFoundError` or
`NotADirectoryError` means no entry; any other `OSError`, or a `ValueError`, counts as an entry."
Also: "(h) `os.lstat`, looked up through `mosquito_cfd.benchmarks.metadata`'s `os` module, is
replaced by a function that raises `PermissionError` when the path's last component is `.git` and
otherwise calls the real `os.lstat`"; "(h2), POSIX only, skipped when `os.geteuid() == 0`"; "(h3),
POSIX only. A dangling `.git` symlink"; and the positive control "a `repo_path` that is a regular
file".
- Adopted as specified, including the explicit ban on `lexists`/`exists`/`Path.exists`. The fake is
  delegating. (h2) and (h3) are added, and the regular-file positive control is in the "still used"
  scenario.
- At:
  - `specs/run-metadata/spec.md:37` (`os.lstat`, looked up at
    call time);
  - `specs/run-metadata/spec.md:40`;
  - (h) `specs/run-metadata/spec.md:160`;
  - (h2) `specs/run-metadata/spec.md:165`;
  - (h3) `specs/run-metadata/spec.md:167`;
  - regular file `specs/run-metadata/spec.md:187`;
  - `design.md:97`;
  - mutants (k) and (l) `tasks.md:204`.

## IMPORTANT

**S2. Correctness I1 / Spec I-3.** "The 'superset' claim in D3 is false; fix the walk and the
text ... walk the union of `Path(os.path.abspath(repo_dir))` and `Path(os.path.realpath(repo_dir))`
and their parents ... Add the bare-repository case to Limits."
- Adopted: an `abspath` ∪ `realpath` walk, with the symlink scenario (i) and the relative-path case
  (f2).
- The "superset" sentence is replaced with the reviewer's wording, and the bare-repository case is
  added to Limits.
- At:
  - `specs/run-metadata/spec.md:32`;
  - (i) `specs/run-metadata/spec.md:170`;
  - (f2) `specs/run-metadata/spec.md:156`;
  - `design.md:108`;
  - `design.md:209`;
  - mutants (i) and (j) `tasks.md:202`.

**S3. Correctness I2 / TDD I1 / Spec I-2.** "Replace with one template: `<detail>` SHALL be
exactly `is absent, so git must be exactly {'commit', 'source'} with source
'docker-image-build-arg'; got keys <K> and source <S>`."
- Adopted verbatim: the Correctness wording, chosen over TDD I1's three-way precedence because one
  template removes the precedence question. The scenario lists one literal expected ending per
  case, including TDD I1's `{commit, diff_hash}` case.
- At:
  - `specs/field-surrogate/spec.md:42`;
  - `specs/field-surrogate/spec.md:247`;
  - `design.md:52`.

**S4. Correctness I3 / TDD I1.** "Mutant 1.5(d) (`git.get("dirty") is None`) survives every
field-tag test ... Add ... `{commit, source: "docker-image-build-arg", dirty: null}`, whose message
is the present-`dirty` one (`must be false when present, got None`)."
- At:
  - `specs/field-surrogate/spec.md:250`;
  - killer named at `tasks.md:82`.

**S5. Correctness I4.** "`spec.md:37-39` ('only when no git repository was visible to the pod') is
false for records written before this change ... Reword to: 'That shape is the only one
`get_git_info` writes without `dirty`; since this change it writes it only when no repository is
visible.' Add to the design Limits ..."
- At:
  - `specs/field-surrogate/spec.md:38`;
  - `design.md:206`.

**S6. TDD I2.** Missing mutants, with their tests: empty `GIT_DIR`; no absolutization; `exists`
instead of `lstat`; walking into siblings; the gate before the retry; dropping `sorted()`; and the
equivalent mutants.
- All added, each with its killer:
  - empty `GIT_DIR`: `specs/run-metadata/spec.md:186`;
  - sibling: `specs/run-metadata/spec.md:190`;
  - mutant table: `tasks.md:198` to
    `tasks.md:214`;
  - `sorted()` mutant: `tasks.md:90`. It is killed deterministically,
    because the fixture's insertion order is not sorted, whatever the hash seed;
  - equivalent mutants: `tasks.md:96` and
    `tasks.md:218`.
- Not listed as equivalent: TDD I2's "writer `Path.resolve()` instead of `absolute()`". The walk
  now includes `realpath`, so dropping it is mutant (j), killed by (i).

**S7. TDD I3 / Correctness S2 / Spec S-7.** "One shared fixture, used by all these tests ...
`monkeypatch.delenv("GIT_DIR", raising=False)`; an independent walk ... not
`mc._repository_visible` ... on a hit, `pytest.fail(...)`. Fail, not skip."
- Adopted: it removes every `GIT_*` variable (Correctness S7), which is a superset of `GIT_DIR`.
- At `tasks.md:125`, and
  `tasks.md:128`.

**S8. TDD I4.** "Task 4.1's mutation step is inverted and cannot run in CI ... factor the body into
`_check_fine_runs(root: Path) -> None`, and unit-test it in CI with synthetic roots ... Also add a
nonexistent path and `" "` to the `_fine_runs_root()` unit tests; both must fail, not skip."
- At:
  - `design.md:180`;
  - `tasks.md:239`;
  - `tasks.md:240`.

**S9. TDD I5.** "Pins (green on main) ... the retry-success AND clause; the 'still used'
`CalledProcessError` case; and the `FileNotFoundError` case ... make the fake record the call and
return a valid SHA, then assert `result == ERROR and calls == []` ... must raise via `pytest.fail`
or `AssertionError`, not `ValueError`."
- At:
  - `specs/run-metadata/spec.md:139`;
  - `tasks.md:165`;
  - `tasks.md:149`.

**S10. Spec I-1.** "`specs/run-metadata/spec.md:8-19` contradicts the new conditions ...
Replacement for line 7-8: '... **and the conditions listed below hold**, it SHALL return ...'"
- At:
  - `specs/run-metadata/spec.md:9`;
  - `specs/run-metadata/spec.md:15`.

**S11. Spec I-4 / Correctness S6.** "`specs/field-surrogate/spec.md:254`: 'there are exactly 27'
contradicts `reconciliation-round1.md` R6 ... Move the skip policy to `design.md` D5."
- The spec scenario now requires the directory names to equal the committed manifest's config
  names. That is stronger than a count, and has no number in it.
- The skip policy is only in `design.md`.
- At:
  - `specs/field-surrogate/spec.md:269`;
  - `design.md:194`.

**S12. Spec I-5.** "Case (b) ... does not say `subprocess.run` is faked ... The final AND ... has no
GIVEN."
- At:
  - `specs/run-metadata/spec.md:131`;
  - `specs/run-metadata/spec.md:142`.
- On naming private functions: accepted. The existing spec already names `_collect_git_info` and
  `_worktree_retry_env` in its scenarios, and the tests patch them.

## Suggestions taken

- Spec S-1: the live specs no longer cite the change design. The bench spec carries its own reason
  (`specs/surrogate-comparison-bench/spec.md:12`), and code
  comments point to the spec (`tasks.md:68`).
- Spec S-4: `specs/run-metadata/spec.md:118`.
- Spec S-6: the double blank line is removed.
- Spec task nits: where mutation results go (`tasks.md:18`); the
  docstring moved into 1.4, so 2.1 is test-only (`tasks.md:72`).
- Correctness S1: `specs/field-surrogate/spec.md:251`.
- Correctness S3: `specs/run-metadata/spec.md:56`.
- Correctness S4: `specs/run-metadata/spec.md:31`.
- Correctness S5: `proposal.md:50` and
  `design.md:122`.
- Correctness S7: every `GIT_*` variable is stripped (`design.md:160`), and the AST wording now says "a constant equal to".
- TDD S1: (f) writes `gitdir: /nonexistent`.
- TDD S2: exactly one occurrence (`specs/run-metadata/spec.md:54`),
  and the evasion limit is stated in the test docstring.
- TDD S4: `specs/surrogate-comparison-bench/spec.md:29`.
- TDD S6: mutant (j) `is` vs `==` is killed by the JSON-decoded positives.
- TDD S7: `design.md:178`.

## Suggestions not taken

- Spec S-2 (phrase the bench scenarios at the entry-point level): the second bench scenario already
  runs the real bench entry point. The first deliberately pins `_is_dirty`, the function a future
  unification would change (D4).
