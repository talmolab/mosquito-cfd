## MODIFIED Requirements

### Requirement: get_git_info falls back to a build-time-baked commit when git itself is completely unavailable

`get_git_info()` SHALL, only after its existing direct git query and Windows-worktree retry (see
the WSL-worktree-resolution requirement below) have both failed, check for a `MOSQUITO_CFD_COMMIT`
environment variable. If that variable is present, is not the literal string `"unknown"`, is a
full 40-character lowercase-hex SHA (`mosquito_cfd._provenance.is_full_commit_sha`), and every
condition listed below holds, it SHALL return
`{"commit": <value>, "source": "docker-image-build-arg"}` instead of the honest error dict — this
is the mechanism by which a pod-side container with no `.git` directory at all (baked with this
value at Docker build time) still yields git provenance. If the variable is absent, empty, exactly
`"unknown"` (the Dockerfile's default for an unparameterized local build), or present but not a
full 40-character lowercase-hex SHA (e.g. truncated, uppercase, or containing whitespace — a
misconfigured build pipeline), or any condition listed below fails, it SHALL fall through to the existing
`{"error": "git not available or not a repository"}` result unchanged, exactly as if no baked
value had been supplied at all — this function SHALL NOT return an unvalidated string as a
`commit` under any circumstance, matching the same format guarantee the CLI-override path applies
to a human-supplied commit. This fallback SHALL NOT be consulted, and SHALL NOT alter behavior or
output, for any case where the direct git query or the Windows-worktree retry already succeeds.
**BREAKING (minor):** a valid SHA followed by a trailing newline was accepted by the previous
`^…$` + `re.match` check and is now treated as malformed.

The baked commit describes the code only when no repository is visible, since then the image is
the only source of that code. The conditions are:
- no attempt raised `ValueError`. A `ValueError` is unexpected: either git ran and its output could
  not be parsed, or the arguments were invalid before git started. Neither shows that no working tree
  was present;
- `GIT_DIR` is unset or empty in the process environment;
- no `.git` entry (file, directory or symlink) exists in the calling directory or any of its
  parents. The calling directory is `repo_path`, or `Path.cwd()` when `repo_path` is `None`. The
  directories walked are the union of `os.path.realpath(<calling directory>)` and
  `os.path.abspath(<calling directory>)` and each one's parents. `realpath` gives the physical path
  git discovers from. `abspath` adds the logical parents of a path reached through a link, from
  which git does not discover, so that half only over-detects and fails closed. Any `OSError`
  (including `FileNotFoundError`, for a deleted working directory) or `ValueError` raised by
  `os.path.abspath` or `os.path.realpath` counts as present. Each candidate SHALL be checked with
  `os.lstat`, looked up through the `os` module at call time: `FileNotFoundError` or
  `NotADirectoryError` from `os.lstat` means absent; any other `OSError`, and any `ValueError`,
  counts as present. `os.path.lexists`, `os.path.exists` and `Path.exists` SHALL NOT be used for
  this check: they return `False` on every error, which would let the baked commit through when the
  check could not be completed.

When the `GIT_DIR` or `.git` condition fails, `get_git_info` SHALL log one warning on the
`mosquito_cfd.benchmarks.metadata` logger naming it: `GIT_DIR` set, the `.git` path found, or the
path that could not be checked (or that the calling directory could not be resolved). It SHALL do
so without reading `MOSQUITO_CFD_COMMIT`. A `ValueError` is already logged when it is caught.
When every condition holds, nothing new is logged, so a directory outside any repository still
logs nothing.

Git can fail part-way on a real tree, for example when `rev-parse HEAD` succeeds and `status`
fails, or when it refuses a mounted checkout for "dubious ownership". The `.git` condition makes
those cases end in the error dict rather than in a commit that may not describe the tree. The
check does not detect a bare repository, or a git directory used as the working directory, which
git also discovers. In the Argo pod (working directory `/opt/cfd/mosquito-cfd`, no `GIT_*`
variables) there is no `.git` at or above the calling directory, so its records are unchanged.

The source string SHALL be written as `mosquito_cfd._provenance.BAKED_COMMIT_SOURCE`, so the
value written is the value the field corpus's `run_provenance` accepts (see the `field-surrogate`
capability). No module under `src/mosquito_cfd/` other than `_provenance.py` SHALL contain a string
constant equal to `"docker-image-build-arg"`, and `_provenance.py` SHALL contain exactly one.

**BREAKING (minor, #234):** each of the following returned the baked-commit dict before this
change and now returns the error dict:
- a `ValueError` with no successful attempt;
- `GIT_DIR` set;
- a `.git` at or above the calling directory;
- a `.git` check that could not be completed.

The documented `docker run -v $(pwd):/workspace ...:fp64` workflow, run from a checkout's root, now
records the error dict instead of the baked commit whenever git fails on the mounted checkout (for
example "dubious ownership" as root). Where git succeeds there, the real git information is
recorded, as before.

#### Scenario: baked commit is used when git is entirely unavailable

- **GIVEN** a repo directory with no `.git` at or above it, the initial `git rev-parse HEAD` call fails,
  and the `MOSQUITO_CFD_COMMIT` environment variable is set to a 40-character commit SHA
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it returns `{"commit": <that SHA>, "source": "docker-image-build-arg"}` with no `error`
  key

#### Scenario: the "unknown" sentinel is treated as absent

- **GIVEN** the same no-`.git` setup, but `MOSQUITO_CFD_COMMIT` is set to the literal string
  `"unknown"` (the Dockerfile's default value for a `docker build` run without
  `--build-arg MOSQUITO_CFD_COMMIT=...`)
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it returns `{"error": "git not available or not a repository"}`, identical to today's
  behavior — it does not fabricate a commit from the sentinel value

#### Scenario: a malformed baked commit is treated as absent, not silently trusted

- **GIVEN** the same no-`.git` setup, but `MOSQUITO_CFD_COMMIT` is set to a value that is not a
  full 40-character lowercase-hex SHA — e.g. whitespace (`" "`), a truncated short SHA
  (`"abc1234"`), an uppercase value, or a valid 40-hex SHA followed by a trailing newline (which
  the previous `^…$` + `re.match` check accepted) — the kind of value a misconfigured build
  pipeline could produce
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it returns `{"error": "git not available or not a repository"}` — the malformed value
  is never returned as a `commit`, and this holds for every caller of `get_git_info()`
  (including ones outside the `force_surrogate/metadata_capture.py` pipeline, such as
  `force_surrogate/sweep.py`'s `_git_commit()`, which applies no format validation of its own and
  would otherwise propagate an unvalidated value straight into a committed provenance file)

#### Scenario: a successful direct git query is never overridden by the baked commit

- **GIVEN** a normal repo directory where the initial `git rev-parse HEAD` call succeeds, and
  `MOSQUITO_CFD_COMMIT` also happens to be set in the environment to some other value
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it returns the real git-derived info dict (the actual `git rev-parse` commit, plus
  `branch`/`dirty`/`repository`), and the `MOSQUITO_CFD_COMMIT` environment variable is never
  consulted

#### Scenario: a successful Windows-worktree retry is never overridden by the baked commit

- **GIVEN** a Windows-created worktree whose `.git` pointer file resolves successfully via the
  existing WSL-worktree retry, and `MOSQUITO_CFD_COMMIT` is also set in the environment
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it returns the retry's real git-derived info dict, and the `MOSQUITO_CFD_COMMIT`
  environment variable is never consulted

#### Scenario: the direct git query is always attempted before the baked commit is consulted

- **GIVEN** no `.git` at or above the directory, so the direct git query is bound to fail, and `MOSQUITO_CFD_COMMIT`
  is set to a valid 40-character commit SHA
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** the direct `git rev-parse HEAD` invocation is attempted (and observably fails) before
  the baked-commit dict is returned — the fallback tier is never consulted first, only after the
  direct attempt (and the Windows-worktree retry, when applicable) has already failed

#### Scenario: an unexpected ValueError never yields the baked commit

- **GIVEN** `MOSQUITO_CFD_COMMIT` set to a valid 40-character SHA, every `GIT_*` variable removed,
  a temporary directory with no `.git` at or above it (a test precondition), `_baked_commit_env`
  replaced by a recorder that returns a valid SHA, and in turn:
  (a) a `repo_path` of that directory joined with a name containing a NUL character;
  (b) `subprocess.run` faked so that every command succeeds and `ls-files` returns a record with
  no tab;
  (c) `_worktree_retry_env` replaced to return a retry environment, and `_collect_git_info`
  replaced so that the direct attempt raises `ValueError` and the retry raises
  `CalledProcessError`;
  (d) the same, but the direct attempt raises `CalledProcessError` and the retry raises
  `ValueError`
- **WHEN** `get_git_info` is called
- **THEN** each returns exactly `{"error": "git not available or not a repository"}`, the recorder
  was never called, and a warning naming the `ValueError` is logged on the
  `mosquito_cfd.benchmarks.metadata` logger
- **AND** given `_worktree_retry_env` replaced to return a retry environment and `_collect_git_info`
  replaced so that the direct attempt raises `ValueError` and the retry returns a given dict, that
  dict is returned

#### Scenario: a visible repository never yields the baked commit

- **GIVEN** `MOSQUITO_CFD_COMMIT` set to a valid 40-character SHA, every `GIT_*` variable other
  than the one a case sets removed, a temporary directory with no `.git` at or above it before the
  case plants its own (a test precondition), `_baked_commit_env` replaced by a recorder that
  returns a valid SHA, `subprocess.run` faked in every case, and in turn:
  (e) a directory holding a `.git` directory, with `rev-parse HEAD` succeeding and `status`
  raising `CalledProcessError`;
  (f) a subdirectory of a directory holding a `.git` file containing `gitdir: /nonexistent`, with
  every command failing with `CalledProcessError`;
  (f2) the same layout, with the working directory changed to that subdirectory and
  `repo_path=Path(".")`;
  (g) no `.git` at or above, every command failing, and `GIT_DIR` set to a non-empty path;
  (h) no `.git` at or above, every command failing, and `os.lstat`, as seen by
  `mosquito_cfd.benchmarks.metadata`, replaced by a function that raises, in turn,
  `PermissionError` and `ValueError` for a path whose last component is `.git`, records
  `os.fspath(path)`,
  and otherwise calls the real `os.lstat`; the test also asserts that
  `os.path.join(os.path.abspath(<dir>), ".git")` was among the recorded paths;
  (h2) on POSIX, as a non-root user: a calling directory `<tmp>/locked/child` with `<tmp>/locked`
  set to mode `0` (restored afterwards), every command failing with `CalledProcessError`;
  (h3) on POSIX: a calling directory holding a dangling `.git` symlink, every command failing;
  (h4) on POSIX: the working directory changed to a directory under `<tmp>` that is then removed,
  `repo_path=Path(".")`, every command failing;
  (i) where a directory link can be made (`os.symlink`, or on Windows a directory junction): a
  `repo_path` that is a link, outside any repository, to a subdirectory of a directory holding
  `.git`, every command failing;
  (i2) where a directory link can be made: a `repo_path` that is a link inside a directory holding
  `.git`, pointing to a directory outside any repository, every command failing
- **WHEN** `get_git_info` is called
- **THEN** each returns exactly `{"error": "git not available or not a repository"}`, and the
  recorder was never called

#### Scenario: a refused baked commit leaves a warning naming why

- **GIVEN** every command failing, `MOSQUITO_CFD_COMMIT` unset, and in turn:
  - a directory holding a `.git` directory;
  - a directory with no `.git` at or above it and `GIT_DIR` set to a non-empty path;
  - a directory with no `.git` at or above it and `os.lstat` raising `PermissionError` for `.git`
- **WHEN** `get_git_info` is called
- **THEN** it returns the error dict and logs one warning on the `mosquito_cfd.benchmarks.metadata`
  logger containing, in turn, that `.git` path, `GIT_DIR`, and that `.git` path with "cannot be
  checked"
- **AND** a directory with no `.git` at or above it and `GIT_DIR` unset logs no warning

#### Scenario: the baked commit is still used when no repository is visible

- **GIVEN** `MOSQUITO_CFD_COMMIT` set to a valid 40-character SHA, every `GIT_*` variable removed,
  and a temporary directory with no `.git` at or above it (a test precondition), with every git
  command failing with, in turn:
  - `CalledProcessError`;
  - `FileNotFoundError` (git not installed);
  - `CalledProcessError` with `GIT_DIR` set to the empty string;
  - `CalledProcessError` with `repo_path` a regular file in that directory (the `.git` check then
    raises `NotADirectoryError` or `FileNotFoundError`);
  - `CalledProcessError` with `repo_path` `<tmp>/cfd/mosquito-cfd`, beside
    `<tmp>/cfd/IAMReX/.git` and above `<tmp>/cfd/mosquito-cfd/vendor/x/.git`
- **WHEN** `get_git_info` is called on that path
- **THEN** each returns exactly `{"commit": <that SHA>, "source": "docker-image-build-arg"}`
- **AND** in the first case, the `source` value is the object
  `mosquito_cfd._provenance.BAKED_COMMIT_SOURCE`

#### Scenario: the source string has one definition

- **GIVEN** every `.py` file under `src/mosquito_cfd/`
- **WHEN** each is parsed with `ast` and its string constants are collected, docstrings excluded
- **THEN** a constant equal to `"docker-image-build-arg"` occurs exactly once, in
  `mosquito_cfd/_provenance.py`, and `mosquito_cfd.benchmarks.metadata` has no attribute
  `_SOURCE_DOCKER_BUILD_ARG`

### Requirement: get_git_info is read-only and fails whole on a git error

A successful collection SHALL run exactly these commands, in this order. The tree being clean or
dirty does not change them.

1. `git rev-parse HEAD`, in the caller's directory;
2. `git symbolic-ref --short HEAD`, in the caller's directory;
3. `git rev-parse --show-toplevel`, in the caller's directory;
4. `git --no-optional-locks status --porcelain=v1 -z --untracked-files=all --no-renames --ignore-submodules=none`,
   at the top level;
5. `git --no-optional-locks ls-files -v -s -z`, at the top level;
6. `git remote get-url origin`, at the top level.

All six SHALL use the same environment: none on the first attempt, the translated
`GIT_DIR`/`GIT_WORK_TREE` on the Windows-worktree retry. Commands 3, 4 and 5 SHALL be read as bytes
(previous requirement). `get_git_info` SHALL NOT run any command that writes the repository's index.

A non-zero exit of command 2 SHALL yield `branch: "detached"`, and of command 6 SHALL omit
`repository`. Neither fails the collection.

A failure (non-zero exit) of command 1, 3, 4 or 5 SHALL fail the whole collection. The result then
follows the existing chain:

1. the Windows-worktree retry, when a Windows `.git` pointer is present;
2. otherwise, the baked commit, under the conditions of "get_git_info falls back to a
   build-time-baked commit when git itself is completely unavailable";
3. otherwise, `{"error": "git not available or not a repository"}`.

A `ValueError` raised anywhere in the collection SHALL be treated like a failing command for the
retry, as a backstop, and SHALL be logged at warning level on the `mosquito_cfd.benchmarks.metadata`
logger. It SHALL NOT lead to the baked commit (see that requirement). A git or OS failure is
expected and is not logged. No partial result SHALL be returned. A worktree marker of `unreadable`
or `missing` SHALL NOT fail the collection.

#### Scenario: metadata capture does not write the index, clean or dirty

- **GIVEN** a repository with a stale index (a tracked file's mtime moved back with `os.utime`,
  its content unchanged). In one case the tree is otherwise clean; in the other, a second tracked
  file is edited.
- **WHEN** `get_git_info(repo)` is called
- **THEN** the bytes and `st_mtime_ns` of `.git/index` are unchanged

#### Scenario: a failing git command fails the whole collection

- **GIVEN** `subprocess.run` faked so that every command succeeds except one, which raises
  `CalledProcessError`. That command is, in turn, `rev-parse --show-toplevel`, `status` and
  `ls-files`. The directory has no Windows worktree pointer, and `MOSQUITO_CFD_COMMIT` is unset.
- **WHEN** `get_git_info(path)` is called
- **THEN** the failing command was called, and the result is exactly
  `{"error": "git not available or not a repository"}`

#### Scenario: an unexpected ValueError is caught and logged

- **GIVEN** either a `repo_path` containing a NUL character (which makes `subprocess.run` raise
  `ValueError`), or `ls-files` output with a record that has no tab, with `MOSQUITO_CFD_COMMIT`
  unset
- **WHEN** `get_git_info` is called
- **THEN** it returns `{"error": "git not available or not a repository"}` without raising
- **AND** in both cases a warning naming the `ValueError` is logged on the
  `mosquito_cfd.benchmarks.metadata` logger
- **AND** a directory that is not a repository returns the same error dict and logs nothing

#### Scenario: a missing origin remote does not fail the collection

- **GIVEN** a clean repository with no `origin` remote
- **WHEN** `get_git_info(repo)` is called
- **THEN** the result has `commit`, `branch` and `dirty: false`, and no `repository` or `error` key

#### Scenario: a failing status call triggers the Windows-worktree retry

- **GIVEN** a Windows-worktree pointer repository whose first collection fails at `status`, and a
  retry that succeeds
- **WHEN** `get_git_info(repo)` is called
- **THEN** the retry is attempted with the translated env, and its result is returned

#### Scenario: the git command lines are pinned

- **GIVEN** `subprocess.run` faked to record each argv and `cwd`, for a clean collection and for a
  dirty one
- **WHEN** `get_git_info(path)` is called
- **THEN** both recorded sequences equal the six commands above, with their `cwd`s, literally
- **AND** commands 3, 4 and 5 were run in bytes mode: none of `text`, `universal_newlines`,
  `encoding` or `errors` was set
- **AND** no command was given an `env` keyword, so all six inherit the caller's environment

