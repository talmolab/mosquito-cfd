# Tasks: fix-provenance-missing-dirty (#234)

Two PRs, as in #230/#231 and #239:
- PR 1: this proposal (`docs(openspec): propose fix-provenance-missing-dirty (advances #234)`);
- PR 2: the implementation below, whose body says `Fixes #234` once.

The archive follows in a separate PR.

Commit rules:
- Every commit says `(advances #234)`, with no closing keyword.
- Each red commit's body names the failing tests and why they fail. Each green commit's body names
  what made them pass.
- Pins (tests green on main) say so in the commit body.

Mutation runs:
- run with `PYTHONDONTWRITEBYTECODE=1`, restore the file from saved bytes, and never run alongside
  another test run;
- results go in the green commit's body, amended before it is pushed. If a mutant survives, the
  test that kills it is a following `test:` commit, and that commit is mutated too;
- an equivalent mutant is listed as such, with the reason, and not counted as killed.

## 1. The reader (field-surrogate, D1/D2/D5)

- [x] 1.1 **Pin (green on main).** `tests/test_provenance_missing_dirty.py` (new): the
  committed-record verdict table (design D5) and its test. Commit body: every row has the same
  verdict on main and under the new rule, so this is a regression pin, not red/green.
  - The test fails if git cannot run, if a tracked path is missing from the table, or if a table
    path is no longer tracked.
  - Write the table from `git ls-files` output, not from memory.
- [x] 1.2 **Audit (no commit if empty).** Search `tests/` for `git` blocks that reach
  `run_provenance` or `FieldCorpus.snapshot` with no `dirty` and not exactly the baked shape. Both
  reviews found none:
  - `_pod_metadata` at `tests/test_field_surrogate_corpus.py:826` is the exact baked shape, reused
    by `tests/test_light_corpus_helpers.py:143`;
  - `:1117` has `dirty: False`;
  - `:909` is refused on `git.commit` first.

  Say so in the 1.3 commit body. If one turns up, fix it in its own `test:` commit before 1.3.
- [x] 1.3 **Red.** `test(field-surrogate): a missing git.dirty needs the exact baked shape (advances #234)`
  - In `tests/test_field_surrogate_corpus.py`, extend the "refused before any read" parametrization
    with every new case in the field-surrogate scenario "Missing or unverifiable provenance is
    refused before any read". Each expects field `git.dirty` and `yt.load` never called. The
    commit body says which fail on main (the absent-`dirty` ones); the present-`dirty` ones already
    pass.
  - Add a positive parametrization from "A missing dirty is accepted only in the exact
    baked-commit shape". It is green on main; say so. These go through `FieldCorpus.snapshot`, so
    `source` comes from JSON.
  - Add the message test from "The refusal of a missing dirty says why":
    - exact string equality per case;
    - fixture dicts built in the stated, non-sorted key order;
    - the `dirty: None` contrast case;
    - the `{"commit": "abc1234"}` precedence case, which matches the existing `commit_short`
      fixture at `:911`.
  - In `tests/test_provenance_missing_dirty.py`:
    `getattr(_provenance, "BAKED_COMMIT_SOURCE", None) == "docker-image-build-arg"`. Use `getattr`,
    so a missing name fails one test instead of erroring at collection and masking 1.1.
- [x] 1.4 **Green.** `fix(provenance): refuse a missing git.dirty unless the block is the exact baked shape (advances #234)`
  - `src/mosquito_cfd/_provenance.py`:
    - `BAKED_COMMIT_SOURCE`;
    - the rule and the message template;
    - the module docstring;
    - the `run_provenance` docstring (the `Raises` list at line ~124).

    The present/absent `dirty` decision is one `if "dirty" in git: ... else: ...` (design D1), and
    the `{'commit', 'source'}` in the message is literal text.

    The comment on the new branch points to `openspec/specs/field-surrogate` (the provenance
    requirement), not to a change design that moves on archive.
  - Docstrings in `field_surrogate/corpus.py` (~367) and `field_surrogate/snapshot.py` (~91), where
    the baked shape is one accepted shape, not the only one.
  - `surrogate_bench/runner.py` `_is_dirty` docstring: "stricter than the field corpus on purpose;
    see `openspec/specs/surrogate-comparison-bench`". It goes here so that the 2.1 commit is
    test-only.
  - The module stays standard-library only; the existing AST import test passes unchanged.
- [x] 1.5 Mutation-test the reader. Each mutant must be killed by the named test:
  - (a) drop the absent-`dirty` branch: 1.3 refusals;
  - (b) compare `source` after `strip()` or `lower()`: 1.3 `"docker-image-build-arg "` and
    `"Docker-Image-Build-Arg"`;
  - (c) drop the key-set check: 1.3 baked plus `diff_hash`/`branch`/`error`/`repository`;
  - (d) decide the branch with `if git.get("dirty") is not None:` instead of `if "dirty" in git:`,
    so `dirty: None` takes the absent branch: the
    message test's `dirty: None` contrast case. It is the only killer, because the verdict and the
    field tag are the same. It is killable only because 1.4 decides present and absent `dirty`
    with one `if "dirty" in git: ... else: ...` (design D1). With two independent `if`s it would
    be equivalent;
  - (e) run the new branch before the commit check: the `{"commit": "abc1234"}` precedence case;
  - (f) swap the field tag: 1.3 refusals;
  - (g) refuse every missing `dirty`: the 1.1 table, on the 27 baked rows;
  - (h) set `BAKED_COMMIT_SOURCE = "docker-image-build-arg-x"`: the 1.1 table and the 1.3 positives;
  - (i) drop `sorted()` from `<K>`: the message case
    `{"diff_hash", "commit", "source", "branch"}` (insertion order is not sorted, so the mutant's
    output differs deterministically);
  - (j) compare with `is` instead of `==`: the 1.3 positives, whose `source` is JSON-decoded.

  Equivalent, listed rather than counted:
  - `set(git) <= {"commit", "source"}` in place of equality, which with the `==` source check is
    the same predicate.

  On the table test alone, each must fail:
  - (k) delete one row;
  - (l) add a row for an untracked path;
  - (m) flip `run_metadata_t2a.json` to `accept`;
  - (n) flip `run_metadata_t3c.json` to `accept`;
  - (o) flip one `no git object` row to `accept`.

## 2. The bench pin (surrogate-comparison-bench, D4)

- [x] 2.1 **Pin.** `test(surrogate-bench): the bench stays stricter than the corpus (advances #234)`.
  This goes after 1.4, because it imports `BAKED_COMMIT_SOURCE`.
  - `tests/test_provenance_missing_dirty.py`: on the baked-shape block, `_is_dirty` returns `True`
    and `run_provenance` returns the commit.
  - `tests/test_surrogate_bench_runner.py`:
    - add `git_state={"commit": "c" * 40, "source": BAKED_COMMIT_SOURCE}` to
      `test_refusals_happen_before_any_write`;
    - add a positive control with exactly `{"commit": "c" * 40, "dirty": False}` and
      `entries=("ridge_fixed",)`, which raises no dirty error.
  - The commit body says these are deliberate pins on private functions.
  - Mutation:
    - make `_is_dirty` accept the baked shape: the `_is_dirty` pin and the baked-shape refusal
      parameter must fail;
    - make `_is_dirty` always return `True`: the positive control must fail.

## 3. The writer (run-metadata, D2/D3)

- [x] 3.1 **Precondition fixture (green on main).** `test(metadata): isolate the baked-commit tests from the environment (advances #234)`
  - The check is a plain function `repo_entry_above(path) -> Path | None` in
    `tests/_repo_guard.py`, unit-tested directly. It walks `abspath` and `realpath` of `path` and
    their parents with its own `os.lstat` loop, not the code under test.
  - The fixture `no_repo_above(tmp_path, monkeypatch)` lives in `tests/conftest.py`, so no import
    trips ruff F401/F811. It:
    - removes every `GIT_*` variable;
    - calls `repo_entry_above(tmp_path)`;
    - on a hit, calls `pytest.fail("environment precondition: <path> exists above tmp_path; run
      with --basetemp outside any repository")`.

    Its docstring notes that a `pytest.fail` in a fixture is reported as an ERROR at setup. That is
    acceptable: CI goes red either way.
  - Apply it to every baked-commit test in `tests/test_benchmarks_metadata.py:423-567`. Those
    expecting the baked dict need it to stay meaningful; those expecting `ERROR` need it to keep
    pinning `_baked_commit_env`'s validation rather than passing because a `.git` is visible.
  - It fails rather than skips, because a skip would silently drop the only coverage of the pod
    path. Fixture unit test: with a `.git` planted above a directory, the fixture's check reports it.
- [x] 3.2 **Red.** `test(metadata): the baked commit only when no repository is visible (advances #234)`
  - In `tests/test_git_dirty.py`, the scenarios:
    - "an unexpected ValueError never yields the baked commit", (a)–(d);
    - "a visible repository never yields the baked commit", (e)–(i);
    - "the baked commit is still used when no repository is visible".
  - `_baked_commit_env` is replaced by a recorder that returns a valid SHA, so the red output shows
    the baked dict returned and the recorder called. The recorder never raises `ValueError`, which
    the backstop would swallow.
  - (h) patches `mc.os.lstat` with a delegating fake, parametrized over `PermissionError` and
    `ValueError`. It records `os.fspath()` of each `.git` path it raised for, and the test asserts that
    `os.path.join(os.path.abspath(<dir>), ".git")` is among them.
  - (h2), (h3) and (h4) are POSIX-only. (h2) is skipped as root, and its mode is restored in
    `finally`.
  - (i) and (i2) use `os.symlink`. Where that raises `OSError` on Windows (WinError 1314 on this
    machine), they use a directory junction (`_winapi.CreateJunction`, no privilege needed).
    Elsewhere they skip.
  - Every case, including (e), (f), (f2), (h4) and (i2), uses `no_repo_above`. The cases that need
    a `.git` plant it inside `tmp_path` in the test body, after the fixture has run.
  - (f) writes `gitdir: /nonexistent`, so it cannot be mistaken for the Windows-worktree retry.
  - Red and green are judged at the parent commit (main plus the PR-2 commits before it), not on
    main:
    - **red:** (a)–(i2), including (h4);
    - **pins**, named as such in the body: the retry-success AND clause, and the five "still used"
      cases, which assert only `result == {...}`;
    - **red at the parent:** a separate test asserting `result["source"] is
      _provenance.BAKED_COMMIT_SOURCE` for the first "still used" case, because the writer still
      has its own literal there. It looks the name up inside the test body (`from mosquito_cfd
      import _provenance`), so it fails alone, not at collection. It is a second killer for mutant
      (p).
  - The message-test prefix is built with the existing `_prefix(config, path)` helper, never a
    hard-coded `/`: the path uses `\` on Windows.
  - `tests/test_benchmarks_metadata.py`: the AST scenario "the source string has one definition".
    It is red on main: the literal is in `benchmarks/metadata.py`. Its docstring states the limit:
    a concatenated or f-string literal evades it.
- [x] 3.3 **Green.** `fix(metadata): no baked commit when a repository is visible or a ValueError was raised (advances #234)`
  - `src/mosquito_cfd/benchmarks/metadata.py`:
    - record whether any attempt raised `ValueError`;
    - add `_repository_visible(repo_dir)`, which checks `GIT_DIR`, then makes the `realpath` and
      `abspath` paths. **Any** exception from making them, `FileNotFoundError` included, means
      visible. It then calls `os.lstat` on each candidate: `FileNotFoundError`/`NotADirectoryError`
      from `lstat` mean absent, and anything else means visible. These are two separate `try`
      blocks, so a deleted cwd cannot be read as "absent";
    - consult `_baked_commit_env()` only when neither holds;
    - import `BAKED_COMMIT_SOURCE` and drop `_SOURCE_DOCKER_BUILD_ARG`;
    - update the `get_git_info` docstring (lines ~261-264, ~292-296) and the backstop comment
      (~311-312).
  - `force_surrogate/metadata_capture.py:107`: correct the comment (D2).
- [x] 3.4 Mutation-test the writer. Each mutant must be killed by the named test:
  - (a) ignore the `ValueError` flag: (b)–(d). Case (a) is also blocked by the `.git` check (a NUL
    is a `ValueError`, counted as present), so it does not isolate the flag; record that;
  - (b) set the flag only on the direct attempt: (d);
  - (c) set it only on the retry: (b), (c);
  - (d) also set it on `OSError`: "still used" with `FileNotFoundError`;
  - (e) skip the retry after a first-attempt `ValueError`: the retry-success AND clause;
  - (f) drop the `GIT_DIR` check: (g);
  - (g) treat an empty `GIT_DIR` as set: "still used" with `GIT_DIR=""`;
  - (h) check only the calling directory, not its parents: (f);
  - (i) walk without `abspath`: (i2);
  - (i′) walk neither `abspath` nor `realpath` (the path as given and its parents): (f2);
  - (j) walk without `realpath`: (i);
  - (k) treat every `OSError` from `lstat` as absent: (h)[PermissionError], (h2);
  - (l) use `os.path.lexists`: (h), (h2);
  - (m) use `os.path.exists`/`Path.exists` (follows symlinks): (h), (h3);
  - (n) walk into siblings: the sibling `IAMReX/.git`. Walk into children: the
    `vendor/x/.git`. Both are in the last "still used" case;
  - (r) treat `FileNotFoundError` from making the paths as absent (one `try` around both steps):
    (h4);
  - (s) treat a `ValueError` from `lstat` as absent: (h)[ValueError];
  - (o) treat `NotADirectoryError` as present: "still used" with a file `repo_path`;
  - (p) reintroduce the literal under another private name: the AST test, and the `is
    BAKED_COMMIT_SOURCE` test;
  - (q) apply the gate before the Windows-worktree retry: the existing
    `tests/test_benchmarks_metadata.py:475` and the retry tests in `tests/test_git_dirty.py`.

  Equivalent, listed rather than counted:
  - the order of the `GIT_DIR`, `ValueError` and `.git` checks.

  Where to run (round-3 review):
  - On this Windows machine:
    - (h2), (h3) and (h4) skip;
    - `<file>/.git` raises `FileNotFoundError`, never `NotADirectoryError`, so (o) cannot be
      killed;
    - (i) and (i2) run only through the junction fallback.
  - Mutants whose only killers are POSIX-only ((o), (r), and (j)/(i) if the junction fallback is
    not taken) are run in WSL, alone, with:
    `wsl -e bash -c 'cd /mnt/c/repos/mosquito-cfd/.claude/worktrees/fix-provenance-missing-dirty && PYTHONDONTWRITEBYTECODE=1 UV_PROJECT_ENVIRONMENT=$HOME/.venvs/mosquito-cfd-wsl ~/.local/bin/uv run --frozen pytest -p no:cacheprovider tests/test_git_dirty.py -k "<new test names>" -q'`.
    - Use `bash -c`, not `bash -l` or `-lc`, which hangs on this machine.
    - `UV_PROJECT_ENVIRONMENT` keeps uv from replacing the Windows `.venv`.
    - Tests that run real git in the repository root are deselected: Linux git cannot follow this
      worktree's `C:/` gitdir pointer.
  - CI (ubuntu, non-root) runs every case, and is the second observer.

## 4. The real pod records (D5)

- [x] 4.1 `test(field-surrogate): the real fine pod records still pass (advances #234)`
  - In `tests/test_provenance_missing_dirty.py`:
    - `_check_fine_runs(root)`, with CI unit tests on synthetic roots (design D5);
    - `_fine_runs_root()`, with CI unit tests: unset → skip; `""` → skip; a nonexistent path,
      `" "` or a file → fail; a directory → that path;
    - the Z: wrapper.
  - Mutation of `_check_fine_runs`: drop the name-set check, then the exact-shape check. The
    synthetic-root tests must fail.
  - Run it locally with
    `MOSQUITO_CFD_FINE_RUNS_ROOT=Z:/users/eberrigan/mosquito-cfd/examples/prelim_sweep_fine/runs uv run pytest tests/test_provenance_missing_dirty.py -rs`,
    and paste the line showing the Z: test passed, not skipped, into the commit body and the PR
    body.

## 5. Docs and checks

- [x] 5.1 `docs/CHANGELOG.md`, last, to keep the conflict window with other branches short. Under
  `[Unreleased]` → `### Changed` (add the subsection if absent), one entry ending
  `(fix-provenance-missing-dirty, #234)`, marked **BREAKING (minor)**, covering both rules. It
  notes:
  - that no tracked record and none of the 27 real fine pod records changes verdict;
  - the `docker run -v $(pwd):/workspace` effect.
- [x] 5.2 `openspec validate fix-provenance-missing-dirty --strict`.
- [x] 5.3 Checks, each run alone:
  - `uv run pytest -v -m "not gpu"`;
  - `uv run ruff check src/ tests/ scripts/`;
  - `uv run ruff format --check src/ tests/ scripts/`.
- [x] 5.4 Reconcile the implementation against `proposal.md`, `design.md` and the spec deltas.
  Record any deviation in `design.md` as a `### Why N instead of M?` section, and file an issue for
  any bug found along the way.
- [x] 5.5 `git fetch && git merge origin/main` before opening PR 2; then `/pre-merge-check`.
