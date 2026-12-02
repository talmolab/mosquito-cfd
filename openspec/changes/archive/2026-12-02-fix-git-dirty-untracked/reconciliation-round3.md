# Review reconciliation, round 3

A focused round, chosen by the user: 1 Spec (sonnet) and 2 TDD (opus), on the round-2 edits only.
Both reviewers independently found the same blocking defect in the round-2 bytes-mode rule, and
reproduced it.

## Blocking

| # | Finding (reviewer's words) | Resolution | Where |
|---|---|---|---|
| R3-B1 | Spec and TDD: "`os.fsdecode(b'\xff')` raises `UnicodeDecodeError`" on Windows (`surrogatepass`). A non-UTF-8 index path crashes collection, and `UnicodeDecodeError` escapes `get_git_info`. `fsdecode` also depends on the POSIX locale. TDD fix: "decode every git output with `b.decode("utf-8", "surrogateescape")` … add `ValueError` to the two `except` tuples". | Adopted verbatim: the decoding rule, and `ValueError` as a backstop. A cross-platform test enters `bad\xff.txt` through `update-index --index-info`. Mutant w is added. | spec, requirement 2 (first paragraph); spec, requirement 3 (`ValueError` backstop); scenario "a non-UTF-8 path in the index does not break collection"; design D1 "Bytes mode", D6; tasks 3.1 and 3.2 |
| R3-B2 | TDD: "`--show-toplevel` is still read as text with `errors="replace"`" — a repo under a non-UTF-8 directory then fails on Linux, a regression from current code. Fix: "read `show-toplevel` in bytes mode, strip `b"\n"` and decode as in B-1". | Adopted verbatim. | spec, requirement 2 (first paragraph); scenario "a repository under a non-UTF-8 directory"; mutant v widened |

## Important

| # | Finding | Resolution | Where |
|---|---|---|---|
| R3-I1 | Spec: `_worktree_marker(path)`'s argument is ambiguous. | It takes the absolute path `<top level>/<changed path>`. POSIX opens it as the `surrogateescape`-encoded bytes; Windows as the `str`. | spec, `worktree` key |
| R3-I2 | Spec: requirement 3 does not say commands 2 and 6 are unchecked. | Added: "A non-zero exit of command 2 SHALL yield `branch: "detached"`, and of command 6 SHALL omit `repository`. Neither fails the collection." | spec, requirement 3; scenario "a missing origin remote does not fail the collection" |
| R3-I3 | Spec: MODIFIED "On the first git invocation failing" is ambiguous. | Changed to "On the first collection failing". The not-retried scenario keeps its `rev-parse HEAD` precondition, so "exactly one git invocation attempt" stays true. | spec, MODIFIED requirement |
| R3-I4 | TDD: `test_bench_driver_refuses_untracked` can pass for the wrong reason. | Taken as specified: the `corpora` fixture, `_isolate_env`, and a spy around the real function. It asserts `dirty is True`, a `diff_hash` and no `error`; then `main(...) == 2`, no output directory, and "dirty" in stderr. A clean control is added. | tasks 3.1, Integration |
| R3-I5 | TDD: "The 'text is not set' rule for the fakes is wrong" — `subprocess` is in text mode if any of `text`, `universal_newlines`, `encoding` or `errors` is truthy. | Taken verbatim: a separate bytes kwargs dict in the implementation, and a `text_mode` rule in the fakes. `show-toplevel` returns `os.fsencode(cwd) + b"\n"`. The argv test asserts bytes mode. | design D1, D7; tasks 2.1, 3.1, 3.2 |
| R3-I6 | TDD: "Mutant o survives if the failure fake raises regardless of `check`." | The fake returns `returncode=128` and raises only `if kwargs.get("check")`. | design D7; tasks 3.1 |
| R3-I7 | TDD: the symlink marker's `os.readlink(p).encode()` fails on a non-UTF-8 target. | Defined as the sha256 of the target's bytes: POSIX `readlink` on the bytes path; Windows `utf-8`/`surrogatepass`. | spec, `worktree` markers |

## Noted

- WSL: `bash -lc` hung, and `bash -c` works. Updated in tasks 3.2.
- Every other round-2 item was confirmed OK by both reviewers. That includes the unmerged-path
  layout, checked on Linux: `UU c.txt`, and stages 1, 2 and 3 in order.
