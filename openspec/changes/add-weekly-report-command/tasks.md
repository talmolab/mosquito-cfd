# Tasks: add-weekly-report-command

## How to work

- **PRs.**
  - PR 1 is this proposal only. Title: "Propose a /weekly-report command, PR 1 of 2".
  - PR 2 is the implementation, on branch `add-weekly-report-command-impl`. Title: "PR 2 of 2".
  - An archive PR follows. All references use `advances #N`.
- **Test first.** For each task, write the tests, run them, and watch them fail for the stated
  reason. Record the command and the failure in the PR 2 description. Then implement.
- **Green commits.** Each pushed commit has its tests together with their implementation, so CI
  is green on every commit. No `xfail` marker is used anywhere in this change.
- **Error tests.** Each one asserts the message with
  `pytest.raises(..., match=re.escape(<named thing>))`.
- **Mutation.** After each module task, mutate the guard:
  - delete or invert each rule;
  - flip `<` and `<=`;
  - drop the prefix, `.md`, tracked-metadata, 100-file and `pHYs` checks;
  - delete a `CONVENTION_FIXES` entry;
  - swap `--find-object` for a path-based `--diff-filter=AM` lookup, which the rename and revert
    tests must kill;
  - treat a failed git listing call as an empty listing;
  - shift each lint limit by one.

  Confirm each mutant is killed, close any survivors, and record the killed and surviving list
  in the PR 2 description. Run with `PYTHONDONTWRITEBYTECODE=1`, restore from saved bytes, and
  never run concurrently with another test run.
- **Figures.** Use `matplotlib.use("Agg")` and a fixture that closes figures.
- **Isolation.** No test calls `gh`, the network or the real vault.
  - Temporary git repos use one shared helper. Move `tests/test_git_dirty.py::_make_repo` into
    the existing `tests/_git_fakes.py`, import it back, and update that module's docstring. The
    helper sets:
    - `_isolate_env`;
    - `init -b main --object-format=sha1`;
    - `commit.gpgsign=false`, `core.hooksPath=` and `core.autocrlf=false`.
  - Non-repo tests set `GIT_CEILING_DIRECTORIES` to `tmp_path` with `monkeypatch.setenv`. The
    directory passed to the code under test is always a strict subdirectory of `tmp_path`. This
    includes "Override directory" and the T 5.1 outside-a-repo test.
  - The helper gains two options:
    - **no initial commit**, for unborn-HEAD tests;
    - **a `reports_dir` subdirectory** (for example `notes/weekly-reports`). The window and
      folder tests are parametrized over the repo root and this subdirectory.
- **Spec changes during implementation.** Any change goes into PR 2's copy of the spec delta,
  because PR 1 is merged by then.

## 1. Dependencies and repo settings

Commit 1: `build(deps): add markdown and tzdata to the dev group`.

- [x] 1.1 Run `uv self update`, or match CI's uv version, and record the version. (Kept uv
  0.8.11: the lock diff was exactly the expected one. CI's uv is not pinned, so "CI's uv
  version" is the latest; tracked in #259.)
- [x] 1.2 Run `uv add --group dev "markdown>=3.7" tzdata`, without `--upgrade`. Check the lock
  diff:
  - it adds the `markdown` package;
  - it adds dev-group entries for both `markdown` and `tzdata`;
  - `tzdata` stays at the version already locked (2025.3).

  Check that `uv lock --check` passes. Check the
  installed version with `uv run python -c "import markdown; print(markdown.__version__)"`.
  Record both in the PR 2 description.
  (Superseded by 7.2: `markdown` is removed again. `tzdata` stays.)
- [x] 1.3 Add `*.html text eol=lf` to `.gitattributes`. (Superseded by 7.2: the line is removed
  with the golden HTML.)
- [x] 1.4 Add `fetch-depth: 0` and `filter: blob:none` to the `test` job's checkout in
  `.github/workflows/ci.yml`. Update the docstring of
  `test_fine_corpus_git_commit_names_a_capable_commit`, which cites CI's shallow checkout as
  its skip reason.

## 2. Window and PR filter

Commit 2: `feat(weekly-report): window and PR classification`.

- [x] 2.1 `report_window` and `ReportWindow`. Write one test per Report Window scenario, using
  the temporary-repo helper. The invalid-folder list is parametrized.
- [x] 2.2 `in_window`. Write one test per Window Membership scenario. Add a `tzdata` test: in a
  subprocess, call `zoneinfo.reset_tzpath(to=[])`, then load
  `ZoneInfo("America/Los_Angeles")`. This proves the declared `tzdata` package is enough on every
  platform.
- [x] 2.3 Capture `tests/fixtures/weekly_report/merged_prs.json` once, from
  `gh pr view <n> --json number,title,url,mergedAt,files` for PRs #229–#251. Hand-write the
  expected verdict on each row. Then write one test per PR Classification scenario, including
  the 99-file and 100-file boundaries.

## 3. Figures

Commit 3: `feat(weekly-report): figure lint and reuse policy`.

- [x] 3.1 `lint_figure` and `save_report_figure`. Write one test per Figure Lint scenario. Also
  test:
  - mathtext `(m/s)` as the final unit;
  - a whitespace-only label;
  - default `_child0` labels do not count as labeled series;
  - scatter and bar series count toward the legend rule;
  - colorbar tick labels and 3-D z tick labels are size-checked;
  - a figure on a non-Agg canvas is still linted;
  - a `pHYs` of 200 dpi and no `Software` chunk on a saved PNG, read with Pillow;
  - `REPORT_UNITS` equals the pinned list.
- [x] 3.2 `reused_figure_is_current(repo, path, commit, fixes=...)`. Write one test per Reused
  Figure Policy scenario, including the rename and revert cases, passing `fixes=` with
  temporary-repo SHAs. The pin test:
  - uses `git log --first-parent --format="%H %s"` on HEAD, with subject matching;
  - on a shallow repo, or with no git directory, skips, except under `GITHUB_ACTIONS`, where it
    fails. Detect the git directory with `git rev-parse --git-dir`, not `.git` as a directory,
    because in a worktree `.git` is a file;
  - fails on any other git failure;
  - runs once from a git worktree;
  - names "lazy blob fetch" in the failure message for a fetch error.

## 4. Report, HTML, metadata

Commit 4: `feat(weekly-report): lint_report, render_html, build_metadata`.

- [x] 4.1 `render_html`. Write one test per Paste-Ready HTML scenario. Build the CRLF input in
  the test, not from a committed file. The golden test's docstring gives the regeneration
  command, and its failure message prints `markdown.__version__`. (Superseded by 7.2 and 7.5:
  `render_html`, its tests and `good/report.html` are removed. The CRLF test moves to the deck.)
- [x] 4.2 `lint_report`. Write one test per Report Lint scenario. Also test:
  - a duplicate label;
  - an unknown label;
  - labels out of order;
  - a missing `## Next`;
  - a bare URL;
  - a reference URL that appears only in another item;
  - a figure that is never referenced;
  - an unknown image.

  Commit the fixtures `good/report.md`, `good/spec.json`, `good/figures/*.png` and
  `good/report.html`. (`good/report.html` is removed by 7.2; `good/report.md` is revised there.)
- [x] 4.3 `build_metadata`. Write one test per Provenance scenario. Also test:
  - a missing figure file, and a missing script file;
  - a `script_sha256` mismatch;
  - a short input commit;
  - a `dpi` that differs from the PNG's `pHYs`;
  - a `folder.name` that differs from `report_date`, and a relative `.` folder;
  - a reused figure with `source_repo` other than `mosquito-cfd`;
  - each enum out of range;
  - absolute and `../` paths;
  - a naive `now`;
  - `generated_at` ends in `Z`;
  - empty `sources`;
  - a `sources` entry without `repo`;
  - a `url` missing on a `merged_pr` (raises);
  - a `url` missing on a `run` (allowed);
  - a `label_check` that does not match `origin`;
  - a `provisional_pr` with a mismatched N.
- [x] 4.4 Lazy imports. In a subprocess run with `sys.executable -I`, import
  `mosquito_cfd.weekly_report` with `zoneinfo.ZoneInfo` patched to raise. Assert that the import
  succeeds and that `matplotlib`, `matplotlib.pyplot` and `markdown` are not in `sys.modules`.
  (Revised by 7.5: the check imports both modules and asserts that `pptx`, `lxml` and
  `matplotlib` are not loaded, in place of `markdown`.)

## 5. CLI and command

Commit 5: `feat(weekly-report): CLI`. Commit 6: `feat(weekly-report): /weekly-report command`.

- [x] 5.1 `tests/test_weekly_report_cli.py`. Import the script with
  `importlib.util.spec_from_file_location`, call `main(argv)` in-process, and add one subprocess
  smoke run. Write one test per Report CLI and Folder Layout scenario. Also test:
  - `classify` from the fixture file and from stdin, with and without `--start`/`--end`;
  - `metadata` with `get_git_info` monkeypatched, `--repo <temp repo>` whose
    `refs/remotes/origin/main` is made with `git update-ref`, and a temporary vault repo. No CLI
    test reads the real checkout's refs;
  - "Never calls gh" through a `PATH` shim that writes a sentinel file;
  - a FOLDER outside any repo exits nonzero, naming it;
  - a vault with an unborn HEAD makes `metadata` exit nonzero, naming the vault;
  - a baked-commit result without `dirty` is refused;
  - vault `dirty` ignores untracked files outside the folder and counts tracked changes;
  - no stderr contains `Traceback`.
- [x] 5.2 `tests/test_weekly_report_command.py`.
  1. First, the synthetic-document self-tests: one per CI-Enforced Command Structure scenario.
  2. Then the real-file anchor test and the worked-example test (Report Content Rules).
  3. Then the maintainer-path test (Maintainer Path Stays Out of Code).
  4. Then write `.claude/commands/weekly-report.md`, with every heading. The worked example is
     built from PR #231. `## Content rules` opens with one imperative line, "You are drafting a
     report for CFD scientists. Follow every rule below.", and shows the item grammar through
     the worked example.

  The docstring states that the test pins the prompt text and cannot check runtime behavior. It
  names, as covered only by this text pin:
  - Vault Commit Gate step 7 ("Wrong committed set is not auto-repaired");
  - "Failed paste offers the fallback";
  - the recorded paste answer.

  "Paste check comes before the commit OK" gets a synthetic-document self-test: deleting the
  fallback anchor from Step 7 fails.
  Mutation: delete each anchor from the real file and confirm a failure.
  (The paste items are superseded by 7.8: the deck check replaces the paste check, its fallback
  and its recorded answer.)
- [x] 5.3 Add a pointer-only bullet for `/weekly-report` next to the `/submit-cluster-sweep`
  paragraph in `openspec/project.md`. Include it in commit 6.

## 7. Deck revision (user decisions of 2026-12-07)

Section 7 runs before section 6, which is the acceptance and verification for the whole PR.

Work in the existing worktree on `add-weekly-report-command-impl`, after checking that HEAD is the
expected commit (`5ddd053`, the last HTML version, before commit 0). Every commit ends with the
Co-Authored-By trailer, and ticks its own task checkboxes in tasks.md. The rules above still apply:
- test first;
- green commits;
- error tests with `re.escape`;
- mutation with `PYTHONDONTWRITEBYTECODE=1`, restoring from saved bytes;
- no test calls `gh`, the network or the real vault.

Mutation now runs per commit: each commit's guards are mutated before it is pushed, and the killed
and surviving lists are recorded per commit in the PR description. A fix for a survivor is its own
`fix(weekly-report): …` commit, never an amend, and it is re-reviewed by reproduction. Push after
each commit, so that CI proves every step.

Commit 0: `docs(openspec): revise add-weekly-report-command from paste-ready HTML to a deck
(advances #257)`. It holds proposal, design, tasks, spec and `review-reconciliation.md`, and runs
`openspec validate --strict` first. The body says that the spec now describes the deck while the
code still has the HTML until the later commits.

Commit 7: `feat(weekly-report): figure style and glyph rules`.

- [x] 7.1 Figure style. Write first, and watch fail:
  - one test per new Figure Lint scenario: Default font rejected; Unknown family is rejected;
    Report style accepted; Stale font cache (calling `fontManager._findfont_cached.cache_clear()`
    after the patch and at teardown); System copy accepted; Registration does not grow; Every
    unit draws; Mathtext set enforced; Missing glyph fails; Style restored;
  - `REPORT_RC` equals the pinned dict, and `REPORT_UNITS` equals the pinned list with `mm$^4$`;
  - `save_report_figure`, given a figure built inside `report_style()` and called outside it,
    draws with `mathtext.fontset` `stix`. Record the value inside a wrapped `Figure.savefig`.

  Then implement `REPORT_RC`, `report_style()`, the font and glyph rules, and the `mm$^4$` unit.

  Migrate the existing figure tests with an autouse fixture in `test_weekly_report_figures.py`
  that wraps each test in `with wr.report_style():`. The default-font, unknown-family and
  mathtext-set tests opt out through a marker. This covers the tests that build `Figure(...)`
  directly as well as those that use `_fig()`. Also rewrite:
  - the inline `SCRIPT` of the reproducibility test in `test_weekly_report_report.py`;
  - `good/scripts/lift.py`, then regenerate `good/figures/lift.png` and update `good/spec.json`'s
    `sha256` and `script_sha256`;
  - `good/report.html`, regenerated with the command in `test_weekly_report_report.py`'s module
    docstring, because it embeds `lift.png` and its two golden tests live until commit 8;
  - `test_non_force_labels_are_not_frame_checked`, whose label becomes `mm$^4$`.

  Register the opt-out marker under `markers` in `pyproject.toml`. The commit body says that the
  command's Step 4 figure code does not use `report_style()` until commit 10, so `/weekly-report`
  is not used between these commits.

  Rerun the task 3.1 mutation set: a new font problem that quotes a label could satisfy an old
  `_has(problems, word)` assertion and hide a surviving mutant. Update the `weekly_report.py`
  module docstring (`report_style`, `REPORT_RC`).

Commit 8: `refactor(weekly-report): lint without markdown; remove render_html`.

- [x] 7.2 Lint. Write first, and watch fail: one test per new or revised Report Lint scenario:
  - Word caps; Word caps at the boundary; Link URLs are not words; Also parts;
  - Metric needs a definition; Not a metric; Definition present;
  - Stray image syntax and raw HTML; Image line inside a fence; Figure referenced twice; Image
    references; Word counting;
  - Example without its definition fails (Report Content Rules);
  - Draft cleared with the flag, for the leftover `report.html` (kept and printed), because this
    commit removes it from `_DRAFT_FILES`.

  Also test:
  - an image line in Next or after Also is a grammar problem;
  - an item title of 12 and of 13 words containing `([#242](url))`.

  Then:
  - implement `report_image_refs`, `count_words` and the new rules;
  - delete these and their tests: `render_html`, `write_report_html`, `_markdown_module`,
    `_markdown_to_html`, `_image_sources`, `_read_report`, the `render` subcommand, the
    Paste-Ready HTML tests in `test_weekly_report_report.py` (keep the `_png` helper, which the
    metadata `folder` fixture uses, and remove the then-unused `import base64`), the CLI render
    tests, and the `render` entries in `test_never_calls_gh` and `test_no_traceback_on_errors`;
  - delete `good/report.html`;
  - rename `test_image_reference_forms_resolve_like_render_html` to
    `…_resolve_like_report_image_refs`;
  - drop the two `report.html` unlinks in `test_weekly_report_cli.py` (`_report_folder` and the
    metadata setup);
  - fix `test_jargon_without_explanation`, whose second case now needs a `**Defined:**` line;
  - run the glossary rule on the Result's trigger text (rendered, URLs removed), as the spec
    now says;
  - `_DRAFT_FILES` becomes `("report.md", "metadata.json")` in this commit. 7.7 adds
    `report.pptx`;
  - `_tool_versions` becomes the interim five keys `python`, `matplotlib`, `freetype`, `pillow`
    and `platform`. Update the key-set test, the `_tool_versions` helper, and
    `test_import_is_lazy`, which stops naming `markdown`;
  - run `uv remove --group dev markdown` with uv 0.8.11. The lock diff must remove only the
    `markdown` block and its dev entries. Run `uv lock --check`, and record the diff in the
    commit body;
  - remove the `*.html text eol=lf` line from `.gitattributes`;
  - revise `good/report.md` and `good/spec.json`. The content must be scientifically correct, or
    plainly synthetic: the current fixture repeats claims #242 removed ("39 deg … for
    *Anopheles coluzzii*", "brackets"). It needs:
    - items within the caps;
    - one item with a metric and a `**Defined:**` line;
    - an item with neither optional label;
    - `φ₀` (U+2080) on a slide;
    - the Also line keeping its `<…/pull/240>` autolink, which `test_lint_does_not_create_metadata`
      replaces;
  - rewrite the #231 worked example in `.claude/commands/weekly-report.md` to fit the caps. Its
    Result is 35 words, its Conclusion 31 and the three labels 88 in total. It needs a
    `**Defined:**` line for Re_P and k. `test_worked_example_passes_the_lint` lints it against the
    new rules in this commit; the rest of the command revision stays in 7.8;
  - update the module docstrings of `weekly_report.py` (the `render_html` and `markdown` lines,
    the Paste-Ready HTML section comment, and `count_words` and `report_image_refs` added to the
    function list) and `scripts/weekly_report.py` (the subcommand list);
  - update the golden-HTML regeneration note in `test_weekly_report_report.py`'s module
    docstring.

  The commit body says:
  - it removes `render_html`, the `render` subcommand and the `markdown` dependency added earlier
    in this PR;
  - GitHub's default squash body will still list the superseded HTML steps;
  - the command's Steps 4, 6 and 7 (figure code, render, paste check) stay stale until commit
    10, so `/weekly-report` is not used between these commits.

  Rerun the task 4.2 mutation set.

Commit 9a: `build(deps): add python-pptx to the dev group`.

- [x] 7.3 Run `uv add --group dev python-pptx` with uv 0.8.11, without `--upgrade`. The expected
  lock diff adds `python-pptx`, `lxml` and `xlsxwriter`; `pillow` and `typing-extensions` are
  already locked. Run `uv lock --check` and `uv sync --frozen --group viz`, and record the diff in
  the commit body.

Commit 9b: `feat(weekly-report): meeting deck module`. New files only, plus the revised
lazy-import test.

- [ ] 7.4 Charmap fixture. Write first: the "STIX Two Text has the house notation" test. Then:
  - download the STIX Two Text release files from stipub/stixfonts into a scratch folder;
  - write `tests/fixtures/weekly_report/regenerate_charmap.py`. Its docstring gives the release
    URL and the command. It checks each file's sha256 before reading it with FT2Font, runs under
    `python -I`, and writes the fixture deterministically (Deck Font and Checks);
  - commit the JSON and the script; the script passes ruff;
  - confirm that `≈` is absent and every house-notation character is present.
- [ ] 7.5 Deck. Write first, in `tests/test_weekly_report_deck.py`, one test per scenario of
  Report Deck, Deck Animation, Deck Speaker Notes, Deck Determinism, and Deck Font and Checks, and
  watch each fail on the missing module. Every test builds from a copy of `good/` (or a
  synthetic report) under `tmp_path`, with a fixed `ReportWindow` and the fixture charmap, so no
  deck test runs git. The determinism test runs two subprocesses with different
  `PYTHONHASHSEED` values; there is no `sleep`. Also:
  - the lazy-import test (4.4) imports both modules and asserts that `pptx`, `lxml` and
    `matplotlib` are not loaded;
  - `check_deck` on a deck with an empty notes slide, and on one with a run in another font,
    returns a problem.

  Then implement `weekly_report_deck.py`.

  Write `good/deck.json` with `describe_deck`, review it field by field against the spec by hand,
  record that review in the PR, and give the regeneration command in the golden test's
  docstring.
- [ ] 7.6 PowerPoint check, before committing 9b, on Windows. Open the `good/` deck through
  PowerPoint COM and confirm that:
  - it opens with no repair prompt;
  - `Slides(i).TimeLine.MainSequence.Count` equals the bullet count on every slide;
  - each effect j has `Timing.TriggerType` 1 (on click) and `Paragraph` j.

  Export every slide to PNG and look at each one.

  Run the Anthropic pptx skill's `scripts/office/validate.py` inside the project environment
  (`uv run --with defusedxml python <validate.py> <deck>`, so python-pptx and lxml are the locked
  versions).

  Record all of this in the PR description.

Commit 9c: `feat(weekly-report): deck subcommand and deck outputs in metadata`.

- [ ] 7.7 Metadata and CLI. Write first:
  - Report Provenance: Outputs hashed (both files) and Tool versions;
  - Report CLI: Failed deck leaves no file (all four cases, the first three with
    `deck_font_glyphs` monkeypatched to the fixture charmap, each asserting its own cause in
    stderr); Deck exits when the font is not installed; Deck written; `deck` on a folder whose
    name differs from `report_date`;
  - `tool_versions.deck_font` with two fake font files in shuffled scan order gives the same
    sorted, joined string;
  - Folder Layout: Draft cleared with the flag, with `report.pptx` and a leftover `report.html`;
  - `main(["render", …])` exits nonzero;
  - "Never calls gh" includes `deck`, run in-process.

  Give the metadata test fixtures (`folder` in `test_weekly_report_report.py` and
  `metadata_setup` / `_report_folder` in the CLI tests) a `report.pptx` built by
  `write_report_deck` with the fixture charmap. That needs a `report.md` in each fixture that
  lints against its SPEC. Update the test-side `_tool_versions` helper to the ten keys.

  Then implement `outputs`, the ten `tool_versions` keys, `_DRAFT_FILES` with `report.pptx`, and
  the `deck` subcommand. Update the docstrings of `build_metadata`, `_tool_versions` and
  `scripts/weekly_report.py`.

Commit 10: `feat(weekly-report): deck check in /weekly-report`.

- [ ] 7.8 Command. First update `tests/test_weekly_report_command.py`:
  - the Step 6 heading and every new anchor (CI-Enforced Command Structure);
  - the new self-tests: Deleted deck-check anchor fails; Retired output or Google tool fails;
  - "Deck check comes before the commit OK", which replaces the paste self-test;
  - the renamed `test_paste_fallback_deletion_fails`, its message "paste check first", and the
    module docstring's list of text-pin-only behaviours.

  Watch them fail on the current command file. Then revise `.claude/commands/weekly-report.md`:
  - the intro and the human gates;
  - Prerequisites: python-pptx and tzdata; STIX Two Text installed from the release the charmap
    fixture names;
  - the Content rules:
    - the caps;
    - the never-drop rule;
    - the species rule;
    - the `≈` rule;
    - `**Defined:**`;
    - the grammar block, without the Python-Markdown blank-line note.

    (The worked example was already rewritten in commit 8.)
  - Step 4: `with report_style():`, `$\phi_0$`, `mm$^4$`;
  - Step 5 (`**Defined:**` in the grammar and the drafting guidance);
  - Step 6 (`deck`);
  - Step 7 (the COM preview with `MainSequence.Count`, and the user's deck check);
  - Step 8 (`report.pptx` in the expected set, the deck-check precondition, the step-4 window
    check);
  - Step 9 (no Google Docs or Drive writes; drag `report.pptx` into Drive and paste its link).

  Update the `openspec/project.md` pointer: the command builds a PowerPoint deck, with helpers in
  `weekly_report.py`, `weekly_report_deck.py` and `scripts/weekly_report.py`.

  Mutation: delete each new anchor from the real file and confirm a failure.
- [ ] 7.9 Mutation, collected from the per-commit runs and recorded in the PR description. The
  guards:
  - **Lint.**
    - each word cap, shifted by one;
    - the link-text, italic and code-span rendering in `count_words`, and the `**Label:**` prefix
      exclusion;
    - the Also split's outside-a-link condition;
    - each `**Defined:**` trigger branch, and the `error bars` exclusion;
    - removing URLs from the trigger text;
    - the Defined order rule;
    - the raw-HTML rule and each of its exemptions;
    - the stray-image rule;
    - the duplicate-figure rule, with path resolution;
    - `report_image_refs`'s percent-decoding;
    - the deck using its own image regex instead of `report_image_refs`.
  - **Figures.**
    - the font rule, checking the family name instead of the resolved file;
    - the bundled-folder path check reinstated;
    - the `ValueError` catch;
    - the mathtext-set rule;
    - the glyph warning rule, and dropping `simplefilter("always")` (killed by the
      `simplefilter("ignore")` case);
    - the mathtext log-record capture (killed by `$x₀$`);
    - `save_report_figure` not entering `report_style()`;
    - registering paths already in `ttflist` again;
    - the `report_style()` registration, which the stale-cache test must kill;
    - `rc_context` restore.
  - **Deck.**
    - each inline-Markdown form;
    - the figure slide placed after its item, and image-line order;
    - the Also slide only when present;
    - the caption taken from SPEC;
    - the aspect-fit and centring arithmetic;
    - the 32/24/16 sizes;
    - `DECK_FONT` on hyperlink runs;
    - each notes block and its conditions;
    - one `p:par` per bullet, and the `bldP`;
    - each `check_deck` rule (integer, `bldP`, notes, font, figure picture count);
    - `utf-8-sig` reading and CRLF normalisation in `build_deck`;
    - percent-decoding in the deck's image lookup;
    - the glyph check and its scope (titles, captions, Also);
    - the `≈` hint.
  - **Font glyphs.**
    - the intersection in `deck_font_glyphs`, swapped for a union;
    - the family filter;
    - `findSystemFonts` swapped for the cached `ttflist`;
    - skipping unreadable files.
  - **Determinism.**
    - each zip field (`date_time`, `compress_type`, `create_system`, `external_attr`). The
      `create_system` mutant is equivalent on Windows (its default is 0), so run it under WSL
      (the 6.3 recipe), or record it as killed by Linux CI only;
    - each core property.
  - **Write and metadata.**
    - lint-before-build;
    - `check_deck` before replace;
    - temp-file cleanup;
    - `outputs` hashing;
    - the `tool_versions` key set, and the sorting in `deck_font`;
    - the `_DRAFT_FILES` `report.pptx` entry.
  - **Earlier sets.** The rerun 3.1 and 4.2 sets.

## 6. Acceptance and verification (before merging PR 2)

- [ ] 6.1 Acceptance run, after section 7, with real data for the 2026-12-07 meeting (window
  2026-11-30 to 2026-12-07). Start from the hand draft of 2026-12-07 (`report.md`,
  `scripts/re_k.py` and `figures/re_k.png`), saved in the session scratchpad.
  - **Scratch repo.** It is not the real vault and has one initial commit. `--reports-dir` is a
    subdirectory of it (`<scratch root>/weekly-reports`), so the root-relative expected set is
    exercised.
  - **Figures.** Generated, or reused with `provisional_pr`, because the branch HEAD is not
    `origin/main`. Rewrite the `re_k` script to use `report_style()` and to plot the corpus as
    its 9 distinct (Re_P, k) points, labelled "27 configurations (α₀ does not enter)", not as a
    filled box: two corners of the box are not in the corpus.
  - **Content.** Cut every item to the caps without dropping a qualifier. Item 2 names male
    *Culex quinquefasciatus* as the species Bomphrey et al. 2017 measured, and says "half-amplitude
    about 19.5°", not φ₀: φ₀ names our configuration parameter, not a measured Culex value.
    Item 1 has a `**Defined:**` line that names Re_P as Definition P and k as Definition L, and
    says that Re_P differs from Re_L.

  Record each of these in the PR 2 description:
  - the command stopped before committing and before filing any issue;
  - `lint` passed;
  - the report has at most 5 items, every PR link, no excluded PRs, jargon explained, and a
    `**Defined:**` line wherever the trigger fires;
  - `deck` wrote `report.pptx` with STIX Two Text installed;
  - the COM preview was looked at, and `MainSequence.Count` matched on every slide;
  - the user confirmed the Deck Check Before Approval items in Slide Show, and the command's
    summary records the answer;
  - after the OK, `git -C <scratch root> show --name-only --format= HEAD` lists exactly the
    expected files, with `report.pptx`, and nothing was pushed;
  - the command handed the deck to the user and called no Google Docs or Drive tool;
  - with a file staged in the scratch repo, the command stops at Vault Commit Gate step 2;
  - a stray file in the folder makes the command stop at step 5;
  - a port issue is drafted and shown, and `gh issue create` is not run without an OK. Decline
    it during the run;
  - step 7's difference path and undo are deliberately not exercised. They are covered only by
    the text pin (5.2 and 7.8).

  The first real report runs from `main` after the merge.
- [ ] 6.2 On Windows:
  - run the CLI with the command file's `--reports-dir` example and `--date 2026-12-07`;
  - run `deck` on a scratch folder whose path has spaces;
  - run `deck` again while `report.pptx` is open in PowerPoint. Record the nonzero exit and the
    unchanged bytes;
  - run `classify` on a non-ASCII title;
  - run the deck golden-structure and determinism tests, and the metadata byte tests, natively.

  (First done for the HTML version. Rerun after section 7.)
- [ ] 6.3 Run the weekly-report test files under WSL with a separate uv venv, from a WSL-native
  clone, so that the history-pin test can run git. Record whether `fonts-stix` is installed there.
  (First done for the HTML version. Rerun after section 7.)
- [ ] 6.4 Run CI's exact steps locally (first done for the HTML version; rerun after section 7):
  - `uv lock --check`;
  - `uv sync --frozen --group viz`;
  - `uv run pytest -v -m "not gpu"` (CI's command), then the same with `-rs`. Expected skips: the
    pre-existing environment skips only, and none from this change. GPU tests are deselected.
    Confirm that the `CONVENTION_FIXES` pin and
    `test_fine_corpus_git_commit_names_a_capable_commit` PASSED, locally and in PR 2's CI log;
  - `uv run ruff check` and `uv run ruff format --check` on CI's path list;
  - `openspec validate add-weekly-report-command --strict`;
  - `rg -n "import markdown|markdown\." src scripts tests` returns nothing;
  - `git ls-files tests/fixtures/weekly_report`, to confirm every fixture is tracked, including
    `deck.json`, the charmap and its script.
- [ ] 6.5 Reconcile the implementation against this proposal (new-feature step 9).
  - Update the PR description with:
    - a "How to review" section, listing the commits in order and naming the HTML-era commits the
      deck supersedes;
    - 5ddd053 as the last HTML version;
    - a note that the squash body contains superseded steps.
  - Run `/pre-merge-check`.
  - Mark #257 ready, and let the user merge it with GitHub's default squash body.
  - The archive PR follows.
