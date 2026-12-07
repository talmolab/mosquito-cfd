# Design: add-weekly-report-command

The spec is the normative source for every rule, constant and field. This file gives only the
reasons, and names the requirement each reason supports.

## Context

The work spans three systems:

- **This repo** holds the command and the tested helpers.
- **The vault** is a separate git repo. Its root is wider than the reports folder and holds
  unrelated untracked notes.
- **The meeting.** The user presents the deck at subgroup, and its Drive link sits in the
  subgroup Google Doc. The user drags the file into Drive by hand, because the Drive connector
  refuses binary uploads.

## D1. Judgment in the prompt, mechanics in the module

What to say is judgment, so it stays in the prompt (Report Content Rules). Anything that must
not drift between weeks is tested code: Report Lint covers most content rules, and the gates
stay prompt-only, checked by the acceptance run (task 6.1). The heavy imports (matplotlib,
python-pptx, the time zone) are lazy, so importing the module stays cheap.

## D2. PR filter

- **Archive is decided by title.** Archive PRs often update test guards along with the specs
  (#238, #229).
- **Documentation is decided by `.md` or `openspec/`, not `docs/`.** A figure committed under
  `docs/` is real work.
- **File lists at gh's limit are refused.** gh truncates file lists at 100.

## D3. The deck (Report Deck and the Deck requirements)

`report.md` stays the checked source, and the deck is derived from it. That keeps one wording,
and the lint runs before anything is drawn. The reasons for each part:

- **Verbatim bullets with word caps.**
  - A separate "slide version" of each label would be a second wording to keep in sync.
  - The caps keep an item to one uncrowded slide, and they push the prose to be tight. They live
    in `lint_report`, so a long item fails before a deck exists.
  - The caps bind: 3 of the 4 items in the 2026-12-07 hand draft exceed them. Trimming could
    silently drop a scientific qualifier, which the lint cannot see. The never-drop rule (split
    the item, or drop the number) is the user's choice over not counting numbers toward the caps.
- **Definitions stay in the notes.**
  - The `**Defined:**` line and In plain terms are said aloud, not shown, so the slides stay
    uncrowded. This is the user's choice.
  - The Result still names the measure (for example Re_P), so the slide never shows an anonymous
    number.
- **The `**Defined:**` trigger is broad.**
  - It covers error metrics, comparison words, percentages, ratios and `Re`, because an undefined
    number is one the presenter cannot defend. `Re_P` and `Re_L` look alike on a slide.
  - It runs on rendered text with URLs removed, so `%20` in a link or an autolink cannot fire
    it. It ignores `Re-ran` and the required phrase "grid uncertainty unknown", but not a
    hyphenated metric such as `RMSE-based`.
  - It is separate from the seed rule's `_METRIC`, which asks a different question: does this
    claim need a seed count?
- **Figures on their own slides, after their item.** The figure is the thing presented. Sizing is
  by aspect ratio into a fixed area, so the PNG's `pHYs` no longer matters for display.
- **Click builds.**
  - The animation copies what PowerPoint itself writes for "by paragraph" builds.
  - Appear is the simplest entrance; a fade would add XML without changing what can be tested.
  - CI checks the XML (`check_deck`). Task 7.6 and every deck check confirm through COM that
    PowerPoint opens the deck and registers one on-click effect per bullet. The user confirms
    playback in Slide Show.
- **Notes in labelled blocks.**
  - The blocks follow the user's talk-deck layout: what to say, then the definition, then
    details if asked.
  - Every block is built from `report.md` and SPEC.json, so nothing in the notes goes unchecked.
  - The deck is shared by link, so the notes name no vault path.
- **Inline Markdown is a fixed subset.** With `markdown` removed, the subset is small enough to
  test exhaustively, and `Re_P` cannot turn italic.
- **The window is an argument.** `build_deck` takes the window rather than computing it.
  - Deck tests then never run git.
  - The commit gate can detect a window that changed between the deck build and the commit (Vault
    Commit Gate step 4).
- **Deterministic bytes.**
  - Fixed zip metadata and core properties make a rerun give the same file on any platform.
  - python-pptx's defaults would otherwise carry the library author's name and a 2013 date.
  - Byte equality is promised only for matching python-pptx, lxml, libxml2 and zlib versions,
    which are recorded.
  - The golden test compares `describe_deck` structure rather than bytes, because deflate output
    may differ across zlib builds.
- **Self-check before replace.** `write_report_deck` runs `check_deck` on the new file before it
  replaces the old one, so a deck that would not animate or open never reaches the folder.

## D3a. Fonts

- **Deck: STIX Two Text.**
  - It is the current STIX design and OFL-licensed. The user installs it once, from the
    stipub/stixfonts release that the charmap fixture names.
  - Every run names it explicitly, so a viewer without it sees a substitute font, not Calibri by
    accident of the theme.
- **Glyphs are checked against the font's own charmap.**
  - STIXGeneral, the obvious stand-in that ships with matplotlib, lacks `₀`, so it would reject
    φ₀.
  - STIX Two Text lacks `≈`, `≤`, `≥` and a few other math symbols (the committed charmap
    fixture shows which), so the content rules ask for words instead.
  - CI uses a committed list of STIX Two Text code points.
  - The CLI reads the installed files through a live `findSystemFonts()` scan, because
    matplotlib's font cache does not see a newly installed font. It takes the intersection over
    styles, because an italic run must also have the glyph.
  - `tool_versions.deck_font` records which font version the check ran against.
- **Figures: STIXGeneral via `report_style()`.**
  - A stale shared matplotlib font cache can omit the bundled STIX fonts, as it did on the
    maintainer's machine, while a fresh cache finds them. STIXGeneral then silently becomes
    DejaVu Sans, and mathtext symbols become DejaVu glyphs or dummy boxes.
  - So `report_style()` registers the bundled STIX files, and the lint checks the resolved file
    rather than the requested family, because matplotlib falls back to DejaVu Sans without a
    warning. The file name is checked, not its folder, so a system copy of STIXGeneral (for
    example `fonts-stix` on Linux) also passes.
- **Missing glyphs fail.** matplotlib reports a missing glyph through two channels (a warning
  for text, a log record for mathtext), so `lint_figure` captures both; a missing glyph would
  otherwise render as a box. `build_deck` refuses a slide character that is not in the deck
  font. No bundled STIX font has `⁴`, which is why the unit is written `mm$^4$`.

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

- **Injected animation XML is checked structurally in CI, not by PowerPoint.** Task 7.6 and every
  deck check confirm through COM that PowerPoint opens the deck and registers one on-click
  effect per bullet; the user confirms playback in Slide Show.
- **Viewers without STIX Two Text** see a substitute font, which may wrap differently. Overflow
  is checked only in the deck-check preview. The font is free to install.
- **The deck's structure and bytes depend on the python-pptx version and its template.** The
  Office template's theme is overridden by explicit run fonts on slides. The notes keep the
  template font, which only the presenter sees. An upgrade that changes `describe_deck` output
  means regenerating `good/deck.json` with the command in the test docstring.
- **Existing repo plotting code does not pass the lint as written.** Many labels lack a unit from
  the allowlist, some text is 8 pt, and none of it uses `report_style()`. Report figures are
  therefore written as small scripts in the report folder rather than by calling repo figure
  builders unchanged.
- **The allowlists may need new entries.** Each is a one-line change plus a test.
- **The reuse rule regenerates more figures than strictly needed.** This is accepted.
- **CI's uv is unpinned and the lock is unchecked** (#259). This change edits the dependencies
  twice, so each dependency commit runs `uv lock --check` locally until #259 lands.
