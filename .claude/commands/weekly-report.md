# Weekly Report

Draft the Monday subgroup report and build its PowerPoint deck: a short, figure-led summary of
the week's work for a scientific audience. The user presents the deck and pastes its Drive link
into the subgroup Google Doc. The report, the deck and everything needed to rebuild them (figure
scripts, provenance) are committed to the user's vault, one folder per meeting.

The judgment (what to say) is yours. The mechanics are tested code in
`src/mosquito_cfd/weekly_report.py` and `src/mosquito_cfd/weekly_report_deck.py`, run through
`scripts/weekly_report.py`; use them, do not reimplement them. The normative rules are in
`openspec/specs/weekly-report-command/spec.md`.

**Human gates.** You stop and wait for the user at Step 7 (review and deck check), Step 8 (vault
commit) and Step 9 (port issue). Gathering, drafting, linting and building the deck are
autonomous.

## Prerequisites

- Run from the mosquito-cfd repository root. Its HEAD must equal `origin/main` after
  `git fetch origin`, with a clean tree: reused figures are taken from that commit.
- The vault repository exists and the reports folder is inside it.
- `gh` is authenticated (`gh auth status`) for reading PRs and issues.
- Dependencies: `uv sync` (the dev group provides `python-pptx` and `tzdata`).
- The deck font, STIX Two Text, is installed once from the stipub/stixfonts release v2.13b171
  (`fonts/static_ttf`: Regular, Bold, Italic and BoldItalic). Without it `deck` stops and says so.
- PowerPoint on Windows, for the slide preview in Step 7 (optional; the preview is then skipped).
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
- **Defined.** Every error or metric is defined in the item's `**Defined:**` line: what two
  things are compared, over what, divided by what, and how the result is summarised. When two
  numbers on nearby items are different measures, the line says so.
- **Mosquito claims.** No line of an item says anything about real mosquito flight unless the
  values are mapped like-for-like through `docs/mosquito-flight-scale.md`. A claim made at a
  matched Re states that the reduced frequency k is not matched. Real-flight lines name the
  species measured; the target species is *Anopheles coluzzii*, and a value from another species
  (for example male *Culex quinquefasciatus* in Bomphrey et al. 2017) says so.
- **Notation.** τ for phase, φ₀, f*, α₀, ν*, λN for the penalty. Never φ for phase; never α for
  the penalty. The deck font has no `≈`, `≤`, `≥`, `→`, `≠`, `∝` or `∼`, and no subscript letters
  such as `ₚ`: write "about", "at most", "at least", "to", "differs from", "proportional to", and
  `Re_P`.
- **Slide length.** Each item becomes one item slide (plus one slide per figure), with Why, Result
  and Conclusion on it verbatim, one click each. Each of these labels is at most 30 words, and
  the three together at most 70. An item title is at most 12 words, a Next bullet at most 15, and
  the Also line at most 4 parts (separated by `; `) of at most 20 words each. Cutting to the caps
  never drops a qualifier the Numbers rules require: the unit or `(–)` with its normalization,
  the baseline, the configurations, grid and split, the worst case, the seed count, and the GCI
  and convergence status, each where it applies, stay in the Result. If they do not fit, split
  the item (within the 5-item limit) or drop the number; never drop the qualifier. In plain terms
  and `**Defined:**` reach only the speaker notes, so they never carry a qualifier.

**Report grammar** (checked by `lint`):

- one `## ` title line first, then at most 5 items, an optional single `**Also:**` line, and a
  `## Next` section of at most 3 `- ` bullets;
- each item is a `### <title> ([#N](url))` heading followed by `**Why:**`, `**Result:**` and
  `**Conclusion:**` lines, in that order, then optionally `**In plain terms:**` and optionally
  `**Defined:**`, in that order;
- each label is one physical line; an item may also hold lines that are a single image,
  `![caption](figures/name.png)`, and each becomes its own slide after the item;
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
- **Open and draft PRs**, by `updatedAt`: `gh pr list --state open --json number,title,url,updatedAt,isDraft`.
- **Issues** opened or closed in the window, by `createdAt` or `closedAt`:
  `gh issue list --state all --json number,title,url,createdAt,closedAt`.
- **Vault commits** in the reports-folder repository, by committer date:
  `git -C <vault root> log --since <start> --until <end> --format="%H %cI %s"`.
- **Runs**: each `run_metadata.json` linked from a PR or issue in the window, plus the paths the
  user gave in Step 0.

Every source you report becomes a `references` entry in SPEC.json (Step 6).

## Step 3: Classify PRs

```powershell
uv run python scripts/weekly_report.py classify prs.json --start <start> --end <end>
```

- Link only `included` PRs. `excluded` ones (archive, docs-only, proposal) are never linked; keep
  the list for Step 7 and SPEC.json `excluded_prs`.
- A PR whose file list reaches 100 entries makes `classify` stop: list its files with
  `gh api --paginate repos/{owner}/{repo}/pulls/<n>/files` and classify it by hand with the
  user. Never guess.

## Step 4: Figures

Figures are strongly encouraged: one per item where a picture says it faster. Each gets its own
slide.

- **Reuse first**, only a figure committed in mosquito-cfd at `origin/main` (HEAD must equal
  `origin/main`) and only when `reused_figure_is_current(repo, path, commit)` returns True: its
  content must postdate every convention fix (#126, #147, #168, #209). Otherwise regenerate it.
  Check each reused PNG visually against the rules below (units, frame phrase, normalization,
  `about the hinge`) and redraw it if it fails. Record it with `label_check: "visual"`.
- A figure from an open or draft PR is allowed only with `provisional_pr` set and a caption
  starting `Provisional (unmerged PR #N):`.
- Open convention-defect issues: read #202, #203, #207 and #208 with `gh issue view`. A reused or
  regenerated figure that one of them names is redrawn, or its caption cites that issue.
- **Generate** each new figure with its own script in the report folder's `scripts/`, reading
  committed data. Build the figure inside `with report_style():` (STIX text and mathtext, to
  match the deck) and save it only through `save_report_figure(fig, path, caption)`, which runs
  `lint_figure` and refuses a figure that breaks the standard:
  - every axis label ends with a unit from `REPORT_UNITS`, e.g. `(wingbeats)`, `(chords)`,
    `(deg)`, `(m/s)`, `(mm$^4$)`, or `(–)` for coefficients and ratios only;
  - time axes are scaled: `(wingbeats)` for t·f*, t/T, or τ, never `Time (–)`;
  - every force or moment label, colorbar label and legend entry has a frame phrase (`lab-frame`,
    `wing-frame` or `body-frame`); "on wing" names a sign, not a frame;
  - a coefficient's caption says `normalized by F_ref` (forces) or `normalized by M_ref`
    (moments), and a moment's caption says `about the hinge`;
  - every text is drawn in STIXGeneral and no glyph is missing: write φ₀ as `$\phi_0$`, since
    STIXGeneral has no `₀`;
  - a legend for two or more series; a title; at most 6.5 in wide; all text at least 9 pt; a
    one-line caption of at most 200 characters.
- If a generated figure seems worth keeping in mosquito-cfd, note it for Step 9.

## Step 5: Draft the report

Write `report.md` in the report folder, following the Content rules and the report grammar. At
most 5 items: merge related work, and put minor items on the single `**Also:**` line. End with
`## Next` (at most 3 bullets). Image lines use the paths in `figures/`. Add a `**Defined:**` line
to every item that quotes an error or metric, and keep each item within the slide-length caps
without dropping a qualifier.

## Step 6: Lint, deck and metadata

Write SPEC.json next to the report folder (not inside it), holding `report_date`, `references`
(`kind`, `item_title` = the exact `###` text, `ref`, `url`, `sources`), `excluded_prs` and
`figures` (as in `openspec/specs/weekly-report-command/spec.md`). Then, in this order:

```powershell
uv run python scripts/weekly_report.py lint "<folder>" "<spec.json>"
uv run python scripts/weekly_report.py deck "<folder>" "<spec.json>"
uv run python scripts/weekly_report.py metadata "<folder>" "<spec.json>"
```

Fix every `lint` problem and rerun until it prints `{"problems": []}`. `deck` lints again, checks
every slide character against STIX Two Text, and writes `report.pptx`; it prints the deck's path
and `file:///` link. Write `metadata.json` last; a failing step leaves no partial file.

## Step 7: Review gate

Show the user the report text, each figure with its caption, the window, and the excluded-PR list
with reasons. Then check the deck before anything is committed:

1. Preview, on Windows with PowerPoint: open the deck through PowerPoint COM
   (`Presentations.Open(path, $true, $false, $false)`; a repair prompt or a failure to open is a
   problem). On every slide, check that `Slides(i).TimeLine.MainSequence.Count` equals its bullet
   count and that each effect j has `Timing.TriggerType` 1 (on click) and `Paragraph` j. Export
   each slide with `Slides(i).Export(png, "PNG", 1920, 1080)` into a scratch folder, never the
   report folder, and look at every image for text overflow, overlap and unreadable figures. Fix
   any problem in `report.md` or the figure, and rerun Step 6. Without PowerPoint, tell the user
   the preview was skipped.
2. Print the absolute path of `report.pptx` and its `file:///` link (the `deck` and `uri` that
   `deck` printed; spaces are percent-encoded). Ask the user to open it, run Slide Show from the
   first slide, and confirm that each bullet appears on its own click, every slide has speaker
   notes, every figure is readable on its own slide, and the text shows in STIX Two Text, not a
   substitute font.

Record the user's answer in your summary. If the check fails, revise and rerun Step 6. Do not go
to Step 8 until the user has confirmed the deck check and approves the report.

## Step 8: Vault commit gate

Commit only after the user's explicit OK on the shown report and deck, after the deck check.
Use absolute paths, each a separate quoted argument, in this order:

1. `git -C "<reports_dir>" rev-parse --show-toplevel` gives `<root>`; if it fails, stop and report, committing nothing. Run every later command as `git -C "<root>"`.
2. `git diff --cached --quiet`: if it fails, the user has staged work; stop and report it, and leave it staged.
3. `git branch --show-current`: stop on a detached HEAD; a branch other than `main` needs the user's OK for that branch.
4. Before any `git add`, compare `git rev-parse HEAD` with `repos.vault.commit` in `metadata.json`. If they differ, rerun `metadata` with the same SPEC.json and tell the user "metadata refreshed, HEAD was <old>". Only `metadata.json` changes after the OK; if the rerun fails, stop. If the rerun's `window` differs from the window in the `metadata.json` it replaced, stop and commit nothing: the deck shows the old window, so it must be rebuilt and checked again.
5. `git add -- "<folder>"`. If the add fails, unstage with `git rm -r --cached --quiet -- "<folder>"`, report, and stop. Build the expected set relative to `<root>` (prefix from `git -C "<reports_dir>" rev-parse --show-prefix`, then `<date>/`, then `report.md`, `report.pptx`, `metadata.json`, every `figures[].file`, and every `figures[].script` present). Check `git diff --cached --name-only -z` lists exactly that set (drop the trailing empty field); on any difference, unstage the folder the same way, report the difference (name a missing file "ignored by the vault .gitignore" when `git check-ignore` matches it), and stop.
6. `git commit -m "weekly-report: <date>" -- "<folder>"`. If it fails, unstage the folder the same way (report a failure of that unstage, but do not treat it as a new stop), report, and stop.
7. Check `git show -z --name-only --format= HEAD` lists exactly the expected set. On any difference, do not reset or amend automatically: print the commit SHA and offer an undo, which runs only after the user's explicit OK. First check `git rev-parse HEAD` still equals the printed SHA (stop if not), then `git reset --soft HEAD~1` (or `git update-ref -d HEAD` when the commit has no parent), then `git rm -r --cached --quiet -- "<folder>"` so the report is a draft again; report a failure of that last unstage.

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
