## ADDED Requirements

### Requirement: get_git_info reports untracked and hidden files as dirty, independent of the call location

`mosquito_cfd.benchmarks.metadata.get_git_info()` SHALL determine `dirty` at the repository's top
level (`git rev-parse --show-toplevel`). `dirty` SHALL be true if and only if at least one of these
is non-empty:

- the porcelain status, with submodules not ignored, listing every untracked file individually. An
  untracked nested repository appears as one `dir/` entry;
- the set of index entries that `git ls-files -v` tags skip-worktree (`S`) or assume-unchanged (any
  lower-case tag), called **hidden** entries.

A file that git ignores (`.gitignore`, `.git/info/exclude`, `core.excludesFile`) SHALL NOT make the
tree dirty.

When the tree is clean, the result SHALL contain `dirty: false` and no `diff_hash` key. `commit`,
`branch` (`"detached"` when HEAD is detached) and `repository` (the `origin` URL, absent when there
is no `origin`) SHALL be reported exactly as before this change.

`dirty` and `diff_hash` SHALL be equal whether `get_git_info` is given the top level, given a
subdirectory, or called with no argument from a subdirectory.

Which files git reports as changed or ignored still follows these settings, and this requirement
does not override them:

- `core.autocrlf` and `eol`/`text` attributes;
- `core.filemode`;
- `core.ignoreCase`;
- `core.symlinks`;
- `core.excludesFile`;
- git's stat cache, including `core.fsmonitor` and `core.untrackedCache`. An edit that restores a
  file's size and mtime is not seen.

So `dirty` and `diff_hash` describe the local checkout. A `diff_hash` is comparable only between
checkouts with the same line-ending, file-mode, case and symlink settings. A sparse checkout is
always dirty, because sparse-checkout marks the files it excludes skip-worktree.

#### Scenario: a clean tree is clean

- **GIVEN** a freshly committed repository with no changes and an `origin` remote
- **WHEN** `get_git_info(repo)` is called
- **THEN** `dirty` is `False`, there is no `diff_hash` key, `branch` is `"main"`, `commit` is the
  40-character HEAD SHA, and `repository` is the `origin` URL

#### Scenario: a detached HEAD is reported as detached

- **GIVEN** a clean repository with HEAD checked out at a commit, not a branch
- **WHEN** `get_git_info(repo)` is called
- **THEN** `branch` is `"detached"` and `dirty` is `False`

#### Scenario: an untracked source file makes the tree dirty

- **GIVEN** a clean repository plus one new, non-ignored file `new.py`
- **WHEN** `get_git_info(repo)` is called
- **THEN** `dirty` is `True` and `diff_hash` is 12 lowercase hex characters

#### Scenario: gitignored output does not make the tree dirty

- **GIVEN** a clean repository whose `.gitignore` lists `scratch/`, plus a new file `scratch/out`
- **WHEN** `get_git_info(repo)` is called
- **THEN** `dirty` is `False` and there is no `diff_hash` key

#### Scenario: the result does not depend on the call location

- **GIVEN** a repository with a subdirectory `sub/`, an untracked file at the top level, an
  untracked file in `sub/`, and an edit to a tracked file
- **WHEN** `get_git_info` is called three ways: with the top level, with `sub/`, and with no argument
  while the process cwd is `sub/`
- **THEN** all three results have equal `dirty` and `diff_hash`
- **AND** after the top-level untracked file is renamed, the result for `sub/` has a different
  `diff_hash`

#### Scenario: hidden edits are dirty

- **GIVEN** a clean repository in which a tracked file is marked `--skip-worktree`, or in a second
  case `--assume-unchanged`, and then edited, so that `git status --porcelain` is empty
- **WHEN** `get_git_info(repo)` is called
- **THEN** `dirty` is `True`
- **AND** a second, different edit to that file changes `diff_hash`

#### Scenario: the Windows-worktree retry reports the same dirty semantics

- **GIVEN** a Windows-worktree pointer repository, where the first collection fails and the retry
  is faked to succeed, with the retry's `status` output listing one untracked file
- **WHEN** `get_git_info(repo)` is called
- **THEN** the retry runs `rev-parse --show-toplevel`, `status` and `ls-files` with the translated
  `GIT_DIR`/`GIT_WORK_TREE` env, and the result has `dirty: True` and a `diff_hash`

### Requirement: get_git_info's diff_hash is a versioned digest of the working-tree state

The output of `rev-parse --show-toplevel`, `status` and `ls-files` SHALL be read as bytes: run
without `text`, `encoding` or `errors`. `status` and `ls-files` output is split on NUL. The
`--show-toplevel` output has its trailing newline removed. Every piece SHALL be decoded with
`bytes.decode("utf-8", "surrogateescape")` on every platform, so decoding never raises and does not
depend on the locale.

When the tree is dirty, `diff_hash` SHALL be the first 12 lowercase hex characters of the sha256 of:

```
json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "surrogateescape")
```

`payload` SHALL contain:

- `version`: the integer `2`;
- `status`: the list of status entries, each `"XY path"`, in git's order. The status is read with
  rename detection off, so each entry names one path;
- `hidden`: the sorted list of distinct hidden paths;
- `index`: an object mapping each changed path to the list of its index entries, each
  `"<mode> <object> <stage>"`, in `ls-files` order, or `[]` when the index has none. An unmerged
  path has one entry per stage;
- `worktree`: an object mapping each changed path to the value of a module-level
  `_worktree_marker(path)`. `path` is the absolute path `<top level>/<changed path>`, a `str`
  decoded as above. On POSIX the marker opens it as the bytes
  `path.encode("utf-8", "surrogateescape")`; on Windows, as the `str`. It reads the path with
  `os.lstat`, never following symlinks:
  - `"sha256:<64 hex>"` of a regular file's complete raw bytes, with no clean filters or line-ending
    conversion;
  - `"symlink:<64 hex>"`, the sha256 of the link target's bytes (POSIX: `os.readlink` on the bytes
    path; Windows: the target `str` encoded `utf-8` with `surrogatepass`);
  - `"directory"` for a directory, such as a nested repository or a submodule;
  - `"missing"` when nothing is at the path: `FileNotFoundError`, or `NotADirectoryError` (a path
    under a regular file, which Windows reports as `FileNotFoundError`);
  - `"unreadable"` for anything else, or when reading raises a `ValueError` or any other
    `OSError`.

The **changed paths** SHALL be every path named in `status`, together with every hidden path. A
trailing `/`, which only an untracked nested-repository entry carries, is removed. So `status`
keeps `nest/`, and `index`/`worktree` use the key `nest`. Paths SHALL be relative to the top level,
with `/` separators.

`diff_hash` SHALL NOT depend on these settings, whose effect the command lines override:

- `status.renames` and `diff.renames`;
- `status.showUntrackedFiles`;
- `diff.ignoreSubmodules` and `submodule.<name>.ignore`.

It covers neither the contents of a nested repository or submodule, nor the commit a submodule has
checked out. Two states that differ only there have the same `diff_hash`.

A record does not carry the hash version. Any `diff_hash` recorded at a commit that contains this
requirement is version 2.

On a dirty tree the cost grows with the bytes of the changed and untracked files. Large outputs
belong outside the checkout or in `.gitignore`.

#### Scenario: editing an untracked file changes the hash

- **GIVEN** a repository whose only change is an untracked file `cfg.py`
- **WHEN** `get_git_info` is called, then `cfg.py`'s contents change with its name unchanged, then
  it is called again
- **THEN** the two `diff_hash` values differ

#### Scenario: states that only git status sees stay distinct

- **GIVEN** state A: `X` staged into `a.txt`, with the working copy then restored to HEAD's
  content, so that the status is `MM a.txt` and `git diff HEAD` is empty
- **AND** state B: the same, but staging `Y` instead of `X`
- **WHEN** `get_git_info` is called in each state
- **THEN** both are dirty, and the two `diff_hash` values differ

#### Scenario: an unmerged path records every stage

- **GIVEN** a repository with a merge conflict on `c.txt`, so that `status` lists `UU c.txt`
- **WHEN** `get_git_info(repo)` is called
- **THEN** `dirty` is `True`, and the payload's `index["c.txt"]` lists the stage 1, 2 and 3 entries
  in that order

#### Scenario: worktree markers

- **GIVEN** these paths:
  - a regular file;
  - a regular file larger than 1 MiB;
  - a symlink (where the platform can create one);
  - a nested git repository `nest`;
  - a file the process cannot read (on Linux as non-root, or simulated by a fake that raises
    `PermissionError`);
  - a path that does not exist;
  - a path under a regular file (`<file>/child`);
  - a path containing a NUL character;
  - a FIFO (where the platform has them)
- **WHEN** `_worktree_marker` is called on each
- **THEN** the results are, in order:
  - `sha256:<hex of the bytes>`;
  - for the large file, `sha256:` of all its bytes, so a change after the first MiB changes it;
  - `symlink:<hex of the target string>`;
  - `directory`;
  - `unreadable`;
  - `missing`;
  - `missing`, on every platform;
  - `unreadable`;
  - `unreadable`
- **AND** `get_git_info` on a repository holding the untracked regular file, the nested repository
  and the unreadable file returns `commit`, `dirty: True` and a `diff_hash`, with no `error` key

#### Scenario: unusual path names

- **GIVEN** an untracked file whose name contains a space and a non-ASCII character, and (on
  platforms that allow them) files whose names contain a newline, a carriage return, or a byte
  that is not valid UTF-8
- **WHEN** `get_git_info(repo)` is called
- **THEN** each name appears exactly once in `status`, as the `utf-8`/`surrogateescape` decoding of
  git's bytes, and its `worktree` marker is a `sha256:` digest
- **AND** a file named `c\rr` and a file named `c\nr` give different `diff_hash` values

#### Scenario: a non-UTF-8 path in the index does not break collection

- **GIVEN** a repository whose committed index holds a path whose name is not valid UTF-8
  (`badÿ.txt`, entered with `git update-index -z --index-info`), on any platform
- **WHEN** `get_git_info(repo)` is called, with that path missing from the working tree
- **THEN** it returns `commit`, `dirty: True` and a `diff_hash`, with no `error` key, and does not
  raise

#### Scenario: a repository under a non-UTF-8 directory

- **GIVEN** (on Linux) a repository whose top-level directory path contains a byte that is not valid
  UTF-8, with one untracked file
- **WHEN** `get_git_info(repo)` is called
- **THEN** it returns `commit`, `dirty: True` and a `diff_hash`, with no `error` key

#### Scenario: overridden git settings do not change the hash

- **GIVEN** one fixed dirty state containing a staged rename, an untracked file in an untracked
  directory, and a gitlink submodule entry whose nested repository is dirty
- **WHEN** `get_git_info` is called with an empty global config, and again with the repository
  configured with `status.renames=false`, `diff.renames=copies`, `status.showUntrackedFiles=no`
  and `diff.ignoreSubmodules=all`
- **THEN** both `diff_hash` values are equal

#### Scenario: the payload format is pinned

- **GIVEN** a fixed repository state built in the test from literal bytes, with
  `core.autocrlf=false`. It contains:
  - a tracked text edit;
  - a tracked binary edit;
  - a staged rename;
  - a deletion;
  - a staged new file;
  - a staged-then-reverted edit;
  - an assume-unchanged edit;
  - an untracked file with a non-ASCII name;
  - a nested repository
- **WHEN** `get_git_info(repo)` is called
- **THEN** `diff_hash` equals a literal constant committed in the test
- **AND** it equals the hash the test computes from a payload it assembles itself from git's output
  by the rule above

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
2. otherwise, the baked commit;
3. otherwise, `{"error": "git not available or not a repository"}`.

A `ValueError` raised anywhere in the collection SHALL be treated like a failing command, as a
backstop, and SHALL be logged at warning level on the `mosquito_cfd.benchmarks.metadata` logger. A
git or OS failure is expected and is not logged. No partial result SHALL be returned. A worktree marker of `unreadable` or `missing` SHALL
NOT fail the collection.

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

## MODIFIED Requirements

### Requirement: get_git_info resolves Windows-created worktrees when read from a Linux git binary

`get_git_info()` SHALL correctly recover git provenance (`commit`, `branch`, `dirty`, `diff_hash`
if dirty, `repository`) when invoked against a git worktree whose `.git` pointer file names a
gitdir using a Windows drive-letter path (e.g. `gitdir: C:/repos/mosquito-cfd/.git/worktrees/foo`)
even when the invoking `git` binary is a Linux binary that cannot parse that path as absolute
(e.g. `git` run from WSL against a Windows-created worktree). On the first collection failing, it
SHALL check whether `.git` at the target repo path is a file (not a directory) whose
content matches a Windows drive-letter gitdir pattern; if so, it SHALL translate that path to its
`/mnt/<lowercase-drive>/...` equivalent and retry the git invocation once with `GIT_DIR` and
`GIT_WORK_TREE` set accordingly (inheriting the rest of the caller's environment). The
worktree-pointer check and retry SHALL NOT be invoked, and the first collection's output SHALL be
returned unmodified, for any case where the first collection succeeds, where `.git` is a real
directory, or where `.git` is a worktree pointer using a POSIX-style path. It SHALL NOT raise any
exception under any of these conditions — including a nonexistent or non-directory `repo_path`, or
a `.git` pointer file containing non-UTF-8 byte content — returning the same honest error dict in
every unresolvable case instead.

#### Scenario: Windows-worktree gitdir is translated and retried successfully

- **GIVEN** a repo directory whose `.git` is a file containing
  `gitdir: C:/repos/mosquito-cfd/.git/worktrees/foo`, and the initial `git rev-parse HEAD` call
  against that directory fails
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it retries with `GIT_DIR=/mnt/c/repos/mosquito-cfd/.git/worktrees/foo` and
  `GIT_WORK_TREE=<repo_path>` set (merged with the caller's inherited environment), and if that
  retry succeeds, returns the full git-info dict (`commit`, `branch`, `dirty`, `repository`) with
  no `error` key

#### Scenario: non-worktree failure is not retried

- **GIVEN** a directory with no `.git` at all (or a `.git` directory, not a pointer file), and the
  initial `git rev-parse HEAD` call fails
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it makes exactly one git invocation attempt (no retry) and returns
  `{"error": "git not available or not a repository"}`, identical to current behavior

#### Scenario: POSIX-style worktree pointer is not misinterpreted as a Windows path

- **GIVEN** a repo directory whose `.git` is a file containing a POSIX-style gitdir path (e.g.
  `gitdir: /home/user/repo/.git/worktrees/foo`), and the initial git invocation fails
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** no retry is attempted (the path does not match the Windows drive-letter pattern), and
  the existing `{"error": "git not available or not a repository"}` result is returned

#### Scenario: retry also fails, honest error is preserved

- **GIVEN** a repo directory whose `.git` is a file naming a Windows-style gitdir path, and both
  the initial invocation and the retry (with translated `GIT_DIR`/`GIT_WORK_TREE`) fail
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it returns `{"error": "git not available or not a repository"}` — the same honest
  failure as today, with no fabricated or partial git-info fields

#### Scenario: common case (first attempt succeeds) is unaffected

- **GIVEN** a normal repo directory (or a worktree already resolvable in the current environment)
  where the initial `git rev-parse HEAD` call succeeds
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it returns the first collection's git-info dict unmodified, and the
  worktree-pointer-check/retry logic is never invoked

#### Scenario: no repo_path given resolves against the current working directory

- **GIVEN** the process's current working directory is itself a Windows-created worktree whose
  `.git` names a Windows drive-letter gitdir, and the initial git invocation — run with
  `cwd=repo_dir`, where `repo_dir` has resolved to `Path.cwd()` since no `repo_path` was given —
  fails
- **WHEN** `get_git_info()` is called with no argument (matching the real production call sites in
  `capture_run_metadata()` and `sweep.py`'s `_git_commit()`, neither of which pass `repo_path`)
- **THEN** the worktree-pointer check and retry are performed against that same resolved
  `repo_dir`, and on a successful retry the full git-info dict is returned exactly as it would be
  for an explicit `repo_path`

#### Scenario: pathological inputs degrade to the honest error, never an unhandled exception

- **GIVEN** any of: (a) a `repo_path` pointing at a directory that does not exist (or a file, not
  a directory), (b) a `.git` pointer file whose content is not valid UTF-8, (c) the process's
  current working directory having been deleted when no `repo_path` is given, or (d) a
  permission error while checking or reading the `.git` pointer file
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it returns `{"error": "git not available or not a repository"}` without raising
  `NotADirectoryError`, `FileNotFoundError`, `UnicodeDecodeError`, `PermissionError`, or any other
  exception to the caller
