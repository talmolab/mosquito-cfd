# Review reconciliation, round 2

Roster: 1 Spec (sonnet), 2 TDD (opus), 4 Docs (sonnet), 5 Git (sonnet). Subagents 3 and 6 were
skipped, as in round 1. Every round-1 item was re-verified. The ones that came back NOT DONE or
PARTIAL are listed below.

## Blocking

| # | Finding (reviewer's words) | Resolution | Where |
|---|---|---|---|
| R2-B1 | TDD: "On current code, `git diff HEAD` rewrites a stale index even when the tree is **clean** … the clean case is Red, not a Guard." | Accepted. The Red/Guards lists are corrected. | tasks 3.1 "Expected Red" |
| R2-B2 | TDD: "The `driver` fixture … replaces `get_git_info` with a stub that always returns clean … restore the real function, e.g. `monkeypatch.setattr(driver, "get_git_info", mc.get_git_info)`." | Accepted verbatim. | tasks 3.1, Integration |

## Important

### Spec (TDD, Spec)

| # | Finding | Resolution | Where |
|---|---|---|---|
| R2-I1 | Spec and TDD: "Overclaimed config-independence" — autocrlf/eol, filemode, ignoreCase, symlinks, excludesFile, and the stat cache/fsmonitor still change `dirty`. | The claim is narrowed to the settings the command lines override. The others are named in the spec as following git's own rules. | spec, requirement 1 ("…still follows these settings…") and requirement 2 ("SHALL NOT depend on these settings…"); proposal, What Changes |
| R2-I2 | Spec and TDD: the config scenario lists inert settings (`core.abbrev`, `core.compression`, `color.status`, `core.quotePath`). | Dropped. The scenario now lists only the settings that bite: `status.renames`, `diff.renames`, `status.showUntrackedFiles`, `diff.ignoreSubmodules`. | spec scenario "overridden git settings do not change the hash" |
| R2-I3 | Spec and TDD: the submodule's checked-out commit is not captured. Three states hash the same (`f3be806d53c0`). | Stated as a limit. | spec, end of requirement 2 |
| R2-I4 | TDD: "`text=True` turns on universal newlines, so a file named `c\rr` comes back as `c\nr` … run `status` and `ls-files` in bytes mode, decode with `os.fsdecode`, and encode the JSON with `surrogateescape`." | Adopted verbatim. This also removes the round-1 limit that a non-UTF-8 name reads as `missing`. | spec, requirement 2, first paragraph; design D1 "Bytes mode"; scenario "unusual path names" (CR, `c\rr` vs `c\nr`, non-UTF-8); mutant v |
| R2-I5 | Spec: unmerged paths are underspecified. | `index` lists entries "in `ls-files` order"; an unmerged path has one entry per stage. A conflict scenario and test are added. | spec, requirement 2; scenario "an unmerged path records every stage"; tasks 3.1 |
| R2-I6 | Spec: the "git command lines are pinned" scenario points at design D1, which is not normative after archive. | The six commands, their `cwd`s and the shared env are now in the spec. | spec, requirement 3 |
| R2-I7 | Spec (round-1 I3 remainder): `repository` and `"detached"` are not asserted. | Added. | scenario "a clean tree is clean" (origin URL); scenario "a detached HEAD is reported as detached" |
| R2-I8 | Spec: the markers scenario is unobservable through `get_git_info`. | It now names `_worktree_marker`, and adds a file over 1 MiB edited after the first MiB. That is TDD's chunk mutant u. | scenario "worktree markers" |
| R2-I9 | Docs and Spec: the `sha256(b"")` clause in the status-only scenario is a relic of the diff-based hash. | Removed. | scenario "states that only git status sees stay distinct" |

### Tests (TDD)

| # | Finding | Resolution | Where |
|---|---|---|---|
| R2-I10 | TDD: if `test_git_dirty.py` imports `_worktree_marker` at the top, the ImportError stops the whole file from being collected. | Import the module as `mc` and look the helper up inside the test. | design D7, "Module import"; tasks, Conventions |
| R2-I11 | TDD: mutants missing from the table (lower-case-only tags, hidden paths left out of the changed paths, drop `-s`, read only the first chunk). | Added as h2, h3, t, u, plus v (text mode). Mutants killed only by the golden constant, and the equivalent `sorted(hidden)` mutant, are noted. | tasks 5.1 |

### Documentation (Docs)

| # | Finding | Resolution | Where |
|---|---|---|---|
| R2-I12 | Docs: "the D4 marker table still repeats spec lines". | Removed from design D4, which keeps only the reasons. | design D4 |
| R2-I13 | Docs: the changelog "undersells"; and "BREAKING" should match the file. | The entry is rewritten. It uses `**BREAKING (minor):**`, the file's form at line 94. Round 1 wrongly cited line 162. | tasks 4.4 |
| R2-I14 | Docs: task 4.1's "about five lines" cannot carry the limits. | Changed to about eight lines, one per limit. | tasks 4.1 |
| R2-I15 | Docs: task 4.2 never states the replacement text. | The exact replacements for both files are given. | tasks 4.2 |
| R2-I16 | Docs: `visualization-tooling/spec.md:807` names `git diff HEAD`. The reviewer recommended a delta. | **Not taken.** The statement is still true, and a MODIFIED delta must restate a 60-line requirement for a wording change. Deferred to the next change that touches that requirement. | design D9 |

### Proposal and commit plan (Spec, Git)

| # | Finding | Resolution | Where |
|---|---|---|---|
| R2-I17 | Spec: the Why has four sentences, not three. | Merged to three. | proposal, Why |
| R2-I18 | Git: task 1.1 used the D7 environment helper before task 2.1 created it. | Fixture helpers move into commit 1. Commit 2 is the argv fakes only. | tasks 1.1, 2.1 |
| R2-I19 | Spec and Git: Impact omits `tests/test_surrogate_bench_cli.py`. | Added. | proposal, Impact |
| R2-I20 | Git: `proposal.md` says "fixes #187". | Reworded to "advances #187 (closed by the implementation PR)". Closing keywords are read only from commit messages and the PR body, but the wording is now consistent anyway. | proposal, Impact |
| R2-I21 | Git: a separate proposal PR, following the repo's convention. | Framed as a user decision, with the trade-off. | tasks 6.2 |

## Suggestions taken

- The `nest/` vs `nest` keys are now stated. Where: spec, requirement 2, "changed paths".
- The invocation→collection wording change in the MODIFIED requirement is intended. Its scenarios
  keep "exactly one git invocation attempt", which stays true because the first attempt fails at
  `rev-parse HEAD`.

## Not taken

- **Shorten `reconciliation-round1.md` to a table** (Docs). Round 1 stays as written, because it
  quotes the blocking reproductions that justify the redesign. Round 2 uses the table form.
