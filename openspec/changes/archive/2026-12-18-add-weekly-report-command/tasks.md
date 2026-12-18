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

Done, and superseded in its slide design by section 8 (the python-pptx deck failed the user's
deck check in 6.1). Kept as the record of commits `b1fb057` to `6a516de`.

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

- [x] 7.4 Charmap fixture. Write first: the "STIX Two Text has the house notation" test. Then:
  - download the STIX Two Text release files from stipub/stixfonts into a scratch folder;
  - write `tests/fixtures/weekly_report/regenerate_charmap.py`. Its docstring gives the release
    URL and the command. It checks each file's sha256 before reading it with FT2Font, runs under
    `python -I`, and writes the fixture deterministically (Deck Font and Checks);
  - commit the JSON and the script; the script passes ruff;
  - confirm that `≈` is absent and every house-notation character is present.
- [x] 7.5 Deck. Write first, in `tests/test_weekly_report_deck.py`, one test per scenario of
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
- [x] 7.6 PowerPoint check, before committing 9b, on Windows. Open the `good/` deck through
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

- [x] 7.7 Metadata and CLI. Write first:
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

- [x] 7.8 Command. First update `tests/test_weekly_report_command.py`:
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
- [x] 7.9 Mutation, collected from the per-commit runs and recorded in the PR description. The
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

## 8. House-style revision (user decisions of 2026-12-08)

Section 8 runs after section 7 and before section 6 is redone. The section 7 rules still apply:
test first, green commits, `re.escape` in error tests, per-commit mutation with
`PYTHONDONTWRITEBYTECODE=1` (restore from saved bytes, never alongside another run), no test
calls `gh`, the network or the real vault, push after each commit, and a fix for a survivor is
its own `fix(weekly-report): …` commit, re-reviewed by reproduction. Every commit message ends
with `advances #257` and the Co-Authored-By trailer.

Also, for every commit in this section:
- run `uv sync --frozen --group viz` before the tests, so a package the lock no longer lists is
  removed from `.venv` and cannot hide a stale import;
- watch each new test fail on Windows **and** know it fails the same way in CI: the autouse
  `hide_calibri` fixture (8.1) makes the two the same;
- record the commit's mutation list (8.9) in the PR description under that commit.

`/weekly-report` is not usable between commit 8b and commit 8f, because the command text still
describes the python-pptx deck. Commits 8b to 8e say so in their body. So do 8b1a, 8b1b and 8b2. In every
commit of this section, files are staged by name, and `scripts/weekly_report_deck_check.ps1`
stays untracked until 8c. The branch is a draft PR,
so nothing on `main` is affected.

Before commit 8-0: check that HEAD is `cddb63a` (the last python-pptx version), then push it.

Commit 8-0: `docs(openspec): revise add-weekly-report-command to the house-style deck (advances
#257)`. It holds proposal, design, tasks (including the 6.1 result below and the 6.2–6.4 and
7.9 records), spec, and `review-reconciliation.md` with rounds 9 and 10, and runs
`openspec validate --strict` first. The body says that the spec now describes the house-style
deck while the code still has the python-pptx deck until the later commits.

Commit 8a: `feat(weekly-report): house figure style (advances #257)`.

- [x] 8.1 Figure style. Write first, and watch fail:
  - test fixtures: an autouse `hide_calibri` for every weekly-report test file, and a
    `stand_in` fixture (`DejaVu Serif`, `dejavuserif`) that also registers the bundled
    `DejaVuSerif*.ttf` files missing from `ttflist` (this machine's stale cache lacks them) and
    clears the `findfont` cache; the autouse `_report_style` fixture in
    `tests/test_weekly_report_figures.py` applies the stand-in too, and its opt-out marker skips
    both;
  - one test per new or revised Figure Lint scenario: Stand-in resolves on a stale cache; Default
    font rejected (with and without the stand-in); Resolved file, not family name; Tick numbers in
    Computer Modern; Non-ASCII
    inside figure math; Report style accepted; Calibri accepted where installed (opting out of
    `hide_calibri`, skipped where Calibri does not resolve); Stale font cache (with the
    `_get_font` spy and `$\nexists$`); Every unit draws; Mathtext set enforced (`stix`); Missing
    glyph fails.

  Then implement `REPORT_TEXT_FONT`, `REPORT_TEXT_FONT_FILE`, `report_rc()` (built when
  `report_style()` is entered), the `cm*` and STIX registration, `apply_report_ticks`, the tick
  rule and the ASCII-in-math rule. In the same commit, so CI stays green:
  - rewrite `test_save_draws_mathtext_with_stix` for `cm`, and the "REPORT_RC pinned" test for
    `report_rc()`;
  - make `_fig` and the inline figure builders in `tests/test_weekly_report_figures.py` call
    `apply_report_ticks(fig)` before linting, because the tick rule otherwise fails
    `test_compliant_figure_has_no_problems`, `test_moment_normalized_by_m_ref_accepted` and
    `test_colorbar_label` (the tick-rule tests build their own figures);
  - delete `test_system_copy_accepted` (its scenario is gone, and under the stand-in the label
    no longer resolves to the STIX copy), and extend `_drop_stix` to drop `cm*` too, renamed;
  - rewrite the inline `SCRIPT` of the "Generated figure is reproducible" test
    (`tests/test_weekly_report_report.py`) to apply the stand-in itself (including the
    `DejaVuSerif*` registration), because a monkeypatch does not reach a subprocess;
  - rewrite `good/scripts/lift.py` to apply the same stand-in, regenerate `good/figures/*.png`,
    and create `tests/fixtures/weekly_report/README.md` saying that the fixture figures are drawn
    with DejaVu Serif, not Calibri;
  - then, in this order: update `sha256` and `script_sha256` in `good/spec.json`; regenerate the
    python-pptx golden `good/deck.json` with the command in `tests/test_weekly_report_deck.py`'s
    docstring, because it embeds both hashes. The python-pptx deck tests read the committed
    STIX charmap, so the figure change does not affect their glyph check.

Commit 8b: `feat(weekly-report): slide plan and math replace the python-pptx deck (advances
#257)`. This is one commit, not two: once the grammar requires `**Key:**`, every test that runs
the python-pptx builder through the lint breaks, so the lint and the builder change together. The
mutation pass is recorded in two parts (lint, plan).

- [x] 8.2 Lint (done under the 2026-12-08 grammar; 8b1a and 8b2 revise parts of it). Write
  first, and watch fail: one test per new or revised Report Lint scenario
  (Word caps; Word caps at the boundary; Title link group; Slide labels in order; Math placement,
  parametrized over every location it names; Math that does not typeset; Slide numbers traced to
  the notes, with every row of the known-answer table; Seed count on the slide; Panel budget with
  an equation; Metric on the slide needs a definition; the italic-run rule on math lines), and
  the Math Lines `check_math` scenarios (Math checks; Stale cache
  does not change the math font). Also test: `Symbols` without `Equation`; a `; ` inside a link in
  a Panel; every `check_math` problem is one line. Then implement the grammar, `slide_numbers`,
  the math rules, the seed rule on slide lines, the trigger normalisation, the math-span
  exemption from the raw-HTML rule, `ROLE_STYLE` and `check_math`, all in `weekly_report.py`.
- [x] 8.3 Plan (done under the 2026-12-08 grammar; 8b2 revises parts of it). Write first, in
  `tests/test_weekly_report_deck.py` (replacing the python-pptx
  tests): one test per Slide Plan scenario (including Plan holds no machine path or person),
  Math Lines render scenario (Line rendered with the stand-in; Role errors and missing word
  glyphs; Refuses without the text font; Stale images removed) and Deck Speaker Notes scenario;
  House Style Deck's Week script (`make_deck.js` is written in this commit); and the CLI's
  Plan-only deck and the plan-only Never calls gh, with `--deck-style`. Then:
  - delete or rewrite the python-pptx-era CLI tests: `_glyphs` and `fixture_glyphs`,
    `test_failed_deck_leaves_no_file`, `test_failed_deck_with_a_glyph_font_lacking_a_character`,
    `test_deck_exits_when_the_font_is_not_installed`, `test_deck_written` and
    `test_deck_folder_name_must_match_report_date` (the last kept, on the plan-only path);
    `test_never_calls_gh` becomes the plan-only version;
  - rewrite `weekly_report_deck.py` with `build_plan`, `write_plan`, `render_math_line` and
    `write_math_images`; remove `build_deck`, `write_report_deck`, `check_deck`,
    `describe_deck`, `deck_font_glyphs` and `deck_font_version`;
  - remove the STIX charmap fixture and `regenerate_charmap.py`;
  - switch the CLI's `deck` to steps 1, 3–6 (plan, images, `make_deck.js`); without
    `--plan-only` it exits nonzero with "the deck build arrives in a later commit", and a test
    pins that interim exit;
  - give `_tool_versions` (and the test-side copy) an interim key set without `python_pptx`,
    `lxml`, `libxml2` and `deck_font` (keep `zlib`);
  - give the metadata and CLI fixtures (`FOLDER_REPORT`, `_report_folder`, `_write_deck`) a
    placeholder `report.pptx` instead of building one;
  - migrate every `_item` helper (`tests/test_weekly_report_report.py`,
    `tests/test_weekly_report_deck.py`) to the new grammar;
  - rewrite `good/report.md` to the new grammar: one item with a figure, a key and a panel with
    math, an equation and symbols, a scope line and a link group of two links; one decision item
    without a figure; an Also line that keeps the `<…/pull/240>` autolink; Next. Update every
    `references[].item_title` in `good/spec.json` to the new `###` text. Guard every test that
    edits the fixture with `str.replace` by `assert old in md` first;
  - rewrite the worked example in the command's `## Content rules` to the new grammar, so the
    example test stays green: it names *A. coluzzii*, labels which range is Re_P and which is
    k, and its Symbols line reads `$\bar{c}$ mean chord, $\Phi = 2\phi_0$ total stroke (rad),
    $r_2$ radius of gyration` (replaced by a Terms line in 8b2);
  - generate the golden `good/deck.json`, review it field by field against the spec, record the
    review in the PR description, and name the regeneration command in the test docstring;
  - run `uv remove --group dev python-pptx` with uv 0.8.11; the lock diff must drop exactly
    `python-pptx`, `lxml` and `xlsxwriter`; run `uv lock --check` and `uv sync --frozen --group
    viz`; `rg -n "^\s*(import|from)\s+(pptx|lxml)\b" src scripts tests` returns nothing; update
    the lazy-import test (4.4);
  - update the docstrings of `weekly_report.py`, `weekly_report_deck.py` and
    `scripts/weekly_report.py` (subcommands and flags).

Commit 8-1: `docs(openspec): definitions slides, click builds and a figure on every item
(advances #257)`. It holds the 2026-12-09 revision of proposal, design, tasks and spec, and
`review-reconciliation.md` with review round 11 and its re-review, after the user's approval,
and runs `openspec validate --strict` first. The body says the code still has the 2026-12-08
grammar until commit 8b2. After pushing it, post a PR comment on #257 listing the planned
commits 8b1a, 8b1b, 8b2, the 8.4 helper gate, and 8c to 8f, so reviewers can follow the order.
`scripts/weekly_report_deck_check.ps1` stays untracked until 8c; stage files by name.

Commit 8b1a: `refactor(weekly-report): drop the equation-and-panel budget rule (advances #257)`.

- [x] 8.3.0 Delete the "Panel budget with an equation" test and the rule in `weekly_report.py`
  (the equation leaves the item slide in 8b2). The suite stays green; the mutation list is empty
  (a deletion), recorded as such.

Commit 8b1b: `feat(weekly-report): every item has a figure or a no_figure reason (advances
#257)`.

- [x] 8.3.1 Figure rule. Write first, and watch fail: Every item has a figure (every case,
  including two `no_figure` entries for one item and the `figure:` prefix with no "math"); the
  metadata `no_figure` validation (not a list; an entry not an object; `item_title` or `reason`
  missing, not a string or blank; a duplicate `item_title`). Then implement the check in `lint_report` and the validation
  in `build_metadata`. In the same commit, so CI stays green, migrate every test that lints a
  figureless item (about 70):
  - add a `_spec_for(report_md, **overrides)` helper in `tests/test_weekly_report_report.py` that
    adds a `no_figure` entry (`reason` `test item without a figure`) for each item with no image
    line, unless the test passes `no_figure` itself. Rewrite every `lint_report` call site that
    passes `EMPTY_SPEC` or an inline `{**EMPTY_SPEC, ...}` dict (about 66, plus `_lint_item`) to
    `_spec_for(md, ...)`, so neither the `== []` tests fail nor the `_has` tests silently pick up
    figure problems;
  - `test_math_lines_get_an_image_path` (`tests/test_weekly_report_deck.py`, about lines
    120–143), which inserts a figureless `### Second item` into the good report: add a
    `no_figure` entry for it to the SPEC it passes;
  - the worked-example test (`tests/test_weekly_report_command.py` `_example_spec`), with
    `no_figure` naming the example's item;
  - `good/spec.json`: a `no_figure` entry for the decision item, then regenerate the golden
    `good/deck.json` (its notes gain nothing yet; `NO FIGURE` arrives in 8b2) and confirm it is
    byte-unchanged or review the diff.

Commit 8b2: `feat(weekly-report): terms, definitions slides and builds (advances #257)`. One
commit, because the Terms grammar breaks the plan tests and the golden plan together.

- [x] 8.3a Lint. Write first, and watch fail: one test per new or revised Report Lint scenario
  (Symbol atoms, every row of the known-answer table, including the unknown-command row through
  `lint_report`; Every symbol defined, including the second item that lacks `k`; Terms entry
  forms, every case; Plain-text symbols, every location; Terms numbers traced; the revised Word
  caps, Word caps at the boundary and Slide labels in order, with a test that fails when the
  `**Equation:**`-requires-`**Terms:**` check is removed) and the revised content-rules example
  scenarios (Worked example passes the lint; Example without its Terms line fails). Then
  implement `math_symbols` (tokens first, then rewrites, the command classes and the canonical
  form), the Terms grammar, coverage per item, the plain-text symbol rule, Terms and Equation in
  the trigger text and the seed rule, tracing of Terms text outside math, the panel 6–20 bounds
  and the 8-entry, 14-word Terms caps, in `weekly_report.py`. In the same commit, migrate every
  `**Symbols:**` use, so that `rg -n -i "symbols" src/mosquito_cfd/weekly_report*.py
  tests/test_weekly_report_*.py` lists only the retired-label check, its test and prose about
  symbols:
  - `weekly_report.py`: `ROLE_STYLE["symbols"]`, `SLIDE_LABELS`, `_MAX_SYMBOLS_WORDS`, the label
    order message, the Equation-and-Symbols pairing and the cap loop;
  - `weekly_report_deck.py`: `_ROLES`, the plan's `symbols`, the image-role loop and the module
    docstring;
  - tests: `_item` in `tests/test_weekly_report_report.py` (about lines 44–75) and its Symbols
    tests (about lines 601–623, 644, 695, 747); `item["symbols"]` in
    `tests/test_weekly_report_cli.py` (about line 396); `role="symbols"` in
    `tests/test_weekly_report_deck.py` (about lines 449–451).
- [x] 8.3b Plan. Write first, and watch fail: the revised Slide Plan scenarios (Plan shape;
  Builds, with the no-panel, no-Also and text-only-term cases), Math Lines (Math lines wrap to
  their box, with `TERMS_WIDTH_IN`; `ROLE_STYLE` with `equation` 24 pt and `term`), Deck Speaker
  Notes (Notes on every slide; Optional blocks, with `NO FIGURE` and the `EQUATION` condition).
  Then implement `definitions`, `builds`, `no_figure` in the plan, schema version 2, the `term`
  images and `TERMS_WIDTH_IN`, and the notes. In the same commit:
  - rewrite `good/report.md`: the figure item gets a Terms line of at least three entries
    (one a term entry with no math) and keeps its equation; its panel parts become sentences of
    6 to 20 words; the Also line keeps two parts and Next one bullet, matching the Builds
    scenario;
  - rewrite the command's worked example to the new grammar (Terms with the Re_P, Φ and φ₀
    wording of Every symbol defined, plus a `$\nu^*$` entry while its scope line names ν*;
    sentence panels), so the example test stays green;
  - regenerate the golden `good/deck.json`, review it field by field against the spec, and
    record the review in the PR description;
  - the vault helper does not read schema 2 until 8.4, so `deck` without `--plan-only` still
    exits with the interim message.

Vault, no repo commit:

- [x] 8.4 Helper. (Done 2026-12-11: the user approved the slides; helper committed in the vault
  as `be04f03`, not pushed. Ctrl+V cannot be driven over COM, so the paste check used
  `Slides.InsertFromFile` (Reuse Slides) into a copy of the 2026-11-24 deck, which kept every
  build; the user waived a by-hand Ctrl+V. The click order was checked by reading back
  `TimeLine.MainSequence`, and the user ran Slide Show by hand and confirmed it.) Draft `scripts/weekly_report_deck_check.ps1` in the worktree first
  (uncommitted; it is committed unchanged in 8c, or recaptured if it changes). It reads
  `TimeLine.MainSequence` into `builds`, with each effect's shape, trigger, exit flag,
  `EffectType` and `Timing.Duration`. Then, in the real vault, write `deck-style/`
  (`house_style.js` with the definitions slide, one shape per panel line, Terms entry and closing
  bullet, and the `jszip` timing pass; `package.json` with exact `pptxgenjs`, `image-size` and
  `jszip` versions and `"engines": {"node": "22.x"}`, `.gitattributes` of `* -text`, and a
  `README.md` with the API, the `npm ci --ignore-scripts` step, the plan schema version, and
  the note that a helper change is a vault commit recorded in every later report), as House Style
  Deck states. Run `npm install --ignore-scripts` there to create `package-lock.json`, then
  `npm ci --ignore-scripts`. Nothing is committed in the vault yet.
  - Copy `good/` into a scratch git repo and run `deck --plan-only --deck-style <vault>/deck-style`
    on it with the real Calibri, which writes the plan, the math images and `make_deck.js`. Build
    the deck with that `make_deck.js`, read it back with the drafted script, and export the
    slides. Look at every slide; fix the helper until no slide is
    crowded, overflows or shows `_` as text. Check that `φ₀` and `–` in the notes survive the
    read-back. Run Slide Show once and confirm each click reveals the next line in order, and
    that the read-back `builds` match the plan (Fade, 0.3 s).
  - Negative checks of the helper: a plan whose `builds` names a missing shape, and one with two
    shapes of the same name, each make `buildWeeklyDeck` throw; a plan with `schema_version` 3
    throws; a definitions slide with 8 entries of 14 words under an equation ends above the
    footer.
  - Paste a definitions slide and its item slide into a copy of the 2026-11-24 lab-meeting deck
    and confirm the builds survive.
  - Run the drafted script with another presentation already open in PowerPoint, and confirm it
    stays open.
  - Show the user the exported slides of `good/` and of the 2026-12-07 report (6.1 draft, redone
    to the 2026-12-09 rules: figures for #242, #255 and #226, #224 as its own item, definitions
    slides, sentence panels; #242's figure is generated from data in hand or the item gets a
    `no_figure` reason), with the helper's diff. Commit the helper only after the user's
    explicit OK, as its own `deck-style:` commit (Vault Commit Gate), never pushed. Commit 8c
    waits for that OK, because `observed.json` is captured from the committed helper.
  - Save the read-back JSON of the `good/` deck as `tests/fixtures/weekly_report/good/observed.json`,
    after checking that it holds no absolute path or user name.

Commit 8c: `feat(weekly-report): compare the deck with its plan (advances #257)`.

- [x] 8.5 Compare. Write first, and watch fail: the House Style Deck scenarios that run in CI
  (Plan and deck agree; Each compare rule detects, one test per table row; Tolerated
  differences; Item without a figure), which fail because `compare_deck` does not exist yet.
  Then implement `compare_deck`. The check script and `observed.json` already exist from 8.4, so
  their tests (Check script is plain Windows PowerShell; `observed.json` holds no absolute path
  or user name) are characterization tests: watch each fail once against a deliberately broken
  copy (a `??` line in the script, an absolute path in the JSON), then commit the script and
  `observed.json` (whose test docstring names the helper commit, the pptxgenjs and PowerPoint
  versions, and the recapture command).

Commit 8d: `feat(weekly-report): build and check the deck through the vault helper (advances
#257)`.

- [x] 8.6 Build. Write first, and watch fail: the CLI scenarios Failed deck leaves no file
  (every case), Deck exits when a tool is missing (every case), and Deck written, with the fakes
  as the spec describes them (including the fake that fails on any program other than `node`
  and `powershell`). Then implement the preflight and steps 7–11, with timeouts, the one-line Node
  error, the `.pptx` temporary name, the JSON outside `FOLDER`, and the leftover-path message.
  Calls use argument lists, never a shell string. Replace 8.3's interim "deck build arrives in a
  later commit" test, which this commit makes obsolete.

Commit 8e: `feat(weekly-report): plan, helper and run copies in the metadata (advances #257)`.
No dependency change.

- [x] 8.7 Metadata and folder. Write first: the revised Provenance scenarios (Outputs hashed;
  Tool versions, all three runs; Helper state, including the unborn repo, the corrupt `.git` and
  the vault-versus-helper `dirty`; Helper state validated; Run copy, every case), the revised
  Draft cleared with the flag scenario, and `init` creating `deck/` and `.gitattributes`. Then
  implement `deck_style_state` (with `package_lock_sha256`), the final `tool_versions`,
  `outputs`, `deck_style` validation, `run-copy` validation, `metadata --deck-style`, the vault
  `dirty` exclusion of the helper folder, and the new draft file lists. In the same commit,
  migrate the metadata fixtures, which `build_metadata` would otherwise reject:
  `FOLDER_REPORT`, `_build`, `_report_folder` and `metadata_setup` get a plan, `make_deck.js` and
  the plan's images (by running `deck --plan-only` with the stand-in and a `tmp_path` helper
  folder) and a `deck_style`; this covers "Generated figure is reproducible", `test_unborn_vault`,
  `test_bad_git_info_refused` and the metadata step of Never calls gh. Rerun the metadata byte
  tests natively on Windows.

Commit 8f: `feat(weekly-report): house-style deck in /weekly-report (advances #257)`.

- [x] 8.8 Command. First update `tests/test_weekly_report_command.py` to the revised
  CI-Enforced Command Structure, and watch it fail:
  - the new Content-rules anchors ("never shows `_` or `^` as text", "Every item has a figure",
    the definitions, panel and Also rules, "only ASCII is allowed", "also appears, with the same
    sign, digits and exponent", "copied into lab-meeting decks without its notes");
  - the new deck-check anchors (including "each click add one line", "outside the project",
    "figure's labels" and "`no_figure` entry"), the expected set (`deck.json`, `make_deck.js`,
    `.gitattributes`), the helper anchors (`deck_style_state`, `deck-style:`), the Step 4
    figure-search anchors ("Step 3's file list", `no_figure`), the Step 5 anchors
    (`**Terms:**`, "result PRs"), and the Prerequisites anchors;
  - the forbidden `STIX`, `python-pptx` and `**Symbols:**`, with a `STIX Two Text` case added to
    the retired-output test.

  Then revise the command: Prerequisites (Calibri, Node, PowerPoint, the helper and `npm ci
  --ignore-scripts`; PowerPoint is required, not optional); Content rules (the new rules, the
  worked example from 8.3b, and no "deck font has no ≈" sentence); Step 4 (`report_style()`,
  `apply_report_ticks`, Calibri and Computer Modern, ASCII-only math; the figure search order
  and `no_figure`; no STIX wording); Step 5 (the new labels including Terms, a figure on every
  item, sentence panels, results as items, math in `$…$`, the link group, one figure per item);
  Step 6 (`deck` with its preview folder); Step 7 (the numbered deck check in Slide Show); Step 8
  (expected set, helper check, helper commit); Step 9 unchanged. Update the
  `openspec/project.md` pointer to name the slide plan and the vault helper.

- [x] 8.9 Mutation, recorded per commit in the PR description. Done: 8a, 8b and the fix
  commit `4678e75` were recorded only in their commit messages and are now copied into the PR
  description. A gap run covered the listed items no earlier run had mutated: the figure lint's
  `calibri` file-prefix check, `report_rc()` built at import, each inline form, each required
  and optional label and the label order, the atomic math-image write, and `shell=True` on the
  node and check calls. 18 of 23 were killed on the first pass; the 5 survivors (a link title,
  a `<url>` link, an empty code span, Why or Result made optional) are killed by
  `test_inline_link_forms_and_empty_runs` and `test_each_required_label_missing`.
  - **8a, figures.** The `calibri` file-prefix check, and checking the family name instead of the
    resolved file (killed by Resolved file, not family name); `cm` registration and STIX
    registration (killed by the stale-cache test's `$\nexists$`); the `cm` fontset rule;
    `use_mathtext`; `apply_report_ticks` skipped, and each formatter it replaces; the tick rule;
    the ASCII-in-math rule; `report_rc()` built at import instead of at entry.
  - **8b, lint.** Each new cap shifted by one; the link-group split; each label's required or
    optional state and order; the one-image rule; the Panel split's outside-math condition; each
    math-placement rule and location; the `\$` escape; the link-on-a-math-line rule; `check_math`
    called for every span; its ASCII check; one-line problems; each `slide_numbers` step (sign,
    exponent, sub/superscript removal, link text) against the known-answer table; tracing against
    Result only instead of Result or Conclusion; the scope-required rule; the slide seed rule;
    each trigger normalisation.
  - **8b, plan and math.** Each inline form; the title split; the image naming; `figure` sizes
    from IHDR; the caption as `alt`; `style` from `ROLE_STYLE`; the date format; each notes block
    and its condition; `render_math_line`'s font refusal and role check; italic runs as
    `\mathit`; stale-image removal limited to `deck/*.png`; atomic plan and image writes.
  - **8b1b, figure rule.** Each `no_figure` lint check (missing entry, unknown title, entry on
    an item with a figure, blank reason, duplicate); each metadata validation branch. Done:
    16 of 16 mutants killed, including the recorded `no_figure` and an absent `no_figure`.
  - **8b2, lint and plan.** Each `math_symbols` step against the known-answer table (tokens
    before atoms, each rewrite, the unknown-command problem, the unit rule's "after a number"
    condition, `\mu` prefix, `\Delta` joining, digit-superscript drop and the `R^2` exception,
    `\pi` exclusion, the canonical subscript braces, reading inside `\frac`, `\sqrt` and bare
    groups, the power-superscript rule and `r_2^2`, the operator non-symbols, the bad accent
    argument); the term-line wrap refusal; the citation-year exemption; coverage over each location (Key, Panel,
    Scope, Equation, Terms meanings) and per item; the head taken from the first atom and the
    no-atom head; the defined-twice check; each Terms entry form, the empty entry and the
    code-span `: `; the plain-text symbol rule and each location; Terms and Equation in the
    trigger and seed scans; Terms tracing outside math; the 8-entry and 14-word caps; the panel
    lower bound; the `**Equation:**`-requires-`**Terms:**` check; `definitions` set only with
    Terms; each `builds` list and edge case; the definitions, `EQUATION` and `NO FIGURE` notes
    blocks and their conditions; `TERMS_WIDTH_IN`. Done: 67 of 68 mutants killed, two of them
    after the rejected-entry test was made to name each fault; the survivor (a `no_figure`
    reason on an item with a figure) is unreachable, because the lint rejects that entry.
  - **8b2, plan.** The plan's `no_figure` field and `figure` `null` for a `no_figure` item.
  - **8c, compare.** Each `compare_deck` rule, including the definitions slide's position, title,
    links and pictures and each `builds` check (name, order, click, entrance, effect, duration
    tolerance); each malformed-input branch, including malformed `builds` rows; CR, CRLF and U+000B
    normalisation in the notes compare; extra slides reported, not failed.
  - **8d, build.** The preflight checks; the temporary-deck removal; the `.pptx` suffix; the
    timeouts; `make_deck.js` not overwritten; `shell=False`, `NODE_PATH` and the `which` checks.
  - **8e, metadata.** Each new `outputs` entry; each `tool_versions` key and the name-record
    fallback; `deck_style` dirty with an untracked file and clean with an ignored one; the unborn
    repo; `deck_style` validation; each `run-copy` check; the vault-dirty helper exclusion.
  - **8f, command.** On a copy of the command file, deleting each new anchor ("each click add one
    line", "figure's labels", "`no_figure` entry", "Step 3's file list", `**Terms:**`, "result
    PRs") and reintroducing `**Symbols:**` each fail `tests/test_weekly_report_command.py`.
- [x] 8.11 Round-13 fixes (review-reconciliation.md, Round 13). Each commit writes its tests
  first and watches them fail, updates the spec in the same commit, and records its mutation
  list in the PR description.
  - [x] 8.11a Identities read at run time (`968ce0a`).
  - [x] 8.11b Lint: empty labels, bullets and Also parts; control characters; a link in the
    claim or with empty text; `## Next` with no bullets; the claim traced; digit groups,
    dashes before a digit and leading-dot decimals in `slide_numbers`.
  - [x] 8.11c Math images: wrap width less the pads; over-wide lines refused; render inside
    `rcParamsDefault`; checks before any write, images swapped in from a temporary folder.
  - [x] 8.11d (`e9c2602`; helper vault `cf0130f`) Plan `layout` block; helper: layout check, `extraSlides`, plan shape check,
    `image-size` dropped, comments (vault commit, after the user approves its diff).
  - [x] 8.11e Build: `jszip` and Node 22 in the preflight; `_node_error`; `make_deck.js` helper
    check; helper temp cleanup; timeout message. `tool_versions` also records `jszip` (listed
    under 8.11g, done here with the preflight).
  - [x] 8.11f Compare: slide body text and media hashes; `entrance` type test; recapture
    `observed.json`. The helper names the `scope` and `equation` shapes (vault commit
    `7b8ea60`, not pushed).
  - [x] 8.11g Metadata: build stamp; `jszip` version; `not installed` refused when a deck
    exists. `deck` writes `build.json` (file hashes, deck-time tool versions and helper
    state); `metadata` checks it, records its tool versions and refuses a changed helper.
  - [x] 8.11h Opt-in end-to-end test (`tests/test_weekly_report_e2e.py`, run with
    `WEEKLY_REPORT_DECK_STYLE`) and a Calibri math test (skipped without Calibri).
- [x] 8.12 Round-14 fixes (review-reconciliation.md, Round 14). Same rules as 8.11.
  - [x] 8.12a (`57df2b4`) Merge `main`; resolve `openspec/project.md`; CI green.
  - [x] 8.12b One XML-character check: lint for report lines and every spec string that
    reaches the plan; a last refusal in `build_plan`.
  - [x] 8.12c `slide_numbers` signs: spaces, braces and thin spaces between a sign and a digit
    in math; more dash characters; a dash and space before a digit; a math span ending in a sign
    before a digit.
  - [x] 8.12d One "has a visible character" test for labels, bullets, parts, link text and
    the claim (b, c and d in one commit: one lint module and test file).
  - [x] 8.12e Atomic image swap: old images moved aside and restored on failure.
  - [x] 8.12f Build stamp records the spec's sha256 and the mosquito-cfd commit and dirty
    state; `metadata` refuses a change in either. `deck` gains `--repo` (default: this
    checkout, as for `metadata`).
  - [x] 8.12g (helper vault `0a3fc77`, not pushed) Deck check: pictures mapped to shapes by media hash; title, closing title,
    byline, footer and link text compared; fonts required to be Calibri. Helper names the byline
    and footer shapes (vault commit, after the user approves its diff); recapture `observed.json`.
  - [x] 8.12h (helper vault `0a3fc77`, with 8.12g) Helper awaits `extraSlides` (vault commit, after the user approves its diff).
- [x] 8.13 Round-15 fixes (review-reconciliation.md, Round 15). Same rules as 8.11.
  - [x] 8.13a Signs: the lint refuses `-` or U+2212 then a space before a digit outside math;
    in math, spacing commands before a sign are skipped and a prime or `\%` ends an operand;
    `\lt`, `\gt` count as relations; known-answer rows for every rule the spec states.
  - [x] 8.13b `has_visible`: the Hangul fillers, U+2800 and U+FFFC draw nothing; a combining-mark
    row (a and b in one commit: one lint module and test file).
  - [x] 8.13c `compare_media` reports malformed deck XML as a `media:` problem.
  - [x] 8.13d A failed restore names the folder holding the old images in the error message,
    and each old image is put back on its own; a failed-swap test with shared names (c and d in
    one commit).
  - [x] 8.13e `deck` drops `--repo`: `build.json` records the checkout of the imported
    `mosquito_cfd` package.
- [x] 8.14 Round-16 fixes (review-reconciliation.md, Round 16). Same rules as 8.11.
  - [x] 8.14a Signs outside math: any space but a newline counts as the gap of a spaced minus
    and of a range; an invisible format character (Unicode Cf) in slide text is refused; a sign
    at the end of one span with its digit at the start of the next (emphasis, math, link, code)
    is refused, also after a math span ending in a sign.
  - [x] 8.14b Signs in math: `~`, `\/`, `\>` and `\enspace` count as spacing; the text before a
    sign is read right to left with spacing skipped, so `= \quad - 1.2` keeps its sign (round 17
    found two scans still quadratic: 8.15a); `!` ends an operand; a unary sign before a bracket, group or command and
    then a digit is refused; rows for every mutant round 16 found alive (a and b in one commit).
  - [x] 8.14c A failed swap reports a new image it could not delete apart from an old image it
    could not put back, and keeps the aside folder only for the latter; tests for the interrupt
    note, each restore error and the chained cause.
  - [x] 8.14d `compare_media` reports a part with an unknown encoding or corrupt compressed data
    as a `media:` problem (c and d in one commit).
  - [x] 8.14e `deck` refuses unless the imported `mosquito_cfd` files are tracked by their
    checkout and that checkout is the script's own; `metadata --repo` defaults to it.
- [x] 8.15 Round-17 fixes (review-reconciliation.md, Round 17), the last fix round: no more
  `/review-pr` rounds follow. Same rules as 8.11. The check is a re-run of every round-17
  reproduction plus a mutation run of each commit.
  - [x] 8.15a Signs refused by default (R17-B1, I1). After `slide_numbers` has read a line, any
    `-` or U+2212 it did not attach to a number is refused when a digit follows with only
    non-content between them: spaces, Unicode Cf and blank-looking characters, combining marks,
    `*`, backticks, `$`, braces, brackets, bars and commands other than function commands. The
    exemptions are subtraction (the sign follows an operand, spacing skipped), ranges (a digit,
    or a digit and one space, before the sign) and function commands (`\ln`, `\log`, `\exp`,
    `\sin`, `\cos`, `\tan`, `\sqrt`, `\max`, `\min` and the others of that kind in the math
    allowlist), so `$-\ln 2$`, `$-\sin 30$`, `$-\sqrt{2}$` and `$-\log_{10} 2$` pass. `\frac`
    is not a function command: `-\frac{1}{2}` stays refused, with advice to put the sign in the
    numerator, `\frac{-1}{2}`. Every round-17 input is refused and every accepted row still
    passes. `in_code` walks the sorted spans with a pointer and `_binary_sign_at` looks back
    over the letter run only, so both scans are linear, checked with the round-17 timing probes.
    Done with three additions: the segments of `_sign_problems` are joined once (`+=` on a
    string in a list was quadratic); a command that takes an argument (`\mathrm`, `\frac`,
    `\left` and the like) or an opening delimiter (`\left|`, `\lvert`, `\langle`) is not an
    operand, so `$C_L = \mathrm{-}\,1.2$` and `$\left| - 1.2 \right|$` read `-1.2`; and math
    spacing in a later math span counts as a gap (`-$~1.2$` is refused). Known and left: a
    bare `$| - 1.2 |$` reads as a subtraction, and dashes outside the listed set (U+2015 and
    the like) are not read as signs (#285).
  - [x] 8.15b `_code_checkout` also requires `scripts/weekly_report.py` and
    `scripts/weekly_report_deck_check.ps1` to be tracked by git in the checkout
    (`ls-files --error-unmatch`, relative to its top); a spec line and a test with a script copy
    in a gitignored folder.
    Done: `ls-files` runs in the running script's `scripts` folder with the bare names, so a
    copy under an ignored folder is checked as itself, not as the tracked original, and git
    resolves the path (a `\\?\`-prefixed path broke `relative_to` in the first version, a
    `ValueError` in place of the refusal); each of the two scripts is checked.
- [x] 8.10 Review. Run `/review-pr` rounds on #257 as before, and give the reviewers the vault
  helper's path and commit to review with the repo code. Blocking findings in the helper block
  marking #257 ready, like the repo code.
  Closed after round 17: 8.15 was the last fix round, checked by re-running the round-17
  reproductions and by mutation runs (8.15a 46/46, 8.15b 8/8); no further review rounds.

## 6. Acceptance and verification (before merging PR 2)

- [x] 6.1 Acceptance run, after section 8, with real data for the 2026-12-07 meeting (window
  2026-11-30 to 2026-12-07). Start from the hand draft of 2026-12-07 (`report.md`,
  `scripts/re_k.py` and `figures/re_k.png`) and the first attempt's revised draft. Both were made
  in a session scratchpad and were copied (uncommitted) to the vault folder
  `weekly-reports-drafts/2026-12-07/` (`handdraft/` and `acceptance-attempt-1/`, which also holds
  the eight rejected slide renders).

  **First attempt, 2026-12-08, with the python-pptx deck (section 7): failed the user's deck
  check.** `lint` returned no problems; `deck` wrote 8 slides with STIX Two Text installed;
  `metadata` passed; the COM check matched one click effect per bullet on every slide, with notes
  on every slide and STIX Two Text on every run. In Slide Show the user rejected the deck: `Re_P`
  showed as underscores, the bullets were crowded at the top with the bottom half empty, the
  title slide said "end day excluded", there were too many slides, and it was hard to read and
  follow. Nothing was committed in the scratch vault; the commit-gate stop tests and the port
  issue draft were not reached. This led to section 8. The run also found that a `run` reference
  could not cite a run recorded only on the cluster share or a lab machine (now `run-copy`), and
  that runs launched on the meeting day fall in the next week's window (design D8).

  **Second attempt, after section 8 (rules of 2026-12-09):** as below, with these changes:
  - **Scratch repo.** It also holds a copy of the committed `deck-style/` helper, committed in
    the scratch repo, so `deck` finds it at the scratch root.
  - **Content.** Rewrite the draft to the new grammar: an item slide per item, with a
    definitions slide before each item whose slide lines hold math; a figure on every item
    (#255's and #226's own figures, the Re–k figure, and a generated figure or a `no_figure`
    reason for #242); the surrogate comparison bench (#224) as its own item, not an Also part;
    sentence panels; math in `$…$` on the slide labels; and the notes labels unchanged in
    substance. Include at least one `run-copy` reference (a run recorded only on the cluster
    share or gh-04), so the expected set holds `runs/<name>.json`.
  - **Helper commit flow.** Make one small helper change during the run and commit it through
    the helper's own gate (`deck-style:` commit, only helper paths staged, no `node_modules/`),
    then rebuild.
  - **Scratch repo.** It is not the real vault and has one initial commit. `--reports-dir` is a
    subdirectory of it (`<scratch root>/weekly-reports`), so the root-relative expected set is
    exercised.
  - **Figures.** Generated, or reused with `provisional_pr`, because the branch HEAD is not
    `origin/main`. Rewrite the `re_k` script to use `report_style()` and to plot the corpus as
    its 9 distinct (Re_P, k) points, labelled "27 configurations (α₀ does not enter)", not as a
    filled box: two corners of the box are not in the corpus.
  - **Content.** Cut every item to the caps without dropping a qualifier. Item 2 names male
    *Culex quinquefasciatus* as the species Bomphrey et al. 2017 measured, and says "a
    half-amplitude of 19.5°", compared with our smallest `$\phi_0 = 35^\circ$` (φ₀ defined in
    Terms; as plain text on a slide line it would fail the plain-text symbol rule), never "φ₀ of
    19.5°": φ₀
    names our configuration parameter, not a measured Culex value (the spec's panel example).
    Item 1 has a `**Defined:**` line that names Re_P as Definition P and k as Definition L, and
    says that Re_P differs from Re_L.

  Record each of these in the PR 2 description:
  - the command stopped before committing and before filing any issue;
  - `lint` passed;
  - the report has at most 5 items, every PR link, no excluded PRs, jargon explained, and a
    `**Defined:**` line wherever the trigger fires;
  - `deck` wrote `report.pptx` through the helper, and `compare_deck` returned no problems;
  - the preview images were looked at;
  - every item has a figure or a `no_figure` reason, and each reason was listed at the review
    gate;
  - every item with math has a definitions slide, and the lint's coverage check passed with no
    symbol written as plain text;
  - #224 is an item;
  - in Slide Show each click revealed one line in reading order, and the read-back `builds`
    matched the plan (Fade, 0.3 s);
  - the user confirmed the Deck Check Before Approval items, and the command's summary records
    the answer;
  - after the OK, `git -C <scratch root> show --name-only --format= HEAD` lists exactly the
    expected files, with `report.pptx`, `deck.json`, `make_deck.js` and the `deck/` images, and
    nothing was pushed;
  - with the helper edited and uncommitted, the command stops at Vault Commit Gate step 4 (step 5 since the gate gained its helper step);
  - the command handed the deck to the user and called no Google Docs or Drive tool;
  - with a file staged in the scratch repo, the command stops at Vault Commit Gate step 2;
  - a stray file in the folder makes the command stop at step 5 (now step 6);
  - a port issue is drafted and shown, and `gh issue create` is not run without an OK. Decline
    it during the run;
  - step 7's (now step 8's) difference path and undo are deliberately not exercised. They are covered only by
    the text pin (5.2 and 7.8).

  The first real report runs from `main` after the merge.

  **Second attempt, 2026-12-17, from branch head `90280a8`: passed.** Scratch repo: one initial
  commit holding the helper at `0a3fc77` (from `git archive`, with `node_modules/` copied and
  ignored); `--reports-dir` was `<scratch root>/weekly-reports`.
  - **Window and classify.** `init` gave 2026-11-30 to 2026-12-07 (`fallback_7d`). `classify`
    included 8 merged PRs and excluded 14 (5 proposals, 7 archives, 2 docs-only); none of the 3
    open PRs was updated in the window.
  - **Content.** Five items (#231, #242, #255, #226, #224), each with its PR link and a
    generated figure, so no `no_figure` entry; #224 is an item; #232, #246, #227 and #257 are in
    Also; no excluded PR appears; `**Defined:**` lines on #231, #226 and #224. #255 cites the
    run-copy `runs/probe_R3_val.json` (sha256 `653e521d…`, copied from gh-04 and checked
    identical there): the first far-field probe started on the meeting day, after the window.
  - **Lint.** The first `lint` refused the #255 Result (34 words; 75 for Why, Result and
    Conclusion); after a cut it printed `{"problems": []}`.
  - **Deck.** `deck` wrote `report.pptx` through the helper with no problem from the comparison
    with the plan (text, notes on all 12 slides, builds); `metadata` passed. All 12 preview
    images were looked at.
  - **Review gate.** The user opened the deck in Slide Show and, instead of answering the 8
    questions one by one, raised three findings, then chose to go on without revising this
    deck (a past week, not presented): (1) the #255 scope "no runs in this window" is jargon;
    (2) the #226 panel "each beat still changes lift almost as much as the beat before" holds
    only for the coarse 55° run, while the fine 55° run has one of the smallest lift steps at
    beat 8, so the sentence reads as contradicting the graph; (3) the #226 figure plots only
    CF_z steps, while the verdict rests on the pre-registered bound over six coefficients, so a
    reader sees every point below 1% and cannot tell why four runs are not settled. None of
    these can be caught by the lint or the comparison with the plan; only the review gate
    catches them. Seen in the preview, not fixed: the boxes figure's `y: periodic` label sits
    on its dashed line, and Also bullets split at semicolons start in lower case.
  - **Staged file.** With a file staged in the scratch repo, the gate stopped at step 2 and left
    it staged.
  - **Helper edit and helper commit.** With a one-line README edit in `deck-style/`, the gate
    stopped at step 5 (helper `dirty: true`, recorded `false`). After the user approved the
    diff, the helper's own flow committed it as `deck-style: …` (`77402cc`, only
    `deck-style/README.md` staged, no `node_modules/`). `metadata` then refused the old build
    ("run deck again to rebuild the deck"); `deck` and `metadata` were rerun, and the 12 new
    previews were pixel-identical to the reviewed ones.
  - **Stray file.** With `stray.txt` in the folder, step 6 named it as the only difference from
    the expected set and unstaged the folder.
  - **Commit.** Steps 1 to 8 ran in order; `weekly-report: 2026-12-07` (`6ca5e8c`) holds exactly
    the 36 expected files (`report.md`, `deck.json`, `make_deck.js`, `report.pptx`,
    `build.json`, `.gitattributes`, `metadata.json`, 18 `deck/` images, 5 figures, 5 scripts and
    the run copy), checked with `git show -z --name-only`. Nothing was pushed (the scratch repo
    has no remote).
  - **Port issue.** A port issue for the Re–k figure (`advances #217`) was drafted and shown;
    the user declined it and `gh issue create` was not run. No Google Docs or Drive tool was
    called.
  - **Not exercised:** step 4's metadata refresh (HEAD matched), and step 8's difference path
    and undo (covered by the text pin, 5.2 and 7.8).
- [x] 6.2 On Windows:
  - run the CLI with the command file's `--reports-dir` example and `--date 2026-12-07`;
  - run `deck` on a scratch folder whose path has spaces;
  - run `deck` again while `report.pptx` is open in PowerPoint. Record the nonzero exit and the
    unchanged bytes;
  - run `classify` on a non-ASCII title;
  - run the deck golden-structure and determinism tests, and the metadata byte tests, natively.

  (First done for the HTML version. Rerun after section 7.)
  Rerun 2026-12-07 at 6a516de: `deck` with the real STIX Two Text files as `--glyph-font` on a
  folder whose path has spaces wrote the deck and a percent-encoded link; with `report.pptx`
  open read-write in PowerPoint, `deck` exited 1 with one stderr line naming `report.pptx`
  (WinError 5), the bytes were unchanged and no temporary file was left; `classify` printed
  `ω_peak` unchanged; `window` with the Step 1 example gave 2026-11-30 to 2026-12-07,
  `fallback_7d`. The deck tests and metadata byte tests passed natively (6.4).
- [x] 6.3 Run the weekly-report test files under WSL with a separate uv venv, from a WSL-native
  clone, so that the history-pin test can run git. Record whether `fonts-stix` is installed there.
  (First done for the HTML version. Rerun after section 7.) Rerun 2026-12-07 at 6a516de: 398
  passed under WSL with the history pin deselected (Linux git cannot follow the Windows gitdir
  pointer; CI runs the pin and passed); `fonts-stix` is not installed there.
- [x] 6.4 Run CI's exact steps locally (first done for the HTML version; rerun after section 7).
  Rerun 2026-12-07 at 6a516de: `uv lock --check` and `uv sync --frozen --group viz` pass; 5157
  passed, 48 skipped, 22 deselected, 1 failed. The failure is
  `test_provision_dies_on_wing_vertex_hash_mismatch` ("sha256sum must be on PATH"): PowerShell's
  PATH lacks Git's `usr\bin`; with it on PATH the test passes, and CI passed on every commit.
  The 48 skips are pre-existing environment skips, none from this change. Ruff check and format
  pass on CI's path list; `openspec validate --strict` passes; no `markdown` import remains; every
  fixture is tracked. The steps:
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
- [x] 6.6 Rerun 6.2–6.4 after section 8:
  - on Windows: `deck` on a folder whose path has spaces; again while `report.pptx` is open in
    PowerPoint (nonzero exit, bytes unchanged, no temporary file); again while another
    presentation is open (it stays open); the golden plan test natively (no backslash in
    `figure.file` or the notes);
  - the weekly-report tests under WSL, recording whether Calibri resolves there (if it does, the
    WSL run is not a CI proxy);
  - CI's exact steps locally: `uv lock --check`; `uv sync --frozen --group viz`; the test command
    with `-rs`, confirming that "Calibri accepted where installed" PASSED locally and SKIPPED in
    PR 2's CI log, and every stand-in test PASSED in both; ruff; `openspec validate --strict`;
    `git ls-files tests/fixtures/weekly_report` lists `deck.json`, `observed.json` and the
    README and no charmap; `rg -n "^\s*(import|from)\s+(pptx|lxml)\b" src scripts tests` and
    `rg -n "python-pptx|xlsxwriter" pyproject.toml` return nothing.
  Done 2026-12-17 at `443fe60` (helper `0a3fc77`, Node v22.17.1):
  - Windows, in a scratch vault whose path and reports folder both have spaces: `deck` exits 0,
    the plan equals the golden one, the URI is percent-encoded and the PowerPoint read-back
    runs. With `report.pptx` open in PowerPoint, `deck` exits 1 ("cannot replace … (is it open
    in PowerPoint?)"), the bytes are unchanged and no temporary file is left. With another
    presentation open, `deck` exits 0 and that presentation stays open. The golden plan,
    plan-bytes and no-machine-path tests pass natively.
  - WSL (separate uv venv): Calibri does not resolve there, so the WSL run stands in for CI.
    1308 passed, 7 skipped (Windows-only, Calibri, the opt-in end-to-end tests, the history pin
    with no git directory), 1 failed: `test_code_checkout_of_this_run_is_this_repository`,
    because Linux git cannot follow this Windows worktree's `C:/` gitdir pointer; CI runs it.
  - CI's steps locally: `uv lock --check` and `uv sync --frozen --group viz --group fly` pass;
    `pytest -m "not gpu" -rs`: 8902 passed, 57 skipped, 22 deselected, 0 failed. "Calibri
    accepted where installed" and the Calibri math test PASSED locally and are SKIPPED in CI
    run 50147285610; every stand-in test PASSED in both. Ruff check and format pass on CI's
    path list; `openspec validate --strict` passes; `git ls-files tests/fixtures/weekly_report`
    lists `deck.json`, `observed.json` and the README and no charmap; the `pptx`/`lxml` import
    and `python-pptx`/`xlsxwriter` searches return nothing.
  - Before the local run, 12 clean files of this worktree still had CRLF from before `main`'s
    `eol=lf` attribute, which failed 49 frozen-pin tests; a fresh checkout of the 12 fixed it
    (the same tests pass on a clean `main` checkout).
- [x] 6.5 Reconcile the implementation against this proposal (new-feature step 9).
  - Update the PR description with:
    - a "How to review" section, listing the commits in order and naming the HTML-era and
      python-pptx-era commits the house-style deck supersedes;
    - 5ddd053 as the last HTML version, and `cddb63a` as the last python-pptx version;
    - the vault helper's commit and its `package-lock.json` sha256, for the reviewers;
    - "review the final tree, not the history": the net diff stat against `main`, and the files
      added and later deleted within the PR;
    - a note that the squash body contains superseded steps.
  - Run `/pre-merge-check`.
  - Mark #257 ready, and let the user merge it with GitHub's default squash body.
  - The archive PR follows.
  - Done: the PR description was rewritten (Summary, How to review, Test plan), `/pre-merge-check` ran (see 6.6), #257 was marked ready once CI was green on `eb0a514`, and it merged as `c10ea1c`.
