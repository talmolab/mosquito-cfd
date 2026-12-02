# Review reconciliation, round 1

Round 1 reviewers:
- 1 Spec quality (sonnet)
- 2 TDD (opus)
- 4 Documentation (sonnet)
- 5 Git workflow (sonnet)

Skipped:
- 3 CI/build: no workflow, Docker, dependency or packaging change.
- 6 Math/physics: git provenance tooling only.

Verdict: **BLOCKED**. Three design errors were proven by reproduction. The design was revised to
drop `git diff` entirely (design D3).

## Blocking

### B1 (TDD): `git diff` writes the index

> "**`--no-optional-locks` does not stop `git diff` writing the index.** … `[--no-optional-locks]
> diff: a0fa442c -> 46b8aa30 (writes anyway; GIT_OPTIONAL_LOCKS=0 too)` … The spec says 'never
> writes the index'. That is false whenever the tree is dirty. … **Fix:** use
> `git diff-index -p HEAD <flags>`, which is plumbing. **Test to add:**
> `test_get_git_info_does_not_write_index_when_dirty`."

**Addressed** by removing `git diff` altogether (design D3), not by switching to `diff-index`.

- **Why the reviewer's mechanism was not used.** It fixes only this fault. B2 and B3 would still
  need more flags.
- **How the alternative was checked.** We reproduced that `status --no-optional-locks` and
  `ls-files -v -s` leave the index md5 unchanged on a stale index.

**Where:**
- spec, "read-only and fails whole": "It SHALL NOT run any command that writes the repository's
  index (such as `git diff`)";
- scenario "metadata capture does not write the index, clean or dirty";
- tasks 3.1 `test_get_git_info_does_not_write_index` (parametrized clean and dirty, `os.utime`);
- mutant s, "keep the old `git diff` call".

### B2 (TDD): status rename output depends on config

> "`status.renames=false: D  r.txt|A  r2.txt|` … **Fix:** add `--no-renames` to the `status`
> command."

**Addressed literally.** The command is
`status --porcelain=v1 -z --untracked-files=all --no-renames --ignore-submodules=none`. We
reproduced identical output under `status.renames=true` and `false`.

**Where:**
- design D1, table row 4;
- spec, "entries come from `--porcelain=v1 -z` output with rename detection off";
- config scenario `status.renames=false`;
- mutant c.

### B3 (TDD): `--binary` output depends on `core.compression`

> "On the same state, the default gave `c5cc44ce8d6f`, `core.compression=0` gave `54020f00a305`
> … **Fix:** pass `-c core.compression=1`, or hash binary blobs separately. Add
> `core.compression=9` to the hostile list."

**Addressed** by the reviewer's second option, generalised. Every changed path's bytes are hashed
separately (the `worktree` markers), and its index entry is recorded by object id. No patch text
is hashed. `core.compression=9` is in the config scenario.

**Where:**
- design D3/D4;
- spec `worktree` and `index` keys;
- config scenario list;
- golden state "a tracked binary edit".

### B4 (TDD): fixture isolation leaks

> "`$XDG_CONFIG_HOME/git/ignore` containing `new.py` hid the untracked file. … `GIT_CONFIG_PARAMETERS`
> and `GIT_CONFIG_COUNT/KEY_0/VALUE_0` both leaked … A user-set `GIT_OPTIONAL_LOCKS=0` would let
> mutant b survive. **Fix:** delete every `GIT_*` variable with `monkeypatch.delenv`, then set
> `HOME`, `USERPROFILE` and `XDG_CONFIG_HOME` to tmp dirs."

**Addressed literally.** Where: design D7, "Environment".

### B5 (TDD): spec and fakes contradict each other

> "The spec says 'Every git command SHALL run with `--no-optional-locks`'. D6 and the D8 fakes
> assume only the new calls carry it. … **Fix:** make the fakes strip the flag and then dispatch
> on the subcommand. Pin the exact argv in a separate test."

**Addressed literally.** The spec now names `status` and `ls-files` only.

**Where:**
- spec, "SHALL run its `status` and `ls-files` commands with `--no-optional-locks`";
- design D7, "Argv fakes";
- task 2.2;
- `test_git_argv_exact` and the scenario "the git command lines are pinned".

## Important

**I1 (Spec): split the ADDED requirement into three.**

> "Split into three: (a) … dirty, from the repository top level … (b) … versioned,
> config-independent digest … (c) … never writes the index and fails whole on a git error."

Done. Where: the three `### Requirement:` headers in the spec delta.

**I2 (Spec): the MODIFIED sentence is vacuous, with a dangling cross-reference.**

> "Rewrite: '…SHALL NOT be invoked, and the first collection's output SHALL be returned unmodified,
> for any case where…'. … drop the 'once each' clause. … Reflow it."

Done verbatim. "Once each" is gone; the command sequence is pinned in design D1 and by
`test_git_argv_exact`. The common-case scenario's THEN now reads "returns the first collection's
git-info dict unmodified".

**I3 (Spec): missing scenarios.**

> "WSL retry with the new semantics … the biggest gap"; "Failure ordering … with a Windows pointer
> present, the retry is attempted"; "Unchanged fields"; "Paths with odd characters"; "Renames …
> how 'untracked file path' is derived"; "Clean tree".

Added these scenarios:
- "the Windows-worktree retry reports the same dirty semantics";
- "a failing status call triggers the Windows-worktree retry";
- "a clean tree is clean", which covers `branch`, `commit` and the absence of `diff_hash`;
- "unusual path names".

Renames: with `--no-renames`, every entry names exactly one path, and the spec defines changed paths
as "every path named in `status`, with a trailing `/` removed, together with every hidden path".

The reviewer's claim that a non-UTF-8 path raises `UnicodeDecodeError` is **not accepted**.
`run_kwargs` already sets `errors="replace"` (`metadata.py:76-77`). The resulting behaviour (the path
reads as `missing`) is stated in design D4 under "Accepted limits".

**I4 (Spec): the `contents` markers have no scenario, and the dict cannot be observed.**

Added the scenario "worktree markers". Task 3.1 unit-tests a module-level `_worktree_marker(path)`
helper.

**I5 (Spec/TDD): pin the status-only states.**

> "State A: stage an edit to `a.txt`, then restore the worktree copy … State B: the same …"
> (Spec); "Do not use the design's 'index-only mode change' … platform-dependent" (TDD).

The spec scenario now uses `X` versus `Y` staged into `a.txt`. These are now distinct because
`index` records the blob id, which also removes the reviewer's noted collision. The mode-change
example is gone.

**I6 (Spec): over-specification.**

> "The 11-flag `git diff` list and the `git status` argv belong in design D4/D2. The spec should
> state the properties."

Done. The spec states the properties: rename detection off, every untracked file listed,
submodules not ignored, independence from config. The exact argv lives in design D1, pinned by
`test_git_argv_exact`.

**I7 (TDD): the failing-status test survives `check=True` mutants on the other commands.**

> "Parametrize it over all four checked commands … As planned, dropping `check=True` from three of
> them survives."

Done, over the three checked commands that remain: `show-toplevel`, `status` and `ls-files`. Where:
task 3.1 `test_failing_git_command_fails_whole_collection`, and mutant o.

**I8 (TDD): the hostile-config test is mostly inert.**

There is no `git diff` any more, so `diff.algorithm`, textconv, `diff.external` and
`diff.mnemonicPrefix` cannot reach the hash. The config scenario now uses the settings that do
affect `status`/`ls-files`: `status.renames`, `status.showUntrackedFiles=no`,
`diff.ignoreSubmodules=all` with a dirty gitlink, and `core.abbrev=12`.

**I9 (TDD): missing tests.**

> "`test_golden_state_composition` … `test_git_argv_exact` … `test_untracked_newline_name` …
> `test_bench_driver_refuses_untracked`"

All added:
- golden composition: spec "the payload format is pinned", design D7 "Golden state";
- argv: task 3.1;
- newline: `test_unusual_path_names`;
- bench driver: task 3.1, Integration.

**I10 (TDD): the Red prediction contradicted itself, and the hidden/rename asserts need contents
digests.**

Fixed:
- task 3.1 gives an explicit Red/Guards split;
- tasks 3 and 4 are one commit (see I12), so content digests exist when the hidden test runs.

**I11 (TDD): run under WSL.**

> "Add `uv run pytest tests/test_git_dirty.py` under WSL Linux before pushing."

Done. Where: tasks 3.2 (golden constant) and 5.2.

**I12 (Git): merge tasks 3 and 4; do not stub `contents`.**

> "A stub leaves a commit that emits `version: 2` payloads whose hash silently ignores untracked
> content."

Done; group 3 is one commit. This **overrides** Spec reviewer suggestion "Pick one: land `contents`
as a stub", for the Git reviewer's stated reason.

**I13 (Git): ordering, `.gitignore` placement, closing keywords, rollback.**

All done:
- task 2 is marked "must land before task 3";
- the `.gitignore` entries go mid-file (task 1.2);
- the rule against closing keywords covers commit bodies and pasted output (Conventions, task 6.2);
- the rollback is design D8.

**I14 (Docs): DRY.**

> "Remove the flag list and payload keys from proposal.md … Replace the D3 code block and the D5
> marker table with a pointer to the spec … The docstring should state the semantics in about five
> lines … and end with 'Normative rule: openspec/specs/run-metadata'."

Done:
- `proposal.md` has no flags or keys;
- `design.md` opens by deferring to the spec, keeping only the exact argv and the reasons;
- task 4.1 gives the docstring rule.

The marker table remains in design D4 as a summary. It is a short table, and the spec is named as
normative above it.

**I15 (Docs): `comparison_figure.py:609` is now overstated.**

Fixed by task 4.2, and removed from D9.

**I16 (Docs): README "clean tree" wording; changelog credits; apex edit.**

- Task 4.3 widens the README edit.
- Task 4.4 drops personal credit and uses the file's `**BREAKING:**` form.
- The apex edit (old 5.3) is dropped. D9 says why.

**I17 (Docs): the "Why" section is too long, and the narrative refers to chat.**

Rewritten as three sentences. Chat-history wording was removed from the design: "Decisions taken
with the user (2026-12-01)" became "User decisions". The "both" versus "five" reviewer count is
reconciled to five.

## Suggestions not taken

- **Rename the change to `fix-git-dirty-detection`** (Spec 8). Not worth renaming: the branch and
  worktree already exist.
- **A separate proposal PR** (Git), following #230's convention. Left to the user at approval.
- **Replace "BREAKING" with "Behaviour change"** (Docs). Kept "**BREAKING:**", to match the
  changelog's existing usage at line 162.
