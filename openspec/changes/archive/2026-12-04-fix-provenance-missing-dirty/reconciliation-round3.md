# Reconciliation, review round 3 (2026-12-03)

Round 3 reviewed only what round 2 changed:
- 2 TDD (opus): 2 BLOCKING, 5 IMPORTANT. The reviewer prototyped the gate with switchable mutants
  on Windows and in WSL.
- 6 Correctness (opus): no BLOCKING, 4 IMPORTANT. The reviewer ran a prototype of the gate on
  Windows, in WSL and inside the local `:fp64` image, and found no false refusal in the pod.

Both BLOCKING findings are about the test plan's accuracy, not the rule. The rule held up under
every path both reviewers tried. `openspec validate --strict` passes. Line numbers below were
computed from unique phrases by a script.

## BLOCKING

**T1. TDD B1 / Correctness I1.** "Mutant 3.4(i) 'walk without `abspath`' has no killer. (f2) does
not kill it ... `realpath('.')` is absolute." Specified replacement: "(i2) where a directory link
can be made: a `repo_path` that is a symlink (POSIX) or directory junction (Windows), inside a
directory holding `.git`, to a directory outside any repository" and "Task 3.4: '(i) walk without
`abspath`: (i2). (i′) walk neither `abspath` nor `realpath` ... : (f2).'"
- Adopted, reworded to use the "directory link" defined at (i). The design's reason for `abspath` is also corrected, using Correctness I1's
  wording: it only over-detects.
- At:
  - `specs/run-metadata/spec.md:173`;
  - `tasks.md:200`;
  - `tasks.md:201`;
  - `specs/run-metadata/spec.md:34`;
  - `design.md:82`.

**T2. TDD B2.** "The five 'still used' cases are not pins at the 3.2 parent; they are red ...
Replacement: 'the five cases assert `result == {...}` only and are pins at the parent commit. A
separate test, red at the parent, asserts `result["source"] is _provenance.BAKED_COMMIT_SOURCE`
for the first case ... looks the name up inside the test'. Also replace 'Red on main' / 'Pins on
main' with 'red / green at the parent commit'."
- Adopted verbatim. The spec's identity clause now applies to the first case only.
- At:
  - `tasks.md:162`;
  - `tasks.md:166`;
  - `specs/run-metadata/spec.md:193`.

## IMPORTANT

**T3. TDD I1 / Correctness I4.** "Mutant 3.4(j) (drop `realpath`) and mutant (o) cannot be observed
on this Windows machine ... with a junction fallback, the prototype killed `no_realpath` and
`no_abspath` locally ... run in WSL, alone, with `... UV_PROJECT_ENVIRONMENT=$HOME/.venvs/mosquito-cfd-wsl ~/.local/bin/uv run --frozen pytest ...`"
- Adopted: the junction fallback, and the WSL command as given.
- At:
  - `tasks.md:157`;
  - `tasks.md:220`;
  - `tasks.md:228`.

**T4. TDD I2 / Correctness I3.** "Mutant 1.5(d) is equivalent under the natural implementation ...
killable only if the code is a single `if "dirty" in git: … else: …`."
- Resolved by choosing the `if/else` shape, which the Correctness reviewer marked as preferred. It
  is recorded as design (not spec, since both shapes behave identically) and as an implementation
  instruction in 1.4.
- At:
  - `design.md:45`;
  - `tasks.md:64`;
  - `tasks.md:83`.

**T5. TDD I3 / Correctness I2.** "A deleted cwd ... the spec text lets the gate fail open there."
Specified replacement: "`FileNotFoundError` or `NotADirectoryError` raised by `os.lstat` of a
candidate means absent. Any exception raised while making the paths (`abspath`, `realpath`) ...
counts as present", plus "(h4) on POSIX: the working directory is changed to a directory under
`<tmp>` that is then removed" and "(r) treat `FileNotFoundError` from making the paths as absent:
(h4)."
- Adopted. The spec takes Correctness I2's wording, which names `FileNotFoundError` for a deleted
  working directory explicitly.
- At:
  - `specs/run-metadata/spec.md:36`;
  - `specs/run-metadata/spec.md:168`;
  - `tasks.md:208`;
  - `tasks.md:183`.

**T6. TDD I4.** "(e), (f) and (f2) are exempt from `no_repo_above`, so they lose the `GIT_*`
stripping ... 'Every case, including (e), (f), (f2), (h4) and (i2), uses `no_repo_above`; the
cases that need a `.git` plant it inside `tmp_path` in the test body, after the fixture has run.'"
- At:
  - `tasks.md:159`;
  - `specs/run-metadata/spec.md:149`.

**T7. TDD I5.** "Mutant 3.4(n) 'walk into … children' has no killer ... '`repo_path`
`<tmp>/cfd/mosquito-cfd`, beside `<tmp>/cfd/IAMReX/.git` and above
`<tmp>/cfd/mosquito-cfd/vendor/x/.git`.'"
- At:
  - `specs/run-metadata/spec.md:190`;
  - `tasks.md:207`.

## Suggestions taken

- TDD S1: the fake records the `.git` paths it raised for, and the test asserts the expected one;
  (h) also kills (m) (`specs/run-metadata/spec.md:164`).
- TDD S2: (h) is parametrized over `ValueError`, and mutant (s) is added
  (`tasks.md:210`).
- TDD S3: the 2.1 mutation sentence is corrected (`tasks.md:121`).
- TDD S4: `tests/_repo_guard.py` plus a `conftest.py` fixture
  (`tasks.md:126`).
- TDD S5: the prefix is built with `_prefix` (`tasks.md:172`).
  The set text is literal (`specs/field-surrogate/spec.md:43`).
  (h2) fakes `subprocess.run` (`specs/run-metadata/spec.md:151`).
- Correctness S1: same as TDD S5.
- Correctness S2: the `docker run` claim is narrowed
  (`specs/run-metadata/spec.md:64`).
- Correctness S3: "only when no repository is visible" is narrowed
  (`specs/field-surrogate/spec.md:38`).
- Correctness S4: uv's `.git` marker is in Limits (`design.md:213`).
- Correctness S5: the backstop line range is now `~311-312` (`tasks.md:188`).

## Round 4 (verification of the round-3 edits)

One opus reviewer checked every round-3 anchor and ran each claimed kill against a gate written
from the spec text, on Windows (junctions) and in WSL (symlinks). It confirmed these kills:
- (i2) kills no-`abspath`;
- (i) kills no-`realpath`;
- (f2) kills the mutant with neither;
- (h4) kills (r);
- the `dirty: None` contrast case kills (d).

It also confirmed that the WSL command works, and that git exits 128 when run from a link inside a
repository that points outside it. It reported no BLOCKING finding. Its IMPORTANT finding:

**R4-1.** "'only when `GIT_DIR` is unset' is false for an empty `GIT_DIR` ... replace with 'Since
#234 it writes it only when no attempt raised `ValueError`, `GIT_DIR` is unset or empty, and no
`.git` entry is at or above the calling directory'."
- At `specs/field-surrogate/spec.md:38`;
  `design.md:32`; `proposal.md:29`.

Suggestions taken:
- mutant (d) is worded for the `if/else` shape (`tasks.md:80`);
- the fake records `os.fspath(path)` (`specs/run-metadata/spec.md:162`);
- the WSL command is wrapped for PowerShell, without `-l` (`tasks.md:229`);
- T1 above is reworded.

## Not taken

None.
