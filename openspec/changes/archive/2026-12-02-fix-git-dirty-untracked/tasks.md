# Tasks: fix-git-dirty-untracked (#187)

## Conventions

Each feature commit goes red → green, and its body holds the test output under two headings:

- **Red**: the tests that fail, with their failure.
- **Guards**: the tests that pass both before and after, listed by name only.

**Running tests:** `unset VIRTUAL_ENV; PYTHONDONTWRITEBYTECODE=1 uv run pytest <files> -p no:cacheprovider`.

**Commit messages:**
- Every one ends `(advances #187)` and carries our `Co-Authored-By` trailer.
- The implementation commit (task 3) also carries
  `Co-authored-by: Jwalith <232281058+jwalith4418-Mj@users.noreply.github.com>` as a trailer,
  after a blank line.
- No commit message or pasted output contains a closing keyword ("fixes", "closes", "resolves")
  next to an issue or PR number.

**Real-repo tests** use `_make_repo` (design D7). No test depends on the developer's git config or
environment. `tests/test_git_dirty.py` imports the module as `mc` and never imports
`_worktree_marker` at the top of the file.

## 0. Pre-flight

- [x] 0.1 Commit the approved proposal, `openspec/changes/fix-git-dirty-untracked/` only:
  `docs(openspec): propose fix-git-dirty-untracked (advances #187)`. Later review edits go in
  further `docs(openspec):` commits, before task 1.
- [x] 0.2 Check that the branch is `fix-git-dirty-untracked` and HEAD is that commit. Then run
  `uv sync --frozen --group viz`.
- [x] 0.3 Baseline: run these and record the counts.
  - `tests/test_benchmarks_metadata.py`
  - `tests/test_metadata_capture.py`
  - `tests/test_surrogate_bench_cli.py`
  - `tests/test_comparison_guards.py`
  - `tests/test_settling_preregistration.py`

## 1. Fixture and `.gitignore`

- [x] 1.1 Create `tests/test_git_dirty.py`.
  - Add `_make_repo(tmp_path, monkeypatch)` and `_git(repo, *args)` (design D7). Include an
    `_isolate_env(monkeypatch, tmp_path)` helper that both `_make_repo` and the `.gitignore` test
    use.
  - Guard: `test_fixture_repo_is_clean` calls `get_git_info` on a fresh fixture, from the top level
    and from a subdirectory, and asserts `dirty is False`. It must stay green after task 3.
- [x] 1.2 **Test first:** `test_repo_gitignore_covers_tool_output`.
  - Parametrized over `wandb/run-1/files/x`, `build/lib/x.py`, `dist/x.whl` and
    `.claude/worktrees/w/x`.
  - Runs `git check-ignore --no-index -v <path>` with `cwd` set to the repository root (from
    `__file__`), under `_isolate_env`.
  - Asserts the output starts with `.gitignore:`.

  Red (checked in review): `wandb/`, `build/` and `dist/` exit 1. `.claude/worktrees/` reports
  `.git/info/exclude`.
- [x] 1.3 Add the four entries, each with a one-line comment saying who writes it. Put them beside
  related entries, not at the end of the file, because #204 edits a different block:
  - `/build/` and `/dist/` in a new "Build output" block after "Python / uv";
  - `wandb/` and `.claude/worktrees/` under "AI assistant local state".

  Green. Commit: `chore(gitignore): ignore wandb/, /build/, /dist/ and .claude/worktrees/ (advances #187)`.

## 2. Argv fakes (no behaviour change; must land before task 3)

Without this, task 3 turns `test_benchmarks_metadata.py` and `test_metadata_capture.py` red with
`AssertionError` on unknown argv.

- [x] 2.1 Rewrite the dispatch in `_fake_success_run` (`tests/test_benchmarks_metadata.py`) and
  `_fake_subprocess_run` (`tests/test_metadata_capture.py`):
  - strip a leading `--no-optional-locks`, then match on the subcommand;
  - `rev-parse --show-toplevel` returns `kwargs["cwd"]`, matched before the generic `rev-parse`;
  - return `bytes` exactly when none of `text`, `universal_newlines`, `encoding` or `errors` is
    set (design D7). `rev-parse --show-toplevel` returns `os.fsencode(kwargs["cwd"]) + b"
"`, and
    `status`/`ls-files` return `b""`.

  Every existing test stays green on current code. Commit:
  `test(metadata): argv fakes answer the new git calls (advances #187)`.

## 3. Dirty semantics and diff_hash v2 (one commit)

- [x] 3.1 **Tests first.** One test per spec scenario, in `tests/test_git_dirty.py` unless noted.
  - Requirement "reports untracked and hidden files as dirty":
    - `test_clean_tree_is_clean`, which adds an `origin` remote and asserts `repository`
    - `test_detached_head_is_detached`
    - `test_untracked_file_is_dirty`
    - `test_gitignored_output_is_clean`
    - `test_result_independent_of_call_location`
    - `test_hidden_edits_are_dirty`, parametrized over skip-worktree and assume-unchanged. It
      asserts the precondition that `git status --porcelain` is empty.
    - `test_worktree_retry_reports_new_semantics`, in `tests/test_benchmarks_metadata.py`, next to
      the existing retry tests
  - Requirement "diff_hash is a versioned digest":
    - `test_untracked_content_edit_changes_hash`
    - `test_status_only_states_stay_distinct`
    - `test_unmerged_path_records_every_stage`. Build the conflict with two branches and
      `git merge`. Read the payload by recomputing it with the test's own assembler, which is also
      used by the golden test.
    - `test_worktree_markers`, a unit test of `mc._worktree_marker`, with the integration assertion
      from the spec. Its cases:
      - a symlink, skipped where `os.symlink` raises;
      - an unreadable file, by `chmod 000` (skipped on Windows or as root) and by a fake raising
        `PermissionError` (all platforms);
      - a file of 1 MiB + 10 bytes, edited after the first MiB.
    - `test_unusual_path_names`. The newline, carriage-return and non-UTF-8 names are skipped on
      Windows.
    - `test_non_utf8_index_path_does_not_break_collection`, on every platform. Enter `badÿ.txt`
      into the index with `git update-index -z --index-info` and commit it. This is the only test
      that kills an `os.fsdecode` mutant on Windows.
    - `test_repo_under_non_utf8_directory`, Linux only.
    - `test_overridden_settings_do_not_change_hash`
    - `test_diff_hash_golden`: the literal constant, and an independent recomputation from git
      output the test parses itself.
  - Requirement "read-only and fails whole":
    - `test_get_git_info_does_not_write_index`, parametrized clean and dirty. It uses `os.utime`
      to set an mtime 1000 s in the past, not `touch`.
    - `test_failing_git_command_fails_whole_collection`, parametrized over `--show-toplevel`,
      `status` and `ls-files`. It records the calls and asserts the failing command was reached.
      The fake returns `returncode=128` and raises only `if kwargs.get("check")`, so mutant o is
      killed.
    - `test_missing_origin_does_not_fail_collection`
    - `test_failing_status_triggers_worktree_retry`, in `tests/test_benchmarks_metadata.py`
    - `test_git_argv_exact`, which records argv and `cwd`, clean and dirty. It also asserts bytes
      mode for commands 3–5.
  - Integration: `test_bench_driver_refuses_untracked`, in `tests/test_surrogate_bench_cli.py`.
    - Use the `corpora` fixture and `_isolate_env`, so the run gets as far as the dirty check.
    - Point `driver.REPO` at a fixture repo containing `new.py`.
    - Replace the fixture's always-clean stub with a spy:
      `monkeypatch.setattr(driver, "get_git_info", spy)`, where `spy` calls the real
      `metadata.get_git_info` and records its result.
    - Assert the recorded result has `dirty is True`, a `diff_hash` and no `error` key.
    - Assert `main(...) == 2`, the output directory does not exist, and stderr contains "dirty".
    - Control: the same repo without `new.py` exits 0.

  Expected Red: everything except `test_clean_tree_is_clean`, `test_detached_head_is_detached` and
  `test_gitignored_output_is_clean`.
  - The clean case of the index test is **Red**: today's `git diff HEAD` rewrites a stale index
    even on a clean tree (round-2 review).
  - `test_worktree_markers` is Red through an `AttributeError` raised inside the test, not a
    collection error.

  Guards: those three, `test_fixture_repo_is_clean`, the `.gitignore` test, and every existing
  test. Record the real split in the commit body.
- [x] 3.2 Implement the spec in `src/mosquito_cfd/benchmarks/metadata.py`:
  - the six-command sequence, with `status` and `ls-files` read as bytes;
  - a module-level `_worktree_marker(path)` that takes an absolute path;
  - a separate bytes-mode kwargs dict for commands 3–5, with decoding by
    `bytes.decode("utf-8", "surrogateescape")`;
  - `ValueError` added to both `except` tuples in `get_git_info`;
  - parsing of the status and `ls-files` output;
  - the payload, encoded with `surrogateescape`.

  Leave `test_diff_hash_golden`'s constant as a placeholder until the implementation and the test's
  independent recomputation agree on Windows. Then run `tests/test_git_dirty.py` under WSL
  (`timeout 600 wsl -e bash -c '…'`; `-lc` hung during review), confirm the same constant and the Linux-only cases, and
  commit.

  Green. Commit: `fix(metadata): untracked and hidden files make git.dirty true; diff_hash v2 (advances #187)`,
  with the #198 author's `Co-authored-by` trailer.

## 4. Documentation and stale text

- [x] 4.1 Update the `get_git_info` docstring in `metadata.py`, in about eight lines:
  - what makes a tree dirty, and that ignored files never do;
  - that `diff_hash` is a `version: 2` digest of the status, the index entries and the
    working-tree bytes of the changed paths, independent of the cwd;
  - one line each for the limits: line-ending, file-mode, case and exclude settings; git's stat
    cache; submodule contents and checkout.

  End with "Normative rule: openspec/specs/run-metadata". Remove the stale inline comments.
- [x] 4.2 Replace `tests/_comparison_guards.py:11-12` with:

  > ``git.dirty`` counts tracked changes and untracked, non-ignored files (see
  > ``get_git_info``); it cannot see ignored files or configuration outside the repository.

  ~~Change `comparison_figure.py:608` to read "…a caller's rcParams or a ``matplotlibrc`` outside
  the repository, which ``git.dirty`` cannot see…".~~ **Not done; see below.**

  ### Why leave `comparison_figure.py` unchanged instead of editing its docstring?

  The committed coarse-vs-fine figures record the sha256 of `comparison_figure.py` in
  `renderer_sources`. `tests/test_committed_comparison_figures.py` fails if that file changes,
  even by a docstring: "renderer_sources differ from the current renderer; re-render all three
  figures". This was observed during implementation, and none of the three review rounds caught
  it. Re-rendering three committed figures is out of scope for a provenance fix. The sentence
  stays as it is, and is still true of the usual case, a `matplotlibrc` outside the repository.
  It will be corrected the next time those figures are re-rendered (design D9).
- [x] 4.3 Update `examples/prelim_sweep/README.md:~279-293`: a clean tree means nothing untracked
  either, and `wandb/` is gitignored, so `--wandb online` from the repository root keeps later runs
  clean.
- [x] 4.4 Add a `docs/CHANGELOG.md` entry under `## [Unreleased]` → `### Fixed`, in the file's
  style, with no personal credit:

  > `get_git_info` reports untracked, non-ignored files and skip-worktree/assume-unchanged files as
  > `dirty: true`, so bench runs and the field corpus refuse such trees. `diff_hash` is a
  > versioned (`version: 2`) digest of the status, index entries and working-tree contents of
  > every changed path. It no longer depends on the working directory, and `git diff` is no longer
  > run, so metadata capture never writes `.git/index`. **BREAKING (minor):** `diff_hash` values
  > differ from earlier records. `wandb/`, `/build/`, `/dist/` and `.claude/worktrees/` are
  > gitignored (`fix-git-dirty-untracked`, #187).

  Commit: `docs: describe the new git.dirty semantics (advances #187)`.

## 5. Verification

- [x] 5.1 Mutation testing, in a separate worktree and never alongside another suite run. Use
  `PYTHONDONTWRITEBYTECODE=1` and restore from saved bytes after each mutant. Run against
  `tests/test_git_dirty.py`, the two fake-based files and `tests/test_surrogate_bench_cli.py`, on
  Windows, then under WSL for the Linux-only cases. Each mutant is killed, or written up as
  equivalent with a reason, in the PR body.

  | | Mutant |
  |---|---|
  | a | drop `--untracked-files=all` |
  | b | drop `--no-optional-locks` (`status`) |
  | c | drop `--no-renames` |
  | d | drop `--ignore-submodules=none` |
  | e | drop `-z` |
  | f | run from `cwd`, not the top level |
  | g | ignore hidden entries |
  | h | detect only `S` hidden entries |
  | h2 | detect only lower-case hidden entries |
  | h3 | leave hidden paths out of the changed paths |
  | i | drop `index` from the payload |
  | j | drop `worktree` from the payload |
  | k | hash names only |
  | l | follow symlinks |
  | m | let `OSError` propagate from the marker |
  | n | map `FileNotFoundError` to `unreadable` |
  | o | drop `check=True` on `show-toplevel`, `status` or `ls-files` |
  | p | `ensure_ascii=True` |
  | q | omit `sort_keys` |
  | r | strip the trailing `/` wrongly |
  | s | keep the old `git diff` call |
  | t | drop `-s` from `ls-files` |
  | u | read only the first 1 MiB chunk |
  | v | read `status`, `ls-files` or `--show-toplevel` in text mode |
  | w | decode with `os.fsdecode` |

  Mutants i, j, p, q and dropping `hidden` from the payload are killed only by the golden constant.
  That is expected; say so. Omitting `sorted(hidden)` is equivalent, because `ls-files` output is
  already sorted. Mutant m is killed on Windows only by the fake-based unit case.

  **Result (at `120d7de`):** 33 mutants, with e, o and v split per command, plus x (drop the
  `ValueError` backstop) and z (drop `hidden`).
  - 31 killed.
  - l (follow symlinks) survives only on Windows, which lacks the symlink privilege. It is killed
    under WSL by `test_worktree_markers`.
  - y (`sorted(hidden)` → `hidden`) is equivalent. `ls-files` emits byte-sorted paths, which match
    the `str` order except for a raw non-UTF-8 byte against a character at U+E000 or above. Even
    there the hash stays deterministic.
  - **x survived. It was a real gap**: nothing reached the `ValueError` backstop. Closed by
    `test_nul_in_repo_path_is_reported_not_raised` (`subprocess` raises `ValueError` for an
    embedded NUL) and `test_malformed_ls_files_record_is_reported_not_raised`. Both pass, and both
    fail with x applied. The source file was restored byte-for-byte (sha256 `0223979d…`).
  - The per-mutant logs are in the session scratchpad. They are summarised in the PR body.
- [x] 5.2 Run `uv run ruff check`, `uv run ruff format --check`, the full non-GPU suite
  (`uv run pytest -m "not gpu"`) on Windows, `tests/test_git_dirty.py` under WSL, and
  `openspec validate fix-git-dirty-untracked --strict`.
- [x] 5.3 Reconcile the implementation against the proposal, design and spec delta. Record any
  deviation as a `### Why N instead of M?` section here and in the design, and file an issue for
  any bug found.

- [x] 5.4 Pre-PR self-review (`/pre-merge-check` Phase 3.5, `/review-pr` in branch mode at
  `7aed639`). Five reviewers, verdict COMMENT, no blocking findings. The important findings and
  what was done:
  - **The `ValueError` backstop was silent.** In the image, it falls back to a baked commit with
    no `dirty` key, which `_provenance` accepts. Fixed: the `ValueError` is now logged at warning
    level; git and OS failures, which are expected, are not. `_provenance` treating a missing
    `dirty` as unknown predates this change and goes to a follow-up issue (6.1).
  - **Sparse checkouts are always dirty** (excluded files are skip-worktree). Two reviewers
    reproduced this. Documented as a limit in the spec, the docstring and the changelog, rather
    than exempted: nothing here uses sparse checkout.
  - **A record does not say which hash version made it.** The spec now says a `diff_hash`
    recorded at a commit containing this rule is version 2. A new record key was not added.
  - **A path under a regular file** was `missing` on Windows but `unreadable` on Linux. It is now
    `missing` on both (`NotADirectoryError`).
  - **The golden hash relied on git's default object format.** The fixture now runs
    `git init --object-format=sha1`.
  - **Pipelines recording later steps as dirty.** The changelog now says to commit or gitignore
    each step's output first.
  - **Cost on a dirty tree** is documented. `sweep._git_commit` uses only `commit` and still
    pays for the full check; a plain `rev-parse` there is left to follow-up 6.1, because it
    touches `sweep.py`.
  - **Tests:**
    - the duplicated fake helpers moved to `tests/_git_fakes.py`;
    - the `.gitignore` test rejects a negated pattern;
    - the marker test covers a path under a file and an embedded NUL;
    - the argv test asserts no `env` on the first attempt;
    - the hidden list is de-duplicated, as the test oracle already was.
  - Red/green: the logging test was red on Windows; the `NotADirectoryError` case was red under
    WSL with only that clause reverted. Both are green, and the source was restored byte-for-byte.

  ### Why document the sparse-checkout limit instead of exempting it?

  Exempting it would need another git call (`core.sparseCheckout`) and a rule for when an `S` entry
  is "expected". Nothing in this repository uses sparse checkout. The limit is stated and can be
  revisited if that changes.

## 6. Follow-ups, PR structure and PR #198

- [x] 6.1 File follow-up issues (#233, #234, #235, filed 2026-12-02):
  - share one porcelain/hidden-file helper between `benchmarks.metadata` and
    `force_surrogate.settling` (blocked until #204's freeze ends);
  - `_provenance` should treat a missing `git.dirty` as unknown, as `surrogate_bench.runner`
    already does;
  - `sweep._git_commit` should use a plain `rev-parse HEAD` rather than the full dirty check.
- [x] 6.2 PR structure: **one PR** (the user's choice, 2026-12-01). Task 0's proposal commit is
  its first commit, followed by tasks 1–5.
- [x] 6.3 Write the PR body (PR #232; the squash commit `ca82ceb` kept the trailer):
  - say `Fixes #187` exactly once;
  - refer to #198 only as "supersedes PR #198 by @jwalith4418-Mj", with no closing keyword near it;
  - include the mutation results and the rollback note (design D8);
  - before the user merges, check that the squash preview keeps the `Co-authored-by` trailer.
- [x] 6.4 After merge, close #198 (closed 2026-12-02) with a thank-you comment. It links our PR, says what was kept (the
  `status --porcelain` approach) and what changed, and notes the co-author credit.
