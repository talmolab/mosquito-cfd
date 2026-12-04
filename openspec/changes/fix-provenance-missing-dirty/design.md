# Design: fix-provenance-missing-dirty (#234)

## Context

A `git` block takes one of these shapes:

| Shape | Written by | Reaches `run_provenance`? |
|---|---|---|
| `{commit, branch, dirty, [diff_hash], [repository]}` | `get_git_info`, git worked | yes (pod record) |
| `{commit, source: "docker-image-build-arg"}` | `get_git_info`, git failed, baked commit set | yes (pod record) |
| `{commit, source: "cli-override"}` | `metadata_capture.resolve_git_info --git-commit` | no: only in aggregator records, which have no `status` and are already refused |
| `{error: ...}` | `get_git_info`, nothing worked | yes; refused on `git.commit` |

The 27 fine pod records on Z: are all the second shape, and each `git` block is identical to its
committed copy (checked on 2026-12-03).

**The Argo pod.** It runs `/opt/cfd/mosquito-cfd/.venv/bin/python -m ...run_one_config` with
working directory `/opt/cfd/mosquito-cfd` (`force-surrogate-single-config.yaml:107`). The venv is
built in the image from the image's own `src/`. NFS is mounted only at `/workspace`. The image
holds `.git` directories only for the three solver clones under `/opt/cfd/{amrex,AMReX-Hydro,IAMReX}`,
none of them at or above the working directory. So `git rev-parse HEAD` exits 128, and the code
that ran is the code the digest pins. CI bakes `MOSQUITO_CFD_COMMIT=${{ github.sha }}`
(`.github/workflows/docker.yml:129`).

## D1. The reader: a missing `dirty` is clean only in the exact baked shape

**Decision (user, 2026-12-03, tightened after review F5):** with no `dirty` key, `run_provenance`
accepts `git` only when its key set is exactly `{"commit", "source"}` and `source ==
BAKED_COMMIT_SOURCE`. Otherwise it raises with field `git.dirty`.

- **Why the baked shape is safe:** since this change, `get_git_info` writes it only when `GIT_DIR`
  is unset or empty and no `.git` entry is at or above the calling directory (D3). Then the image is the
  only source of the code, and the digest that `run_provenance` already requires pins it. For
  older records, see Limits.
- **Why the exact key set:** the writer returns exactly two keys. Any extra key means something
  else wrote or edited the block. `diff_hash` exists only on a dirty tree, so
  `{commit, source, diff_hash}` is a truncated dirty record.
- **Why not refuse every missing `dirty`:** it rejects all 27 fine records.
- **Why not keep accepting:** a block with no `dirty` attests nothing about the tree.
- **A present `dirty` is judged alone:** `{commit, source: baked, dirty: true}` is refused, and
  `{commit, dirty: false}` is accepted. Review F5 also proposed refusing any block that has both
  `dirty` and `source`; this is declined in the reconciliation.
- **Matching:** `==` on the value as written, with no type check: `==` between the string and any
  non-string JSON value is already false, so an `isinstance` check would be an equivalent mutant.
- **Code shape:** present and absent `dirty` are decided by one `if "dirty" in git: ... else: ...`
  (round-3 review). With two independent `if`s, a mutant that detects "absent" with
  `git.get("dirty") is None` is equivalent. With `if/else`, the mutant becomes
  `if git.get("dirty") is not None:`, which sends `dirty: None` to the absent branch: the present-`dirty` check already refuses
  `dirty: null`, with the same message. With `if/else`, the `dirty: None` contrast case kills it.
- **The message's `{'commit', 'source'}`** is literal text, never `repr` of a set, whose order
  depends on the hash seed.
- **The message** is one fixed template, so tests can pin it exactly before implementation:
  `is absent, so git must be exactly {'commit', 'source'} with source 'docker-image-build-arg'; got keys <repr(sorted(git))> and source <repr(source) | absent>`.
  So an absent `source` and `source: null` read differently, and extra keys appear in sorted order
  whatever the dict's insertion order. One template means there is no precedence between "extra
  keys" and "wrong source" to specify (round-2 review).

## D2. One definition of the source string

`BAKED_COMMIT_SOURCE = "docker-image-build-arg"` lives in `mosquito_cfd._provenance`.
`benchmarks.metadata` imports it in place of `_SOURCE_DOCKER_BUILD_ARG`. An AST test checks that no
other module under `src/mosquito_cfd/` contains the literal, so renaming the old private constant
cannot reintroduce a second copy. The comment at `force_surrogate/metadata_capture.py:107` claims
`"cli-override"` "mirrors" the baked constant, which is wrong; it is corrected to say both are
`git.source` values.

## D3. The writer: baked commit only when no repository is visible

**Decision (user, 2026-12-03, widened after review F2).** `get_git_info` reads
`MOSQUITO_CFD_COMMIT` only when all of the following hold. Otherwise it returns the error dict.

1. **No attempt raised `ValueError`.** A `ValueError` is unexpected: either git ran and its output
   could not be parsed, or the arguments were invalid before git started (a NUL in the path).
   Neither shows that no working tree was present. The warning is still logged. The retry still
   runs after a first-attempt `ValueError`, and a successful retry is still returned.
2. **`GIT_DIR` is unset or empty.** If it is set, git was pointed at a repository.
3. **No `.git` entry exists at or above the calling directory.** The calling directory is
   `repo_path`, or `Path.cwd()` when `repo_path` is `None`. The walk covers the union of
   `os.path.realpath` and `os.path.abspath` of that directory, and each one's parents:
   - `realpath` absolutizes relative and drive-relative paths and resolves symlinks. Git
     discovers from that physical path.
   - `abspath` adds the logical parents of a path reached through a link. Git does not discover
     from those, so that half only over-detects and fails closed. Round 3 confirmed that git
     returns 128 for a link inside a repository pointing outside it.

   Any error from making the paths (`OSError`, including `FileNotFoundError` for a deleted cwd, or
   `ValueError` for a NUL on POSIX) counts as present. Each candidate `p / ".git"` is then checked
   with `os.lstat`, looked up through the `os` module at call time so a test can patch it:
   - `FileNotFoundError` or `NotADirectoryError` from `lstat` means absent;
   - any other `OSError` (`PermissionError`, `ELOOP`, `ENAMETOOLONG`), or a `ValueError`, counts
     as present, so the gate fails closed.

   The round-3 review ran a prototype on Windows, in WSL and inside the `:fp64` image. In the pod,
   the walk is `/opt/cfd/mosquito-cfd`, `/opt/cfd`, `/opt`, `/`, all `ENOENT`, as root. A false
   refusal there is not possible.

   **Why not `os.path.lexists`** (round-2 review): it is
   `try: os.lstat(p) except (OSError, ValueError): return False`, so it never raises, and an
   unreadable parent would read as "no `.git`". The gate would then fail open, and a test that
   patched `lexists` to raise would test a path production never takes.

**Why condition 3:** review F2 reproduced the baked commit being returned on this worktree. With
`status` failing after `rev-parse HEAD` had succeeded, the real HEAD was replaced by the baked
value. In a container the same thing happens for a mounted checkout that git refuses ("dubious
ownership" as root, or a Windows worktree pointer whose retry fails). Condition 1 alone missed all
of these.

**Discovery:** the check walks both the absolute and the symlink-resolved path, ignoring
`GIT_CEILING_DIRECTORIES` and filesystem boundaries. So it finds every repository git discovers
through a `.git` entry. It does not detect a bare repository, or a git directory used as the
working directory, both of which git also discovers (see Limits). `GIT_WORK_TREE`,
`GIT_COMMON_DIR` and `GIT_CEILING_DIRECTORIES` alone do not make a repository visible. Git rejects
an empty `GIT_DIR`, so treating empty as unset is safe.

**Effect on the pod:** none.
- No `.git` exists at `/opt/cfd/mosquito-cfd`, `/opt/cfd`, `/opt` or `/`. The image clones only
  `/opt/cfd/{amrex,AMReX-Hydro,IAMReX}` and copies only the project files and `src/`.
- The workflow templates set only `POD_NAME` and `NODE_NAME`, with no `GIT_*` variables.
- The pod mounts only `/workspace`.
- The sibling solver clones are not on the walk; a test pins that.

**Effect on a documented local workflow:** `docker run -v $(pwd):/workspace ...:fp64`
(`README.md:21`) run from a checkout's root. The image's final `WORKDIR` is `/workspace`, so the
checkout's `.git` is visible.
- Where git fails on the mount (for example "dubious ownership" as root), a record now has the
  error dict instead of the baked commit. That is the intended effect: the code that ran may be the
  mounted checkout's.
- Where git succeeds there, the real git information is recorded, as before.

**Effect on consumers of the error dict:**
- `run_provenance` and `metadata_capture.extract_git_info` refuse it (no commit).
- `sweep._git_commit` records the error string as the commit; that is #235, out of scope.
- The bench records the error state as dirty and runs only under `--allow-dirty`.

## D4. The bench keeps its stricter rule

**Decision (user, 2026-12-03).** `surrogate_bench.runner._is_dirty` is unchanged. The bench judges
its own checkout at launch, on a host where git is expected to work, so an unknown state is a
failure to measure, and `--allow-dirty` is the way through. The field corpus judges a pod's
finished record, where the digest pins the code. No artifact is judged by both rules: the bench
judges the analysis checkout, the corpus judges pod records. So the asymmetry never lets one
artifact be clean in one place and dirty in the other.

Two tests pin this:
- one baked-shape block: `_is_dirty` is `True` and `run_provenance` accepts it;
- the bench's existing refuse-before-any-write test, extended with the baked-shape state: it
  refuses without `allow_dirty`, and the same call with `dirty: false` does not refuse.

The bench's driver (`scripts/run_surrogate_bench.py:168-170`) already adds `dirty: True` to a state
that carries none before `_validate` runs. So the pin is on `_validate`'s own rule, which is the
code a future unification would change.

## D5. Re-checking records

**Committed records.** The `run_metadata_<config>.json` files are aggregator records with no
`status`, so the full `run_provenance` refuses them on `status`. The test therefore runs `run_provenance`
on a minimal record that is valid in every field except `git`, which is each file's own block, and
compares the field tag raised (or acceptance) with a table naming every tracked path.

- The paths come from `git -C <repo root> ls-files -z -- '*run_metadata*.json'`, with every
  `GIT_*` variable removed from the environment (as `_isolate_env` does in `tests/test_git_dirty.py`).
- Table keys are the strings git prints (always `/`).
- Files are read as UTF-8.
- If git cannot run, the test fails rather than skips.

| Verdict | Files (2026-12-03) |
|---|---|
| `accept` | 27 `examples/prelim_sweep_fine/run_metadata_s*.json` (baked shape); 23 records with `dirty: false` |
| `refuse git.dirty` | `examples/flapping_wing/run_metadata_t2a.json` (`dirty: true`) |
| `refuse git.commit` | `examples/flapping_wing/run_metadata_t3c.json` (`commit: "81d6306"`, a short SHA) |
| `no git object` | 4 `examples/settling_check/*_run_metadata.json`; 4 under `tests/fixtures/run_metadata/` |

That is 60 files. Every verdict is the same on main and under the new rule. So this test is a
**regression pin**: it would catch over-refusal, but it cannot detect the new branch being deleted.
The new branch is covered by the field-surrogate scenarios. Mutation pins the table's value
(tasks 1.5).

This test also fails inside the `:fp64` image, which has no `.git`. Pytest is never run there.

**Real pod records.** The check is a function, `_check_fine_runs(root)`. It requires:
- the directory names under `root` to equal the config names of the committed
  `examples/prelim_sweep_fine/sweep_manifest.json` (27 on 2026-12-03);
- each `run_metadata.json` to pass `read_run_metadata` and `run_provenance`;
- each `git` to be exactly the baked shape.

CI unit-tests the function against synthetic roots:
- the full manifest's configs, all baked: passes;
- one config missing: fails;
- one extra directory: fails;
- one record with `{commit, dirty: false}`: fails;
- one refused record: fails.

The Z: test is a thin wrapper: `_fine_runs_root()` reads `MOSQUITO_CFD_FINE_RUNS_ROOT`.
- Unset or empty: the test skips.
- Set to anything that is not a directory (a nonexistent path, a file, `" "`): the test fails, so
  a mistyped root cannot pass by skipping.

`_fine_runs_root()` has its own CI unit tests.

## Limits (stated, not fixed)

- The baked commit says which commit the image was built from. Whether that build checkout was
  clean is outside this guard. CI builds from a clean `github.sha` checkout.
- A record written by hand in the exact baked shape passes. This guard checks shape, not
  authenticity.
- A baked-shape record written by an image built **before** this change may come from a part-way
  git failure on a visible tree, and the reader cannot tell. The 27 fine records are safe, because
  the pod's working directory had no repository (see "The Argo pod" above).
- The writer gate does not detect a bare repository, or a git directory used as the working
  directory. Neither occurs in the pod.
- `wing.vertex` is staged from NFS (`run_one_config.py:261`), and the record does not hash it. It is
  pinned by neither the digest nor `dirty`. The pre-PR review found that the staged copy is not
  byte-identical to the committed file:
  - the NFS copy, `Z:/.../prelim_sweep_fine/wing.vertex`, has sha256 `9fe1f07c…`, and is the
    Windows CRLF working copy;
  - the committed blob is LF, with sha256 `f56e0d69…`;
  - the two match once the CRs are stripped. `*.vertex` has no `.gitattributes` eol rule.

  The geometry matches the commit, but a rebuild from the commit does not reproduce the bytes the
  solver read. This predates this change; follow-up #244.
- The recorded `docker_image` digest is checked only for its format. Nothing checks that it is the
  image that ran: the Argo template takes `image` and `docker-digest` as separate parameters. The
  baked commit could be checked against the image's `com.mosquito-cfd.commit` label at that
  digest. Follow-up #245.
- The baked shape can also come from code outside the image:
  - a checkout mounted without its `.git`, such as an exported tree;
  - `MOSQUITO_CFD_COMMIT` set by hand on a host with no repository visible.

  In both cases no repository is visible, so the gate cannot tell. The 27 fine records are
  unaffected: the Argo pod runs the image's own venv from `/opt/cfd/mosquito-cfd`.
- `run_provenance` does not check `git.repository`. A record that names another repository with
  `dirty: false`, such as a pod run from under a solver clone (below), passes. Follow-up #245.
- The image contains other `.git` entries: directories for the three solver clones, and uv's
  empty marker file `/root/.cache/uv/sdists-v9/.git`. None is on the pod's walk. Only the pod's working
  directory keeps `get_git_info` from finding them. A pod run from under `/opt/cfd/IAMReX` would
  record IAMReX's commit as the repository commit.

## Alternatives considered

- **Allowlist the 27 committed records by path or run id:** a frozen list every new corpus would
  have to grow, against the project's "allowlists must not grow" practice.

## Implementation notes (reconciled against this design and the spec deltas)

Each behaviour, structure and mechanism named in the proposal, this design and the spec deltas was
checked against the code and the tests. Two small deviations remain.

### Why `sorted(git, key=str)` instead of `sorted(git)`?

The approved message spec said `<K>` is `repr(sorted(meta["git"]))`. The code sorts with `key=str`.
- For a block read from JSON, every key is a `str`, so the output is identical. The message tests
  pin it exactly.
- `run_provenance` can also be handed a dict directly. `sorted` on mixed key types would then raise
  `TypeError`, breaking the module's contract that every error is a `ValueError` with the stated
  prefix.

The pre-PR review asked for the spec to say the same, so the field-surrogate delta now reads
`repr(sorted(meta["git"], key=str))`.

### Why a warning when the baked commit is refused?

Not in the approved proposal. The pre-PR review (code quality item 1 and reproducibility I3) found
that a refused baked commit leaves no trace. The pod writes `{"error": ...}`, and the record is
refused only later, after the cluster run has been paid for.

`get_git_info` now logs one warning naming the reason: `GIT_DIR` set, the `.git` found, or the
path that could not be checked. It does this without reading `MOSQUITO_CFD_COMMIT`, which the
spec requires, so a refusal is logged whether or not a baked commit was supplied.
- To make that possible, the gate became `_repository_visible_reason`, which returns the reason or
  `None`, and the walk order is fixed (realpath, then abspath).
- The spec delta and a scenario were added.
- It was built test-first (red `bf76924`), and the writer mutants were re-run against the
  refactored gate.
- A narrow re-review of that commit, by reproduction, found one refusal with no warning. With
  `repo_path=None`, which both production callers pass, a failing `Path.cwd()` returned the error
  dict before reaching the gate. That early return now logs the same "calling directory cannot be
  resolved" reason (red `67a0f17`). The re-review found nothing else beyond nits outside this
  change: a `str` `repo_path` raises `TypeError` (hinted `Path`), and the wording when no baked
  commit is set.

Reading the env variable first, as one reviewer suggested to skip the walk off-pod, was not done.
The spec says `MOSQUITO_CFD_COMMIT` is read only when every condition holds, and the
`baked_recorder` tests pin that.

### Why `gh-04` instead of WSL for the POSIX-only mutants?

Task 3.4 says to run the POSIX-only mutants in WSL. WSL stopped answering during implementation
(`Wsl/Service/WSAETIMEDOUT` on every call, while `wsl -l` showed Ubuntu running). Restarting it with
`wsl --shutdown` would also have stopped docker-desktop under other active sessions, so it was left
alone.

The mutants were run instead on `gh-04`, the lab's Linux machine:
- Ubuntu, non-root (uid 1000);
- a separate worktree `~/wt-234` at the pushed branch head `b9e2682`;
- a separate uv environment.

Results: (k), (m), (o) and (r) were each killed by their planned POSIX tests. That covers (h2) the
locked parent, (h3) the dangling symlink, (h4) the deleted working directory, and the file
`repo_path`. The gate tests had already passed in WSL, at green, before it became unreachable.
