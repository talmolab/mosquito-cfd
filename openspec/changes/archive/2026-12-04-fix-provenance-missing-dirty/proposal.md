# Change: A missing `git.dirty` is clean only for a commit baked into the image (#234)

## Why

`mosquito_cfd._provenance.run_provenance` accepts a run record with no `git.dirty` key as clean,
whatever produced it (`src/mosquito_cfd/_provenance.py:157`). Its only caller,
`FieldCorpus.snapshot`, gates every F3 training example. The surrogate bench applies the opposite
rule. The corpus cannot simply adopt it: all 27 fine pod records (checked on Z: on 2026-12-03) have
`git == {"commit": <sha>, "source": "docker-image-build-arg"}` and no `dirty`, because the `:fp64`
image's working directory has no repository and `get_git_info` records the commit baked in at
build. Refusing every missing `dirty` would reject the whole corpus.

Two holes remain:

1. A record with no `dirty` and any other shape is accepted. In practice that means a hand-written
   record, or a future writer that drops the key.
2. `get_git_info` also returns the baked commit when git ran on a real tree and failed part-way, or
   raised an unexpected `ValueError`. The baked commit may not describe that tree, and the record
   looks exactly like a legitimate pod record (design D3).

## What Changes

- **`run_provenance`** (field-surrogate) accepts a `git` block with no `dirty` only when it is
  exactly `{"commit", "source"}` and `source == "docker-image-build-arg"`. Everything else without
  `dirty` is refused under the existing field tag `git.dirty`, with the existing message format. A
  present `dirty` must still be `False`.
- **`get_git_info`** (run-metadata) uses `MOSQUITO_CFD_COMMIT` only when all of these hold:
  - no attempt raised `ValueError`;
  - `GIT_DIR` is unset or empty;
  - no `.git` exists at or above the calling directory, checked with `os.lstat` on the absolute and
    symlink-resolved paths, failing closed.

  Otherwise it returns the error dict. Argo pod records are unchanged.
- The source string is defined once, as `BAKED_COMMIT_SOURCE` in `mosquito_cfd._provenance`
  (standard library only). `benchmarks.metadata` imports it.
- **The surrogate bench keeps its stricter rule.** Its code is unchanged; a new requirement and two
  tests pin the difference (design D4).
- **Committed and real records are re-checked by tests** (design D5): a pinned verdict for every
  tracked `*run_metadata*.json`, and an env-gated run of the full guard on the 27 real pod records.

**BREAKING (minor):**
- `run_provenance` refuses a missing `git.dirty` unless `git` is exactly the baked-commit shape. No
  tracked record and none of the 27 real pod records changes verdict.
- `get_git_info` returns the error dict, not the baked commit, in these cases:
  - after an unexpected `ValueError`;
  - with `GIT_DIR` set;
  - when a `.git` is at or above the calling directory;
  - when that check cannot complete.

  The Argo pod is unaffected. The documented `docker run -v $(pwd):/workspace ...:fp64` workflow,
  run from a checkout's root, now records the error dict instead of the baked commit whenever git
  fails on the mounted checkout. Where git succeeds there, the real git information is recorded,
  as before.

## Impact

- Affected specs:
  - `field-surrogate`: MODIFIED "Corpus snapshots carry run identity and digest-pinned provenance";
  - `run-metadata`: MODIFIED "get_git_info falls back to a build-time-baked commit when git itself
    is completely unavailable" and "get_git_info is read-only and fails whole on a git error";
  - `surrogate-comparison-bench`: ADDED "The bench's dirty rule stays stricter than the field
    corpus's".
- Affected code:
  - `src/mosquito_cfd/_provenance.py`: the constant, the rule, the module and `run_provenance`
    docstrings;
  - `src/mosquito_cfd/benchmarks/metadata.py`: the import replacing `_SOURCE_DOCKER_BUILD_ARG`
    (line 23, use at line 326), the gate in `get_git_info`, its docstring (lines ~261-264 and
    ~292-296) and the backstop comment (lines ~311-312);
  - docstrings and comments only: `field_surrogate/corpus.py` (~line 367),
    `field_surrogate/snapshot.py` (~line 91), `force_surrogate/metadata_capture.py` (line 107, which
    names `_SOURCE_DOCKER_BUILD_ARG` and is wrong today), `surrogate_bench/runner.py` `_is_dirty`
    (line 146, "stricter on purpose").
- Affected tests: `tests/test_field_surrogate_corpus.py`, `tests/test_git_dirty.py`,
  `tests/test_benchmarks_metadata.py`, `tests/test_surrogate_bench_runner.py`, and the new
  `tests/test_provenance_missing_dirty.py`.
- Docs: `docs/CHANGELOG.md`.
- Not touched: `force_surrogate/settling.py` and `force_surrogate/comparison_figure.py` (both
  hash-pinned), the Dockerfile and workflows, any committed record.
- Out of scope: #233 (a dirty helper shared with settling, blocked by #204's freeze) and #235
  (`sweep._git_commit` records the error string as a commit).
- Advances #234.
