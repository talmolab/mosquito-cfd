# Design: add-weekly-report-command

The spec is the normative source for every rule, constant and field. This file gives only the
reasons, and names the requirement each reason supports.

## Context

The work spans three systems:

- **This repo** holds the command and the tested helpers.
- **The vault** is a separate git repo. Its root is wider than the reports folder and holds
  unrelated untracked notes.
- **Google Docs** is where the report is read, at a glance, in a meeting.

## D1. Judgment in the prompt, mechanics in the module

What to say is judgment, so it stays in the prompt (Report Content Rules). Anything that must
not drift between weeks is tested code: Report Lint covers most content rules, and the gates
stay prompt-only, checked by the acceptance run (task 6.1). The heavy imports (matplotlib,
markdown, the time zone) are lazy, so importing the module stays cheap.

## D2. PR filter

- **Archive is decided by title.** Archive PRs often update test guards along with the specs
  (#238, #229).
- **Documentation is decided by `.md` or `openspec/`, not `docs/`.** A figure committed under
  `docs/` is real work.
- **File lists at gh's limit are refused.** gh truncates file lists at 100.

## D3. HTML with inline images

Markdown pasted into Google Docs drops its images, and `file://` images are not uploaded. Data
URIs pasted from a browser are expected to arrive with the text. This is checked by hand (task
6.1). If it fails, paste the text and drag in each PNG, named by its `alt` text.

- **Width.** The width comes from each PNG's own `pHYs` dpi. Repo figures use 110–150 dpi, so
  dividing by a fixed 200 would shrink them.
- **Converter.** Python-Markdown is used rather than a custom converter. `markdown-it-py` is in
  the lock only off Windows.

## D4. Figure standard

- **Units.** Every solver quantity is nondimensional, so "a unit in brackets" would pass
  anything. An exact allowlist, with the unit at the end of the label, makes the check able to
  fail.
- **Time.** A time axis must carry a scale, so comparisons across f* are like-for-like.
- **Frames.** Labels name the frame as a phrase. The project's sign wording ("on wing") contains
  "wing", so a substring test would let it pass as a frame (open issue #203 is exactly this
  confusion). Symbol patterns are case-sensitive so that prose such as "my run" or "cf." is
  not taken for `M_y` or `C_F`. The frame phrases follow `docs/coordinate-convention.md`, where
  "body frame" means the wing body frame. If a moving insect body is added (future-work §6),
  revisit this list.
- **Normalization names the right reference.** Moments are normalized by `M_ref`, forces by
  `F_ref`. A caption that names the wrong one is as misleading as the old 624.79 value.
- **Repo plotting helpers.** Existing label maps (e.g. `comparison_figure.py`'s `CF_x (lab x
  force)`) say "lab", not "lab-frame", so they fail the lint. This is intended. Report figures
  restate their labels.
- **Captions.** Captions name the normalization, and the moment reference for moments. Old
  figures differ in exactly these.

## D5. Reused figures

An old figure can carry the on-fluid sign, the wrong moment point, F_ref = 624.79, or the
pre-#141 model. A label check catches none of these. So the policy has three parts:

- **Content introduced at or after every fix.** The test is on the figure's exact bytes (the
  commit that first introduced its blob), not on its path. A `git mv` or a revert to pre-fix
  bytes would otherwise make an old figure look current. Older fixes are covered because they
  are ancestors of the listed merges.
- **Current main.** Requiring that HEAD equals `origin/main` stops unmerged figures from passing
  as current.
- **Open issues.** These are handled in the prompt, because no commit fixes them yet.

## D6. Provenance

- **PNG bytes** depend on matplotlib, FreeType, Pillow/zlib and the platform. The `Software`
  chunk is dropped and those versions are recorded, so a hash match is promised only when they
  match.
- **mosquito-cfd `dirty`** follows the #187 rule.
- **Vault `dirty`** ignores untracked files outside the folder; otherwise it would always be true.

## D7. Gates and failure safety

- **Staged work.** The vault root holds other work, which is the reason for the empty-index
  check and the pathspec commit.
- **The window.** A previous report counts only when its `metadata.json` is in HEAD. Neither a
  rejected draft nor an aborted run can shrink the next window. A git error other than "not a
  repository" raises, because a silent 7-day fallback would lose a missed week.
- **Folder check before and after the commit.** Checking the staged set before committing
  catches stray files and a `.gitignore` that silently skipped figures. The check afterwards
  never auto-repairs, because amending is forbidden.
- **Rollback.** Revert the commit (locally only; the vault is never pushed). After a revert the
  folder is in neither HEAD nor the index, so `init` treats it as a draft and needs
  `--overwrite-draft`.

## D8. Pacific time, half-open window

gh timestamps are UTC, and the meetings are on Pacific dates. A half-open interval of Pacific
days counts each event once. `in_window` fixes the zone instead of taking a `tz` argument:
there is one meeting zone, and a parameter would only add a way to get it wrong. `tzdata` is
declared directly; before this it was only a Windows-only transitive dependency of pandas.

## D9. CI history depth

The convention-fix pin needs the main-branch history. A blobless full clone
(`fetch-depth: 0`, `filter: blob:none`) gives the commit graph without downloading every blob.

Side effect: `tests/test_full_corpus_deck.py::test_fine_corpus_git_commit_names_a_capable_commit`
has always skipped in CI (the commit was absent from the shallow clone). It now runs, and its
`git show` of an old blob triggers one lazy fetch from the public repo. The pin test fails,
rather than skips, on a shallow clone under `GITHUB_ACTIONS`, so a future checkout regression
is visible.

## Risks / Trade-offs

- **Data-URI images may be dropped on paste** (see D3).
- **Existing repo plotting code does not pass the lint as written.** Many labels lack a unit
  from the allowlist, and some text is 8 pt. Report figures are therefore written as small
  scripts in the report folder rather than by calling repo figure builders unchanged.
- **The allowlists may need new entries.** Each is a one-line change plus a test.
- **The reuse rule regenerates more figures than strictly needed.** This is accepted.
- **The golden HTML depends on the `markdown` version.** An upgrade means regenerating it with
  the command in the test docstring.
