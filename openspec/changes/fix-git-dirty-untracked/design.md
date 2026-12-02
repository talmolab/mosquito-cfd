# Design: fix-git-dirty-untracked (#187)

The normative rule is in `specs/run-metadata/spec.md`, including the exact command lines, the
payload and its limits. This file records why the rule is built that way.

## Context

`_collect_git_info(cwd, env)` today runs these commands:

- `rev-parse HEAD`
- `symbolic-ref`
- `diff HEAD`
- `remote get-url`

It sets `dirty = len(diff) > 0` and `diff_hash = sha256(diff)[:12]`. Untracked files are invisible.

`get_git_info` wraps the collection in a fallback chain: it retries with a WSL worktree env, then
uses `MOSQUITO_CFD_COMMIT`, then returns the error dict.

Callers:
- `capture_run_metadata` (train, dataset, figures, runner) and `sweep._git_commit` pass no path, so
  the process cwd is used.
- `scripts/run_surrogate_bench.py` passes the repo root.

PR #198 kept `git diff HEAD` and added names from `git ls-files --others`. That command lists only
the cwd and below, so the hash depended on where the call was made. Five reviewers of #198
reproduced this.

User decisions:
- hash untracked contents;
- treat skip-worktree/assume-unchanged files as dirty;
- a failing git call fails the whole collection;
- credit #198's author as co-author.

## D1. Everything from the top level

`rev-parse --show-toplevel` runs third. `status`, `ls-files` and `remote` then run with
`cwd=<toplevel>`. Every path, both git's and the ones Python opens, is then root-relative, without
per-command pathspec tricks.

Under the WSL retry env, `--show-toplevel` prints the `GIT_WORK_TREE` path.

The same six commands run whether the tree is clean or dirty. That keeps the argv fakes and the
argv-pinning test simple.

**The status flags exist to override user config:**

- `--untracked-files=all` overrides `status.showUntrackedFiles`.
- `--no-renames` overrides `status.renames`/`diff.renames`. It also means each entry carries one
  path, so `-z` parsing has no two-field rename records.
- `--ignore-submodules=none` overrides `diff.ignoreSubmodules` and `submodule.<name>.ignore`.

The round-2 review verified each override against a dirty gitlink.

**Bytes mode.** `--show-toplevel`, `status` and `ls-files` are read as bytes, through a separate
kwargs dict with `capture_output`, `cwd` and `env`, and no `text`, `encoding` or `errors`.
`subprocess` switches to text mode if any of those is set. Three reasons:

- `text=True` turns on universal newlines, which turned a file named `c\rr` into `c\nr`. Round 2
  reproduced this on Linux.
- Reading `--show-toplevel` as text with `errors="replace"` broke a repository under a non-UTF-8
  directory on Linux, a regression. Round 3 reproduced it.
- The decoding is `bytes.decode("utf-8", "surrogateescape")` on every platform, not `os.fsdecode`.
  Round 3 showed that `os.fsdecode` raises on Windows for a non-UTF-8 index path, because Windows
  uses `surrogatepass`. It also depends on the POSIX locale. `surrogateescape` never raises on
  decode, and the surrogates it produces always encode back.

Files are opened by exact bytes on POSIX. On Windows, git's paths are UTF-8, so the `str` is
exact, except for a WTF-16 file name, which Git for Windows prints as U+FFFD and which then reads
as `missing`.

## D2. Hidden files

The `ls-files -v` tag rule (lower-case or `S`) is `settling._status_porcelain`'s rule. A hidden
entry is dirty whether or not it changed, because the flag is exactly what stops git from telling
us.

`-s` on the same call supplies the `index` entries, so no extra command is needed.

## D3. Why no `git diff`

Round 1 proved three faults with a payload built on `git diff HEAD`:

1. `git diff` rewrites `.git/index` even with `--no-optional-locks`/`GIT_OPTIONAL_LOCKS=0`, on a
   clean tree too. This was measured on Git 2.46 for Windows and Git 2.34 for Linux.
2. `--binary` patch bytes depend on `core.compression`.
3. Rename detection follows user config.

A dirty state is identified instead by what holds for each path that differs from HEAD: its index
entries and its working-tree bytes. HEAD itself is `commit`.

Neither `status --no-optional-locks` nor `ls-files` writes the index. Round 2 checked this on a
stale index, clean and dirty, on both platforms. As controls, plain `status` and `diff` do write
it.

## D4. Worktree markers

The markers are as in the spec. Two reasons behind them:

- Raw bytes are hashed, with no clean filters, because they are what a run imported.
- `lstat` is used, so a symlink is recorded as a link and never followed.

## D5. Why Python sha256, not `git hash-object`

`hash-object` fails on a directory entry or an unreadable file. Under D6, either failure would
discard a good commit. It also applies clean filters. Python gives an explicit marker for each case
instead.

Cost: the bytes of the changed paths only. Anything large should be gitignored. In the #198 review,
`status` over 20,000 untracked files took 0.35 s.

## D6. Failure semantics

The checked commands raise `CalledProcessError` into the existing chain, so the output contract
gains no new shapes. A first-attempt `status` failure triggers the WSL retry, exactly as a
`rev-parse` failure does.

`get_git_info`'s two `except` tuples gain `ValueError`, as a backstop for any decoding or path
error that the design above missed. `get_git_info` must never raise. Unlike a git or OS failure,
which is expected, the `ValueError` is logged at warning level. In the image, the fallback is a
baked commit with no `dirty` key, so a silent parsing bug there would otherwise look like a clean
run (pre-PR review, tasks 5.4).

## D7. Tests

**Real repositories.** `tests/test_git_dirty.py` has a `_make_repo(tmp_path, monkeypatch)` helper.

- **Environment:**
  - deletes every `GIT_*` variable (`monkeypatch.delenv`);
  - sets `HOME`, `USERPROFILE` and `XDG_CONFIG_HOME` to empty temporary directories;
  - sets `GIT_CONFIG_NOSYSTEM=1`.

  Round 2 checked that no non-local config remains: `git config --show-origin -l --show-scope`.
- **Repository:** `init -b main`, a local identity, `commit.gpgsign=false`, `core.hooksPath=` and
  `core.autocrlf=false`.

**Argv fakes.**

- The fakes strip a leading `--no-optional-locks` and then dispatch on the subcommand.
- They compute
  `text_mode = any(kwargs.get(k) for k in ("text", "universal_newlines", "encoding", "errors"))`,
  and return `bytes` exactly when `not text_mode`.
- `rev-parse --show-toplevel` returns `os.fsencode(kwargs["cwd"]) + b"
"`.
- `status` and `ls-files` return `b""`.
- `test_git_argv_exact` pins the literal sequence and asserts bytes mode for commands 3–5.
- A fake that simulates a failing command returns `returncode=128` and raises `CalledProcessError`
  only `if kwargs.get("check")`, as real `subprocess.run` does. That way, dropping `check=True` is
  detected.

**Module import.** `test_git_dirty.py` imports the module (`import ... metadata as mc`) and reaches
`mc._worktree_marker` inside the test. Importing the not-yet-existing helper at the top would make
the whole file fail to collect, and turn the guards red.

**Golden constant.** It is confirmed on Windows and on Linux (WSL) before being committed. The state
has no symlinks and no executable modes, so it is portable.

## D8. Rollback

- Revert the squash commit. Nothing reads `diff_hash` v2, and records with `dirty: true` stay valid.
- A workflow blocked by an untracked path needs no code change: gitignore the path, or pass
  `--allow-dirty` to the bench.

## D9. Not changed

- **`settling.py`** is hash-pinned in every committed settling record and checked in CI. A
  follow-up issue will track sharing one helper after #204's freeze.
- **The `visualization-tooling` spec.**
  - *What it says:* line 807 ("so that `git diff HEAD` stays empty during every render and
    `git.dirty` stays false") names the old source of `dirty`.
  - *Why it stays:* the statement is still true. The render happens in a scratch directory outside
    the repository, so both `git diff` and `git status` stay clean.
  - *Why not now:* a MODIFIED delta must restate the whole 60-line requirement, which is a drift
    risk for a wording change.
  - *When it changes:* the next change that touches that requirement updates the wording.
- **`comparison_figure.py:608`**, "a local `matplotlibrc`, which `git.dirty` cannot see", stays as
  it is. The committed figures pin that file's sha256 (`renderer_sources`), so any edit, even to a
  docstring, fails `test_committed_comparison_figures` until all three figures are re-rendered.
  This was found during implementation (tasks 4.2). The sentence is fixed at the next re-render.
- **The trainer's `wandb.init(dir=…)`** stays as it is. Gitignoring `wandb/` is enough.
- **`add-apex-benchmarking/design.md:237`** stays as it is. It is a stale sketch in another
  change.
