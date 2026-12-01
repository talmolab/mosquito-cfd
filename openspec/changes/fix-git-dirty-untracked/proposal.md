# Change: Count untracked and hidden files as a dirty tree in git provenance (#187)

## Why

`get_git_info` derives `dirty` from `git diff HEAD`, which ignores untracked files. So a tree with a
new source file that a run imports records `dirty: false`, and the guards that refuse dirty trees
accept it (#187). External PR #198 tried to fix this, but made `diff_hash` depend on the working
directory; this change replaces it.

## What Changes

- **`dirty` covers everything git shows or is told to hide.** The tree is dirty when either of
  these is non-empty:
  - the porcelain status, including untracked files that are not gitignored;
  - the set of files marked skip-worktree or assume-unchanged.

  This matches the rule in `force_surrogate.settling`.
- **`diff_hash` becomes a versioned digest of the working-tree state (`version: 2`).** It is built
  from three things:
  - the status entries;
  - the index entries of each changed path;
  - each changed path's working-tree bytes.

  It no longer depends on the working directory, or on the git settings the command lines override
  (rename detection, untracked-file display, submodule ignore settings). It still follows line-ending,
  file-mode, case and exclude settings, as git's notion of "changed" does. The spec lists these
  limits.
- **Metadata capture is read-only.** `git diff` is no longer run, and `.git/index` is never written.
- **Failure handling keeps its existing shape.** A failure of any git call still means: retry,
  then the baked commit, then the error dict.
- **`.gitignore`** gains `wandb/`, `/build/`, `/dist/` and `.claude/worktrees/`.
- **Stale descriptions of `git.dirty` are corrected.** Tasks group 4 lists them.
- **BREAKING:**
  - A checkout with untracked, non-ignored files now records `dirty: true`. Bench runs refuse it
    unless `--allow-dirty` is given, and the field corpus refuses runs that record it.
  - `diff_hash` values differ from earlier records. No code reads them: a grep of `src/`,
    `scripts/` and `tests/` finds no reader.

## Impact

- **Affected spec:** `run-metadata`.
  - Three ADDED requirements: dirty semantics, the `diff_hash` format, and the command sequence
    with read-only behaviour and failure handling.
  - The MODIFIED worktree-retry requirement. Its "subprocess call count" clause is narrowed.
- **Affected code and docs:**
  - `src/mosquito_cfd/benchmarks/metadata.py`
  - `.gitignore`
  - the stale comment in `tests/_comparison_guards.py`. The one in `comparison_figure.py` stays:
    the committed figures pin that file's hash (design D9, tasks 4.2).
  - `examples/prelim_sweep/README.md`
  - `docs/CHANGELOG.md`
  - tests: new `tests/test_git_dirty.py`; the argv fakes and new retry tests in
    `tests/test_benchmarks_metadata.py`; the argv fakes in `tests/test_metadata_capture.py`; the
    bench-driver test in `tests/test_surrogate_bench_cli.py`
- **Stricter in practice, with no spec text change** (they consume `git.dirty`):
  - `field-surrogate`
  - `surrogate-comparison-bench`
  - `visualization-tooling` (design D9)
- **Not affected:**
  - pods (no `.git`; they use the baked commit);
  - `settling.py` and every #204 gated or #192 pinned file.
- **Issues and PRs:** advances #187 (closed by the implementation PR); supersedes PR #198.
