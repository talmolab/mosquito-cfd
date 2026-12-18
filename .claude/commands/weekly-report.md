# Weekly Report

Draft the Monday subgroup report and build its PowerPoint deck: a short, figure-led summary of
the week's work for a scientific audience. The user presents the deck and pastes its Drive link
into the subgroup Google Doc. The report, the deck and everything needed to rebuild them (the
slide plan, figure scripts, provenance) are committed to the user's vault, one folder per meeting.

The judgment (what to say) is yours. The mechanics are tested code in
`src/mosquito_cfd/weekly_report.py` and `src/mosquito_cfd/weekly_report_deck.py`, run through
`scripts/weekly_report.py`, and the vault's house-style helper draws the slides; use them, do not
reimplement them. The normative rules are in `openspec/specs/weekly-report-command/spec.md`.

**Human gates.** You stop and wait for the user at Step 7 (review and deck check), Step 8 (vault
commit) and Step 9 (port issue). Gathering, drafting, linting and building the deck are
autonomous.

## Prerequisites

- Run from the mosquito-cfd repository root. Its HEAD must equal `origin/main` after
  `git fetch origin`, with a clean tree: reused figures are taken from that commit.
- The vault repository exists and the reports folder is inside it.
- `gh` is authenticated (`gh auth status`) for reading PRs and issues.
- Dependencies: `uv sync` (the dev group provides `tzdata`).
- Calibri is installed (it ships with Office on Windows). Slide text and figure text are set in
  Calibri, and math in Computer Modern from matplotlib's bundled fonts. Without Calibri, `deck`
  and `save_report_figure` stop and say so.
- Node 22 (`node` on `PATH`) and PowerPoint on Windows are both required: `deck` draws the slides
  with Node and checks them against the plan through PowerPoint. Without either, `deck` stops.
- The house-style helper is the vault folder `deck-style/` (`<vault root>/deck-style`, or the
  folder given with `deck --deck-style`). Run `npm ci --ignore-scripts` in it once, and again
  whenever its `package-lock.json` changes; `deck` refuses a `node_modules` that does not match
  the lock file.
- Paths contain spaces: pass each one as a separate quoted argument. In this repo's shell setup,
  prefer PowerShell for commands with Windows paths.
- CLI: `uv run python scripts/weekly_report.py <subcommand> ...`. Every subcommand prints JSON;
  an error is one line on stderr and a nonzero exit. Show the user any error verbatim.

## Content rules

You are drafting a report for CFD scientists. Follow every rule below.

- **Audience.** CFD-literate scientists outside this sub-project. Each item reads aloud in about
  20 seconds. Lead with what changed in the physics or the model, not the PR mechanics.
- **Names.** Define every acronym on first use. Use no internal code names (E1, T3c, arm A,
  s55_f115_p30) unless defined inline. Name configurations by φ₀/f*/α₀, and by ν* when it varies.
- **Numbers.** For every metric or measured quantity:
  - give its unit, or `(–)` with its normalization, and the baseline it is compared with;
  - take it from a linked PR, an issue, or a file in the item's `sources`; never recompute it in
    prose;
  - say what it holds for: configurations, grid, and training or held-out split;
  - for a claim over several configurations, give the worst case next to the mean (a min–max
    range from the source counts);
  - for a surrogate metric (R², RMSE, skill), give its baseline and seed count: write `N seeds`
    (or `N-seed`) when N ≥ 5, and the real n in parentheses, `(n seed)` or `(n seeds)`, when
    n < 5;
  - state a CFD difference next to that quantity's grid uncertainty (GCI) and its convergence
    status; if there is no GCI, write "grid uncertainty unknown"; a difference smaller than the
    uncertainty is not called an effect;
  - quote the realized dt from run metadata, never `ns.fixed_dt` (a ceiling).
- **In plain terms.** Required for every metric or term the audience may not know. It says what
  value would flip the conclusion. It never claims more, or more widely, than the Conclusion.
- **Mosquito claims.** No line of an item, no figure and no caption says anything about real
  mosquito flight unless the values are mapped like-for-like through
  `docs/mosquito-flight-scale.md`. A claim made at a matched Re states that the reduced frequency
  k is not matched. Real-flight lines name the species measured; the target species is
  *Anopheles coluzzii*, and a value from another species (for example male *Culex
  quinquefasciatus* in Bomphrey et al. 2017) says so.
- **Notation.** τ for phase, φ₀, f*, α₀, ν*, λN for the penalty. Never φ for phase; never α for
  the penalty. On a slide these are math (`$\phi_0$`, `$f^*$`); in the notes they are text.
  Calibri has no `∝` or `∼`: write "proportional to" and "about", or put them in math.
- **Math on slides.** Every variable, subscript or equation on a slide is written in `$…$` (for
  example `$\mathrm{Re}_P = 118.6$`), and a number that belongs to a symbol goes inside the math
  with it. Inside `$…$` only ASCII is allowed: write `^\circ` for °, `\pm` for ±, `^2` for ²,
  `\mu` for μ, `\times` for ×, `\approx` for ≈, `\leq` for ≤, `-` for −, and `\phi`, `\nu`,
  `\alpha` and so on for Greek letters. Keep an en-dash range outside the math
  (`$\mathrm{Re}_P$ 42.6–90.5`), because `-` inside math is a minus sign. An item whose key or
  panel holds a number needs a scope line. A slide line never shows `_` or `^` as text. Titles
  use words, not symbols ("Reynolds number"), and hold no `$`. A line with math holds no link;
  put links in the title's link group. The notes labels (Why, Result, Conclusion, In plain
  terms, Defined) hold no `$` and write symbols as text, for example `Re_P`.
- **Every symbol is defined.** Every symbol on a slide is defined in the item's `**Terms:**`
  line, which becomes the item's definitions slide, shown just before the item slide. Each entry
  is the symbol in `$…$` followed by its meaning in words, with its unit where it has one
  (`$\phi_0$ stroke half-amplitude, quoted in degrees`), or a term and its meaning
  (`slip wall: the flow slides along the wall but not through it`). A symbol used inside a
  meaning is defined too. An equation goes on the definitions slide (`**Equation:**`), never on
  the item slide. A symbol used on several items is defined on each item's definitions slide, so
  a pair of slides can be copied into a lab-meeting deck on its own. A symbol is never written as
  plain text on a slide line: no Greek letter and no Unicode subscript or superscript outside
  `$…$`. Labels inside a figure are checked by Figure Lint and by eye at the deck check.
- **Item slide and definitions slide.** The item slide shows the claim title, its PR links, the
  figure, the key line, up to 2 panel sentences, and the scope line. The definitions slide shows
  the equation, if any, and the Terms entries. Everything else (Why, Result, Conclusion, In plain
  terms, Defined) goes in the notes. Every item has a figure (Step 4). An item may go without one
  only through a SPEC `no_figure` entry giving the reason, which the review gate lists.
- **Panel sentences.** Each panel part is one full sentence that a CFD scientist outside this
  project can follow without the notes: it says what was measured, what it is compared with, and
  what that means. No shorthand. Not "half-amplitude about 19.5°, below our φ₀ grid", but the two
  sentences "Bomphrey et al. 2017 measured a 39° peak-to-peak stroke in male *Culex
  quinquefasciatus*." and "Halved, that is a half-amplitude of 19.5°, below our smallest stroke
  half-amplitude, `$\phi_0 = 35^\circ$`.", with φ₀ defined in Terms. φ₀ names our configuration
  parameter only, never a measured value from another species.
- **Items and Also.** A PR that reports a result (a measured number, or a figure of data) is an
  item, not an Also part. The Also line is for tooling, provenance, refactors and process. With
  more than 5 result PRs, merge related ones into one item, or ask the user which go to Also.
- **Click builds.** The slides reveal their lines one click at a time, in reading order. You do
  not write builds; the slide plan sets them.
- **Slide length.** The claim title is at most 12 words, the key line at most 10, each panel part
  6 to 20 words, each Terms entry at most 14 words (at most 8 entries, one line each), the scope
  line at most 15, and a Next bullet at most 15. The Also line has at most 4 parts, separated by
  `; `, of at most 20 words each. Why, Result and Conclusion are each at most 30 words, and the
  three together at most 70, so each item is said in about 20 seconds.
- **Numbers on the slide.** Every number in the key, panel and scope lines also appears, with the
  same sign, digits and exponent, in the Result or the Conclusion, where the Numbers rules bind
  it. The slide is copied into lab-meeting decks without its notes, so the scope line says what
  the slide's numbers hold for: the configurations, the grid and the split, and, where they
  apply, the seed count (`N seeds`), the baseline, and the GCI or "grid uncertainty unknown". A
  slide line about real flight names the species. Cutting to the caps never drops a qualifier
  the Numbers rules require: the unit or `(–)` with its normalization, the baseline, the
  configurations, grid and split, the worst case, the seed count, and the GCI and convergence
  status, each where it applies, stay in the Result. If they do not fit, split the item (within
  the 5-item limit) or drop the number; never drop the qualifier.
- **Defined.** Every error or metric is defined in the item's `**Defined:**` line: what two
  things are compared, over what, divided by what, and how the result is summarised. When two
  numbers on nearby items are different measures, the line says so.

**Report grammar** (checked by `lint`):

- one `## ` title line first, then at most 5 items, an optional single `**Also:**` line, and a
  `## Next` section of at most 3 `- ` bullets;
- each item is a `### <claim> ([#N](url), [#M](url))` heading: the claim, then a link group of
  one or more links separated by `, `;
- within an item, the slide labels come first, in this order: `**Key:**` (required),
  `**Panel:**` (up to 2 sentences, separated by `; `), `**Scope:**`, `**Equation:**`,
  `**Terms:**` (entries separated by `; `). `**Terms:**` is required when any slide label holds
  math, and `**Equation:**` requires it. Then the notes labels: `**Why:**`, `**Result:**` and
  `**Conclusion:**` (required), then `**In plain terms:**` and `**Defined:**` (optional);
- each label is one physical line; an item also holds at most one image line,
  `![caption](figures/name.png)`, which becomes the item slide's figure;
- link every URL: `[text](url)` or `<url>`; never write a bare URL, raw HTML or `<` directly
  before a letter (write `k < n`).

Worked example (from PR #231):

```markdown
### The mosquito lies beyond our corpus in Reynolds number and k ([#231](https://github.com/talmolab/mosquito-cfd/pull/231))

**Key:** *A. coluzzii* $\mathrm{Re}_P = 118.6$, $k = 0.988$

**Panel:** Our 27 corpus configurations span $\mathrm{Re}_P$ 42.6–90.5 and $k$ 0.383–0.602; Lowering $\nu^*$ can match $\mathrm{Re}_P$, but only a smaller stroke raises $k$

**Scope:** 27 configurations at $\nu^* = 0.115$; from kinematics, no CFD

**Equation:** $k = \pi \bar{c} / (2 \Phi r_2)$

**Terms:** $\mathrm{Re}_{P}$ peak stroke speed at mid-span times maximum chord, over kinematic viscosity; $k$ reduced frequency; $\bar{c}$ mean chord; $\Phi$ total stroke angle, peak to peak, equal to $2\phi_0$ in radians; $r_2$ radius of gyration of the wing; $\phi_0$ stroke half-amplitude, quoted in degrees; $\nu^*$ nondimensional kinematic viscosity of the corpus runs

**Why:** Where our training runs sit relative to real *Anopheles coluzzii* flight.

**Result:** Re_P and k (–): mosquito 118.6 and 0.988; our 27 corpus configurations at ν* 0.115 span 42.6–90.5 and 0.383–0.602; values from kinematics, no CFD.

**Conclusion:** The mosquito is 1.31–2.79× higher in Re_P and 1.64–2.58× higher in k; lowering ν* can match Re, but only a smaller stroke raises k.

**In plain terms:** Re weighs inertia against viscosity and k measures how unsteady each stroke is; the corpus would count as mosquito-like only if both ratios were near 1.

**Defined:** Re_P (Definition P) is the peak stroke speed at mid-span times the maximum chord, over ν; k (Definition L) is π c̄ / (2Φ r₂); both come from docs/mosquito-flight-scale.md; Re_P differs from the mean-speed Re_L (mosquito 70.7); each ratio is mosquito over corpus.
```

## Step 0: Confirm the meeting date and unrecorded runs

1. Confirm the meeting date (normally the coming Monday) with the user, as `YYYY-MM-DD`.
2. Ask: "Any cluster or GPU runs this week not recorded in a PR or issue? Give the run_metadata.json paths."
3. Check the Prerequisites: `git fetch origin`, then confirm `git rev-parse HEAD` equals
   `git rev-parse origin/main` and `git status --porcelain` is empty. If not, tell the user
   before going on; reused figures are then not allowed (Step 4).

## Step 1: Window and folder

Create the report folder and get the window. The maintainer's reports folder is the default:

```powershell
uv run python scripts/weekly_report.py init --reports-dir "C:\vaults\physics surrogate models\weekly-reports" --date 2026-12-14
```

- `init` creates `figures/`, `scripts/` and `deck/`, and writes `.gitattributes` (`* -text`) so
  the vault stores every file's bytes as written.
- The window runs from the last committed report (or 7 days back) to the meeting day, in Pacific
  days. Tell the user the window and its `start_source`.
- If `init` refuses because the folder is tracked, stop: a committed report is never redone.
- If it refuses because a draft exists, ask the user whether to clear it, and only then rerun
  with `--overwrite-draft`. Show the user any `kept` files it lists.

## Step 2: Collect

Collect only these sources, keeping each item that `in_window` places in the window (the CLI
`classify --start --end` does this for merged PRs; apply the same rule to the rest):

- **Merged PRs**, by `mergedAt`: `gh pr list --state merged --limit 200 --search "merged:>=<start>" --json number,title,url,mergedAt,files > prs.json`
  (write it to a scratch location, not the report folder); check the count is below the limit.
- **Open and draft PRs**, by `updatedAt`: `gh pr list --state open --limit 1000 --json number,title,url,updatedAt,isDraft`.
- **Issues** opened or closed in the window, by `createdAt` or `closedAt`:
  `gh issue list --state all --limit 1000 --json number,title,url,createdAt,closedAt`.

`gh` returns only 30 items without `--limit`; check each count is below its limit, and if one
reaches it, raise the limit and collect again.
- **Vault commits** in the reports-folder repository, by committer date:
  `git -C <vault root> log --since <start> --until <end> --format="%H %cI %s"`.
- **Runs**: each `run_metadata.json` linked from a PR or issue in the window, plus the paths the
  user gave in Step 0. A file in neither repo (for example on the cluster share or a lab
  machine) is copied into the report folder as `runs/<name>.json` and cited from there as a
  `run-copy` source (Step 6).

Every source you report becomes a `references` entry in SPEC.json (Step 6).

## Step 3: Classify PRs

```powershell
uv run python scripts/weekly_report.py classify prs.json --start <start> --end <end>
```

- Link only `included` PRs. `excluded` ones (archive, docs-only, proposal) are never linked; keep
  the list for Step 7 and SPEC.json `excluded_prs`.
- A PR whose file list reaches 100 entries makes `classify` stop: list its files with
  `gh api --paginate repos/{owner}/{repo}/pulls/<n>/files` and classify it by hand with the
  user. Never guess. Keep these lists with `prs.json`: together they are this step's file list,
  which Step 4 searches for figures.

## Step 4: Figures

Every item has a figure, on its item slide. Look for it in this order:

1. an image the item's own PRs added or changed, from Step 3's file list (already fetched and
   paginated; not `gh pr view --json files`, which stops at 100 files);
2. a figure committed in mosquito-cfd at `origin/main` that the item's sources name;
3. only then, a figure generated from data in hand.

An item may go without a figure only through a SPEC `no_figure` entry (`item_title` and a
`reason`); Step 7 lists every such reason for the user.

- **Reuse**, from 1 or 2, only a figure committed in mosquito-cfd at `origin/main` (HEAD must
  equal `origin/main`) and only when `reused_figure_is_current(repo, path, commit)` returns True:
  its content must postdate every convention fix (#126, #147, #168, #209). Otherwise regenerate
  it. Check each reused PNG visually against the rules below (units, frame phrase,
  normalization, `about the hinge`, no `_` or `^` shown as text) and redraw it if it fails.
  Record it with `label_check: "visual"`. The provisional-PR rule and the mosquito-claims rule
  apply to a reused figure and its caption as to a generated one.
- A figure from an open or draft PR is allowed only with `provisional_pr` set and a caption
  starting `Provisional (unmerged PR #N):`.
- Open convention-defect issues: read #202, #203, #207 and #208 with `gh issue view`. A reused or
  regenerated figure that one of them names is redrawn, or its caption cites that issue.
- **Generate** each new figure with its own script in the report folder's `scripts/`, reading
  committed data. Build the figure inside `with report_style():` (text in Calibri, math and tick
  numbers in Computer Modern, to match the deck) and save it only through
  `save_report_figure(fig, path, caption)`. It first calls `apply_report_ticks(fig)`, which sets
  tick numbers in Computer Modern, then runs `lint_figure` and refuses a figure that breaks the
  standard:
  - every axis label ends with a unit from `REPORT_UNITS`, e.g. `(wingbeats)`, `(chords)`,
    `(deg)`, `(m/s)`, `(mm$^4$)`, or `(–)` for coefficients and ratios only;
  - time axes are scaled: `(wingbeats)` for t·f*, t/T, or τ, never `Time (–)`;
  - every force or moment label, colorbar label and legend entry has a frame phrase (`lab-frame`,
    `wing-frame` or `body-frame`); "on wing" names a sign, not a frame;
  - a coefficient's caption says `normalized by F_ref` (forces) or `normalized by M_ref`
    (moments), and a moment's caption says `about the hinge`;
  - every text resolves to Calibri and no glyph is missing; a symbol is math, never `_` or `^`
    shown as text (`$C_L$`, `mm$^4$`), and math holds only ASCII: write φ₀ as `$\phi_0$` and 45°
    as `$45^\circ$`;
  - tick numbers come from the standard formatters (a `FuncFormatter` fails the tick rule);
  - a legend for two or more series; a title; at most 6.5 in wide; all text at least 9 pt; a
    one-line caption of at most 200 characters.
- Every symbol in a figure's labels is either defined in the item's `**Terms:**` line or
  explained in the caption.
- If a generated figure seems worth keeping in mosquito-cfd, note it for Step 9.

## Step 5: Draft the report

Write `report.md` in the report folder, following the Content rules and the report grammar:

- At most 5 items. Each PR that reports a result is an item; with more than 5 result PRs, merge
  related ones or ask the user which go to Also. Tooling, provenance, refactors and process go
  on the single `**Also:**` line. End with `## Next` (at most 3 bullets).
- Each item: the claim title and its link group; `**Key:**`; up to 2 `**Panel:**` sentences;
  `**Scope:**` when the key or panel holds a number; `**Equation:**` if any; `**Terms:**` for
  every symbol on its slides; then `**Why:**`, `**Result:**`, `**Conclusion:**`, and
  `**In plain terms:**` and `**Defined:**` where the Content rules require them.
- Put every variable, subscript and equation on a slide line in `$…$`, in ASCII; keep links in
  the title's link group, never on a math line.
- One image line per item, using a path in `figures/`, or a `no_figure` entry in SPEC.
- Keep each item within the slide-length caps without dropping a qualifier.

## Step 6: Lint, deck and metadata

Write SPEC.json next to the report folder (not inside it), holding `report_date`, `references`
(`kind`, `item_title` = the exact `###` text, `ref`, `url`, `sources`, a run copy cited as
`{"repo": "run-copy", "path": "runs/<name>.json", "sha256": ..., "location": ...}`),
`excluded_prs`, `figures` and, when an item has no figure, `no_figure` (as in
`openspec/specs/weekly-report-command/spec.md`). Then, in this order:

```powershell
uv run python scripts/weekly_report.py lint "<folder>" "<spec.json>"
uv run python scripts/weekly_report.py deck "<folder>" "<spec.json>" --preview "<scratch preview folder>"
uv run python scripts/weekly_report.py metadata "<folder>" "<spec.json>"
```

Fix every `lint` problem and rerun until it prints `{"problems": []}`. `deck` lints again, writes
the slide plan `deck.json` and its math images in `deck/`, writes `make_deck.js` if it is
missing (never overwriting a hand-edited one), draws the deck with the vault helper, checks it
against the plan through PowerPoint, exports every slide to the preview folder (outside the
report folder; a new temporary folder when `--preview` is left out), and only then writes
`report.pptx` and the build stamp `build.json` (the hashes of what it built, with the tool
versions and helper state it used). It prints the deck's path, its `file:///` link, the preview
folder and any `extra_slides` added by hand in `make_deck.js`. Pass the same `--deck-style` to
`deck` and `metadata` when the helper is not `<vault root>/deck-style`. Write `metadata.json`
last; a failing step leaves no partial file. `metadata` refuses when anything `deck` built has
changed since, or the helper has: run `deck` again (and repeat Step 7) rather than editing
`build.json`.

## Step 7: Review gate

Show the user the report text, each figure with its caption, the window, and the excluded-PR list
with reasons. Then check the deck before anything is committed:

1. Look at the preview. `deck` has already compared the deck with the plan and exported every
   slide (`slide-<n>.png`) into a scratch folder, never the report folder. Look at every image
   for text overflow, overlap, crowding, a line set as `_` or `^` text, and an unreadable
   figure. Fix any problem in `report.md`, the figure, or (for a one-off slide) the `extraSlides` option in `make_deck.js`,
   and rerun Step 6. A problem in the helper's layout is a helper change: tell the user, and make
   it only as the helper's own commit (Step 8).
2. Print the absolute path of `report.pptx`, its `file:///` link (the `deck` and `uri` that
   `deck` printed; spaces are percent-encoded) and the preview folder. Ask the user to open the
   deck, run Slide Show from slide 1 (F5), and answer each question with yes, or with the numbers
   of the slides that fail:
   1. Is every line readable, with room between lines?
   2. Do variables and equations look like LaTeX, with no underscores?
   3. Click each PR link: does it open the PR?
   4. Does every slide have speaker notes?
   5. Does each click add one line, in reading order, and is any slide still crowded?
   6. Can someone outside the project read each panel sentence and each definition without the
      notes?
   7. Paste one definitions slide and its item slide into a lab-meeting deck: do the title, rule,
      footer, fonts and clicks match without edits?
   8. Is every symbol in a figure's labels either defined on the definitions slide or explained
      in the caption?
3. List every SPEC `no_figure` entry with its reason, and ask whether each item really has
   nothing to show.
4. Say what this check is not: numbers, sources and links are checked by the lint and by
   `deck`'s comparison with the plan, so the user is not asked to review content here.

Record the user's answers in your summary. If the check fails, revise and rerun Step 6. Do not go
to Step 8 until the user has confirmed the deck check and approves the report.

## Step 8: Vault commit gate

Commit only after the user's explicit OK on the shown report and deck, after the deck check.
Use absolute paths, each a separate quoted argument, in this order:

1. `git -C "<reports_dir>" rev-parse --show-toplevel` gives `<root>`; if it fails, stop and report, committing nothing. Run every later command as `git -C "<root>"`.
2. `git diff --cached --quiet`: if it fails, the user has staged work; stop and report it, and leave it staged.
3. `git branch --show-current`: stop on a detached HEAD; a branch other than `main` needs the user's OK for that branch.
4. Before any `git add`, compare `git rev-parse HEAD` with `repos.vault.commit` in `metadata.json`. If they differ, rerun `metadata` with the same SPEC.json and tell the user "metadata refreshed, HEAD was <old>". Only `metadata.json` changes after the OK: `report.md`, `report.pptx`, the plan, the math images and the figures never do. If the rerun fails, stop. If the rerun's `window` differs from the window in the `metadata.json` it replaced, stop and commit nothing: the deck's notes show the old window, so it must be rebuilt and checked again.
5. Check the helper, whether or not `metadata` was rerun: compute its state afresh with `uv run python -c "import json, sys; from mosquito_cfd.weekly_report import deck_style_state; print(json.dumps(deck_style_state(sys.argv[1])))" "<helper folder>"` and compare it with `deck_style` in `metadata.json`. If it is dirty, has a null `commit`, or differs from the recorded state, stop and commit nothing: offer the helper's own commit (below), then rebuild the deck and check it again (Steps 6 and 7).
6. `git add -- "<folder>"`. If the add fails, unstage with `git rm -r --cached --quiet -- "<folder>"`, report, and stop. Build the expected set relative to `<root>` (prefix from `git -C "<reports_dir>" rev-parse --show-prefix`, then `<date>/`, then `report.md`, `deck.json`, `make_deck.js`, `report.pptx`, `build.json`, `.gitattributes`, `metadata.json`, every plan `image` in `deck/`, every `figures[].file`, every `figures[].script` present, and every `run-copy` source `path`). Check `git diff --cached --name-only -z` lists exactly that set (drop the trailing empty field); on any difference, unstage the folder the same way, report the difference (name a missing file "ignored by the vault .gitignore" when `git check-ignore` matches it), and stop.
7. `git commit -m "weekly-report: <date>" -- "<folder>"`. If it fails, unstage the folder the same way (report a failure of that unstage, but do not treat it as a new stop), report, and stop.
8. Check `git show -z --name-only --format= HEAD` lists exactly the expected set. On any difference, do not reset or amend automatically: print the commit SHA and offer an undo, which runs only after the user's explicit OK. First check `git rev-parse HEAD` still equals the printed SHA (stop if not), then `git reset --soft HEAD~1` (or `git update-ref -d HEAD` when the commit has no parent), then `git rm -r --cached --quiet -- "<folder>"` so the report is a draft again; report a failure of that last unstage.

**The helper's own commit.** Show the user the helper's diff and commit it only once they approve it, as its own commit, never together with a report folder. Run steps 1 to 3, then `git add -- "<helper folder>"`, check that `git diff --cached --name-only -z` lists only paths inside the helper folder and no `node_modules/` path, and run `git commit -m "deck-style: <one-line summary>" -- "<helper folder>"`. On any failure, unstage with `git restore --staged -- "<helper folder>"` (or `git rm -r --cached --quiet -- "<helper folder>"` when HEAD is unborn), report, and stop.

Never `git add -A`, `git push`, `--amend` or `--no-verify`.
When the user rejects the report or asks for revisions, leave the draft untracked; do not delete
it.

## Step 9: Port-issue gate

For a generated figure worth keeping in mosquito-cfd, draft a GitHub issue and show it. The body
names the vault script path, the `metadata.json` path and the figure, says the port follows the
usual `/new-feature` TDD workflow, and refers to related issues with `advances #N`, never a
closing keyword. File it with `gh issue create` only after the user's explicit OK.

Never write to Google Docs or Google Drive. After the commit, tell the user to drag `report.pptx`
into their Drive talk folder (`presentations/<YYYYMMDD>_eberrigan_weekly_report`) and paste the
deck's link into the subgroup Google Doc.
