# Design: add-weekly-report-command

The spec is the normative source for every rule, constant and field. This file gives only the
reasons, and names the requirement each reason supports.

## Context

The work spans three systems:

- **This repo** holds the command and the tested helpers: the window, the PR filter, the report
  lint, the figure style and lint, the slide plan and its math images, and the metadata.
- **The vault** is a separate git repo. Its root is wider than the reports folder and holds
  unrelated untracked notes. From the 2026-12-08 revision on, it also holds the shared deck
  helper (`deck-style/`) that turns a slide plan into a deck in the user's house style. The same
  helper can build lab-meeting slides.
- **The meeting.** The user presents the deck at subgroup, and its Drive link sits in the
  subgroup Google Doc. The user drags the file into Drive by hand, because the Drive connector
  refuses binary uploads.

## D1. Judgment in the prompt, mechanics in the module

What to say is judgment, so it stays in the prompt (Report Content Rules). Anything that must
not drift between weeks is tested code: Report Lint covers most content rules, and the gates
stay prompt-only, checked by the acceptance run (task 6.1). The heavy imports (matplotlib, the
time zone) are lazy, so importing the module stays cheap.

The deck is drawn by Node code in the vault, which this repo's CI cannot run. So the boundary
between the two is a JSON slide plan (`deck.json`) that this repo writes and tests. Everything
that decides what a slide says is on this side of the boundary; the vault side only places it.

## D2. PR filter

- **Archive is decided by title.** Archive PRs often update test guards along with the specs
  (#238, #229).
- **Documentation is decided by `.md` or `openspec/`, not `docs/`.** A figure committed under
  `docs/` is real work.
- **File lists at gh's limit are refused.** gh truncates file lists at 100.

## D3. The deck, in the user's house style (revised 2026-12-08 and 2026-12-09)

### Why the 2026-12-07 deck was replaced

The acceptance run (task 6.1) built that deck and the user's Slide Show check failed it:

- `Re_P` showed as underscores, not math;
- the bullets were crowded at the top of the slide and the bottom half was empty;
- the title slide said "end day excluded";
- it had too many slides (one per item plus one per figure), and was hard to read and follow.

The user's own subgroup update (2026-11-23) and lab-meeting deck (2026-11-24) already have a
style that works, and subgroup slides need to drop straight into lab-meeting decks. So the weekly
deck now uses that style, built by the same tool (pptxgenjs) from a shared helper in the vault.

### What a week's deck looks like

Illustrative only; the normative layout is House Style Deck.

1. **Title slide** on the primary (slate) background: project title, "Weekly update", and the
   presenter, group and date. The window is in its notes, not on the slide.
2. **Per item (at most 5): a definitions slide, then the item slide** (revised 2026-12-09).
   The definitions slide comes only when the item has a Terms line, which it must have when any
   slide line holds math:

   ```
   ┌────────────────────────────────────────────────────────────────┐
   │ Terms and symbols                                              │  fixed title
   │ ▬  #231                                                        │  PR links
   │                  k = π c̄ / (2 Φ r₂)                            │  equation (image)
   │   Re_P  peak stroke speed at mid-span × max chord / ν    click │  one entry per click
   │   k     reduced frequency                                click │  (at most 8 entries of
   │   c̄     mean chord                                       click │   14 words, one line
   │   Φ     total stroke angle, peak to peak, 2φ₀ in radians click │   each)
   │   φ₀    stroke half-amplitude, quoted in degrees         click │
   │   r₂    radius of gyration of the wing                   click │
   │   ν*    dimensionless viscosity of the corpus            click │
   │ 1 | E. Berrigan | Talmo Lab | 2026-12-07                       │  footer
   └────────────────────────────────────────────────────────────────┘
   ┌────────────────────────────────────────────────────────────────┐
   │ The mosquito lies beyond the corpus in Reynolds number and k   │  claim title
   │ ▬  #231                                                        │  PR links
   │ ┌──────────────────────────────────┐  A. coluzzii Re_P = 118.6 │  key line  (click 1)
   │ │                                  │  and k = 0.988            │
   │ │            figure                │  Our 27 corpus configura- │  panel sentence
   │ │         (about 60 %)             │  tions span Re_P 42.6–90.5│  (click 2)
   │ │                                  │  and k 0.383–0.602.       │
   │ │                                  │  …second sentence…        │  (click 3)
   │ └──────────────────────────────────┘                           │
   │ 27 configurations at ν* = 0.115; from kinematics, no CFD       │  scope line
   │ 2 | E. Berrigan | Talmo Lab | 2026-12-07                       │  footer
   └────────────────────────────────────────────────────────────────┘
   ```

   Every item has a figure unless SPEC's `no_figure` gives the reason, which the user sees.
3. **One closing slide**: Also (each part with its PR links) and Next, one bullet per click.

So a week with 5 items, 4 of them with math, is 11 slides. That is more slides than the
2026-12-08 design's 7, but each holds less: the user chose uncrowded slides over fewer slides
(2026-12-09).

### Why definitions get their own slide (revised 2026-12-09)

The 2026-12-09 preview put the equation and a one-line symbols list in the panel column. The
user's feedback: every equation and variable must be defined explicitly, and the slides must
not be crowded. A full definition of every symbol does not fit in a 2.95 in column next to a key
and two sentences, so the definitions move to a slide of their own, just before the item.

- **Per item, not one deck-wide glossary.** Lab-meeting decks are prepared separately and can
  take a definitions slide with its item slide, as a pair. A deck-wide glossary slide would
  have to be cut apart for that. The cost is repetition: a symbol used on two items is defined
  on both definitions slides.
- **Checked, not trusted.** `math_symbols` lists the symbols of each math span, and the lint
  requires every symbol on the item slide, in the equation and inside the definitions to be
  defined, item by item. The hard parts are telling a symbol from a unit (`\mathrm{N}` after a
  number is newtons, alone it is a symbol) and a power from a name (`x^2` is x, but `R^2` is the
  fit score, not the square of the wing length `R`); a known-answer table pins those choices,
  and an unknown command is a problem rather than skipped. A Greek letter or a Unicode
  subscript written as plain text would escape the check, so the lint refuses it outside math.
  A symbol only inside a figure is checked by eye at the deck check (question 8).
- **Sized to fit.** At most 8 entries of at most 14 words, so each entry is one 16 pt line and
  eight of them fit under the equation. The #231 item, the densest so far, needs 7.
- **Terms in words too.** An entry may define a word (`slip wall: …`), so an outsider's term
  that is not a symbol has a place on the slide, not only in the notes.

### Why every item has a figure (revised 2026-12-09)

In the 2026-12-07 preview, three of four items had no figure, though two of their PRs (#255,
#226) had added figures. The rule "give most items a figure" let the drafter skip the search. Now
the command searches in a fixed order (images in the item's own PRs, from the paginated file
list Step 3 already fetched; then repo figures on `origin/main` its sources name; then a
generated figure from data in hand), and the lint refuses a figureless item unless SPEC's
`no_figure` states why. A found figure is a reused figure, so the reuse, provisional-PR and
mosquito-claims rules apply to it and its caption. The reason is printed in that item's notes
and listed at the review gate.

### Why panel lines are sentences (revised 2026-12-09)

"half-amplitude about 19.5°, below our φ₀ grid" was unreadable to an outsider. A panel part is
now one full sentence of 6 to 20 words: what was measured, against what, and what it means. The
lower bound is a nudge, not proof; readability is judged at the deck check (question 6). The
spec's example pair, "Bomphrey et al. 2017 measured a 39° peak-to-peak stroke in male *Culex
quinquefasciatus*." and "Halved, that is a half-amplitude of 19.5°, below our smallest stroke
half-amplitude, φ₀ = 35°.", keeps φ₀ for our configuration parameter only (task 6.1's ruling).

### Why results are items, not Also parts (revised 2026-12-09)

The 2026-12-07 draft put the surrogate comparison bench (#224), a result with a figure, in the
Also line. Also is now for tooling, provenance, refactors and process. This is a prompt rule; it
is not machine-checked, because SPEC does not record what a PR is about.

### Why the PR links sit under the title

The user asked for the PRs on the slides, as the Google Doc bullets had them. They are written
the way the report already writes them, as a trailing link group on the `###` heading
(`### <claim> ([#231](url), [#242](url))`), so the reference check (every `references` URL is a
link inside its item) is unchanged. The plan splits the heading into the claim title and the
link line. Each link is a clickable run. A line that holds math is drawn as an image, so it may
not hold a link.

### Why the slide carries few words and the notes carry the rest

The house style puts one claim, the figure, 2 or 3 numbers and one scope line on a slide, and
says everything else aloud. So an item's labels split into slide labels (Key, Panel, Scope on
the item slide; Equation and Terms on its definitions slide) and notes labels (Why, Result, Conclusion, In plain terms, Defined); the labels,
their order, which are required and their caps are in Report Content Rules and Report Lint. The
caps came from the box sizes in `make_subgroup.js` (26 pt title over 9.2 in, 20 pt key and 14 pt
panel over 2.95 in). An item holds at most one figure, because the layout has room for one; a
second figure is a second item, with its own claim.

Moving Why, Result and Conclusion off the slide moves the qualifiers the Numbers rules require
off it too, and a subgroup slide is later copied into a lab-meeting deck without its notes. Three
rules keep the slide honest on its own:

- every number in the key, panel and scope also appears, with the same sign, digits and
  exponent, in the Result or Conclusion, where the Numbers rules bind it;
- the scope line states what the numbers hold for, and the seed count, baseline and grid
  uncertainty where they apply;
- a surrogate metric on the slide needs a seed count on the slide.

The 30/70-word caps on Why, Result and Conclusion stay: they now keep each item's spoken part to
about 20 seconds rather than fitting bullets.

### Why math is rendered with matplotlib mathtext and Computer Modern

The user asked for LaTeX-style rendering of variables, equations and numbers. Three ways were
considered:

- **mathtext with the Computer Modern set (chosen).** It gives the LaTeX look, it is the same
  renderer as the figures (the 2026-11-24 figures already used `mathtext.fontset: cm`, in
  `prep_section4_assets.py`), it needs no TeX install, and it runs in CI, so a line that does
  not typeset fails a test, not a meeting. The 2026-11-24 slide equations
  (`prep_piece1_assets.py`) used matplotlib's default DejaVu math, so the new equations look
  slightly different from those.
- **Real LaTeX through the Manim Docker image** (`manimcommunity/manim:v0.19.0`). It typesets
  anything, but needs Docker running and is slow, and CI cannot run it. It stays available by
  hand for an equation mathtext cannot set (for example a multi-line `aligned` block), as a
  hand-added slide in that week's `make_deck.js`.
- **Unicode text (`Re` with a subscript run).** No image, but it is not the LaTeX look the user
  asked for.

How it is applied (rules in Report Content Rules, Report Lint and Math Lines):

- A slide line with `$…$` is rendered to a transparent PNG: words in Calibri, math in Computer
  Modern, at the line's size and colour. A line without `$` stays editable text.
- Inside `$…$` only ASCII is allowed. Computer Modern's math fonts draw some Latin-1 characters
  as other glyphs without any warning (`$45°$` comes out as "45γ"), so `°` is written `^\circ`.
- No slide text shows `_` or `^`, titles hold words rather than symbols, and the notes hold no
  `$`.
- **Tick numbers in figures are Computer Modern too** (the user's choice, 2026-12-08), so a
  number looks the same on an axis and in the slide's math. matplotlib's formatters write
  `\mathdefault{…}`, which draws in the text font (Calibri), so `save_report_figure` swaps them
  for formatters that write `\mathrm{…}`. Axis labels and other words stay in Calibri, as in the
  lab-meeting figures.

### Why a JSON plan between the repo and the vault

- **The tested side decides content.** Grammar, caps, links, number tracing, math typesetting,
  the role styles and the notes text are all decided in Python and pinned by a golden
  `deck.json`. The Node side only places boxes, which the user checks by eye anyway.
- **One source for the style.** The plan carries the role table (`ROLE_STYLE`), so the helper
  does not repeat text sizes and colours that CI could not compare with the Python side. The
  layout values both sides need (math dpi and pad, the box widths, the fade time, the
  definitions title, the font) travel in the plan's `layout` block, and the helper refuses a
  plan whose block differs from its own, so a change on one side alone fails loudly (review
  round 13).
- **Hand edits stay possible.** `deck` writes `make_deck.js` only when it is missing. It is a
  few lines that call the helper on `deck.json`, so a one-off slide (a movie, a Manim equation)
  can be added after the plan's slides, in the `extraSlides` option, without touching the
  helper. `compare_deck` reports such
  slides as extra rather than failing, and the metadata hashes the file.
- **One style, two uses.** The helper's building blocks (title bar, figure-plus-panel, footer,
  scope line) are the ones the lab-meeting scripts already copy by hand.

### Why click builds, and no byte determinism

- **Click builds (revised 2026-12-09).** The 2026-12-08 design had none, as the house style had
  none. On the preview the user asked for animation wherever it guides the viewer, so a slide
  does not show everything at once. The figure, title and scope are on screen from the start;
  the key, each panel sentence, each definition and each closing bullet fade in on its own
  click. The plan names the build order, so it is decided and tested in Python like the rest of
  the content.
- **How they are made.** pptxgenjs cannot write animations. The helper post-processes its own
  output with `jszip`, inserting one `<p:timing>` per slide that refers to shapes by their
  `objectName`. The alternative, a Python post-processor in this repo, would be CI-testable, but
  the lab-meeting scripts, which use the helper directly, would then not get builds. The
  read-back through PowerPoint (`TimeLine.MainSequence`) checks every build against the plan,
  which catches XML that PowerPoint silently drops. The 2026-12-07 python-pptx builder already
  wrote this kind of timing XML, so the pattern is known to open in PowerPoint.
- **Copied slides keep their builds.** PowerPoint keeps a slide's animations when it is pasted
  into another deck. Google Slides imports a fade entrance as a fade, but that is not checked.
- pptxgenjs stamps the build time into the package, so `report.pptx` is not byte-reproducible.
  `deck.json` is byte-deterministic. The math PNGs are hashed, with the same version caveat as
  figures (D6). The metadata records the helper's commit and lock hash, the pptxgenjs and Node
  versions and the deck's sha256.

### Where the helper is found, and what is recorded

- `deck` uses `<git -C FOLDER rev-parse --show-toplevel>/deck-style/`, or the folder given with
  `--deck-style`.
- The recorded commit is the last commit that touched that folder, plus a `dirty` flag (the
  #187 rule, limited to the folder) and the sha256 of its `package-lock.json`. `deck` refuses to
  build when `node_modules` does not match the lock, because `node_modules` is ignored and so
  invisible to `dirty`.
- `deck` builds with a dirty or uncommitted helper, so drafts and the helper can be iterated
  together. The Vault Commit Gate refuses to commit a report whose metadata records a dirty
  helper, so every committed deck names a helper commit that exists.
- Order: the helper is committed to the real vault, with the user's OK, before the first real
  report. The acceptance run (6.1) commits a copy of it in the scratch vault.

### How the helper is reviewed

It is not in PR 2's diff, so `/review-pr` would not see it. The PR 2 review rounds are given its
path and commit and review it with the rest. Its review findings block marking #257 ready, the
same as the repo code. The user's deck check then covers what code review cannot: how the slides
look.

### What checks the built deck

CI cannot run PowerPoint or Node. On the user's machine, `deck` runs the build and then a
PowerPoint COM read-back, which `compare_deck` checks against the plan (structure only: slides,
titles, links, pictures, notes, fonts, and each slide's builds: their order and that each is a
Fade). The read-back script is written for Windows
PowerShell 5.1, whose defaults would garble it: it writes UTF-8 to a file rather than to the
console code page, serialises deeply and keeps one-element lists as lists, stops on the first
error, and never closes a presentation it did not open. It exports PNGs, which the user looks at
in the deck check before the commit gate. Geometry, overflow and spacing are judged by eye.

## D3a. Fonts (revised 2026-12-08)

- **Slides: Calibri**, as in the house style. Calibri has every symbol the content rules use in
  text (it checks out for ≈, ≤, ≥, ₀, μ, ², ·, °, ×), but not `∝` or `∼`, which the notation
  rule writes in words or math. Math never reaches Calibri, because it is an image. No slide-text
  glyph check runs on Calibri: Calibri is not in CI, and the plan's text is ordinary prose.
- **Figures: Calibri for words, Computer Modern for math and tick numbers**, from
  `report_style()`, copying the lab-meeting figure settings (`prep_section4_assets.py`): the
  house palette, white background, no top or right spine, light grid.
- **The resolved font is checked, not the requested one.** matplotlib falls back to DejaVu Sans
  without a warning when a family is missing, so `lint_figure` checks the file the text actually
  resolved to.
- **Tests behave the same with and without Calibri.** It is installed on the maintainer's
  machine and absent in CI, so an autouse fixture hides it in every test, and a stand-in that is
  not matplotlib's default font (DejaVu Serif) exercises the accepting path. One test, skipped
  where Calibri is absent, checks the real font.
- **Registration.** This machine's shared matplotlib font cache lists neither the Computer Modern
  nor the STIX files, and mathtext then falls back silently to DejaVu. `report_style()`
  registers both bundled sets; STIX is the `cm` set's fallback for symbols Computer Modern
  lacks.
- **Missing glyphs fail.** matplotlib reports a missing glyph through two channels (a warning for
  text, a log record for mathtext), so `lint_figure` and the math checks capture both; a missing
  glyph would otherwise render as a box. Non-ASCII inside math is rejected before drawing,
  because some of it draws as a wrong glyph with no report at all.
- **STIX Two Text is retired.** The 2026-12-07 revision used it on slides, with STIXGeneral in
  figures. Both go, with the charmap fixture. The font stays installed on the user's machine and
  is harmless there.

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
  figures differ in exactly these. On the slide the caption is the figure's alt text and goes in
  the notes (DETAILS IF ASKED); the scope line is what the audience reads.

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
- **Runs recorded off the repo** (revised 2026-12-08). The acceptance run found that a `run`
  reference had no way to cite a run whose `run_metadata.json` exists only on the cluster share
  or on a lab machine. Such a run's metadata file is copied into the report folder under `runs/`
  and cited there by sha256, with its original location as text. A copy is the only way the
  committed report can be checked later.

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
- **The helper is vault content too.** Creating or changing `deck-style/` is a vault commit, so it
  goes through the same OK as a report. It is committed separately from any report folder.

## D8. Pacific time, half-open window

gh timestamps are UTC, and the meetings are on Pacific dates. A half-open interval of Pacific
days counts each event once. `in_window` fixes the zone instead of taking a `tz` argument:
there is one meeting zone, and a parameter would only add a way to get it wrong. `tzdata` is
declared directly; before this it was only a Windows-only transitive dependency of pandas.

The meeting day itself is outside the window, so work done on a Monday before the meeting is
reported the next week. The acceptance run hit this with runs launched on 2026-12-07. The rule
stays (it is what makes each event count once); the title-slide notes state the window, and the
slide no longer does.

## D9. CI history depth

The convention-fix pin needs the main-branch history. A blobless full clone
(`fetch-depth: 0`, `filter: blob:none`) gives the commit graph without downloading every blob.

Side effect: `tests/test_full_corpus_deck.py::test_fine_corpus_git_commit_names_a_capable_commit`
has always skipped in CI (the commit was absent from the shallow clone). It now runs, and its
`git show` of an old blob triggers one lazy fetch from the public repo. The pin test fails,
rather than skips, on a shallow clone under `GITHUB_ACTIONS`, so a future checkout regression
is visible.

## Risks / Trade-offs

- **The Node side is checked only on the user's machine.** CI pins the plan; the COM check and
  the user's preview check the drawn deck. A helper bug shows up in the preview, before any
  commit.
- **The helper lives in another repo.** A change to `deck-style/` changes every later week's
  look. The metadata records the helper commit each deck was built with, and an old week's deck
  can be rebuilt from a worktree at that commit. A wrong helper is fixed by a new `deck-style:`
  commit, never an amend; reports already committed are not touched.
- **`observed.json` is a snapshot of a tool CI cannot run.** Any change to `good/` or to the
  helper's structure makes "Plan and deck agree" fail until it is recaptured on Windows; the test
  message says how.
- **PowerPoint automation is fragile.** A dialog can block it, and Windows PowerShell 5.1's
  defaults garble output. The check script and the CLI handle these (D3, "What checks the built
  deck"), with timeouts and named messages; a leftover temporary deck that PowerPoint still holds
  is named rather than silently left.
- **Rollback of the design.** `cddb63a` is the last python-pptx version. If the plan-and-helper
  design proves unusable, reverting section 8's commits restores it.
- **Calibri is on the user's machine only.** Figures and slides cannot be built in the Docker
  images or in CI (the images do not even carry `scripts/`); `deck` and figure generation exit
  nonzero and name the font when it is missing. This matches where the deck was already built.
- **mathtext is a subset of LaTeX.** An equation it cannot set fails the plan with the mathtext
  error; the escape hatch is a hand-placed Manim image in `make_deck.js`.
- **Existing repo plotting code does not pass the lint as written.** Many labels lack a unit from
  the allowlist, some text is 8 pt, and none of it uses `report_style()`. Report figures are
  therefore written as small scripts in the report folder rather than by calling repo figure
  builders unchanged.
- **The allowlists may need new entries.** Each is a one-line change plus a test.
- **The reuse rule regenerates more figures than strictly needed.** This is accepted.
- **Symbol detection is heuristic** (2026-12-09). `math_symbols` can take a unit for a symbol
  or a symbol for a unit in a case its table does not foresee. An unknown command fails closed,
  so the remaining risk is a misread known form; it shows as a spurious missing definition (a
  lint problem the drafter resolves) or, the other way, as a symbol nobody is asked to define,
  which the deck check's questions 6 and 8 back up. New cases are added to the table.
- **Hand-written timing XML.** A PowerPoint update could treat the inserted `<p:timing>`
  differently. The read-back would show it as a `builds` problem, not a silent loss.
- **More slides per week.** Definitions slides roughly double the item count of slides. The
  presenter can skip a definitions slide in Slide Show; it is not hidden by default.
- **CI's uv is unpinned and the lock is unchecked** (#259). This change edits the dependencies,
  so each dependency commit runs `uv lock --check` locally until #259 lands.
