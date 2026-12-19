# Proposal: add-production-box-settling

Advances #204 and #192. Follows `decide-boundary-model` (#247, #248; archived in #265) and
`add-settled-beat-corpus` (#192; archived in #229). Replaces the design of draft PR #253, which is
to be closed unmerged after PR 1d, the last tooling PR; parts of its tooling are reused.

## Why

The surrogate corpus is made of CFD runs a few wingbeats long. #192 asked how many beats a run
needs before its forces stop changing from beat to beat (before it "settles"). It found that 8
beats were not enough for every configuration, in a box that has since been retired (#247, #248).
The replacement production box was checked against a much larger far-field box over 4 beats only.

Before the corpus is regenerated in the production box, we need to know three things:
- how many beats a run needs there;
- that the box stays within the pilot's 2% of the far field over those beats;
- that the box is not itself what makes the runs settle.

The pilot's 2% is the RMS force or moment difference over a beat, relative to the far-field
peak, after allowing for the far-field box's own error. The design's Context gives the numbers.

## What changes

A pre-registered **coarse-grid study** in a new directory `examples/production_settling/`:
16-beat runs of three corpus configurations in the production box and in far-field boxes of
three sizes, in the pilot's solver image. The spec has the runs and the rules; the design has the
reasons, the cost (about 54 h on gh-04 and 41 h for one cluster A40 run) and the disk (about
145–150 GB).

The study asks:
1. **Settling (gates):** the number of beats N, by #192's rule unchanged.
2. **Box over beats 1 to N (gates):** whether the production box stays within 2% of the far
   field. The far-field box's own error is measured per beat from the larger boxes.
3. **Settling not produced by the box (gates):** each configuration's far-field run must settle
   by beat N too.
4. **Attribution of `s55`'s drift (reported):** whether it is a box effect.

Controls: the first 4 beats of four runs must reproduce the pilot's runs (C5, gating); a noise run
(C3); a timestep flag (C4).

Outcomes: `control_failed`, `inadmissible`, `stop_not_settled`, `box_departs`, `box_assisted`,
`box_inconclusive`, or `settled` with N. **`settled` launches nothing**; it is one input to the
separate regeneration change. `box_inconclusive` is the expected outcome if N ≥ 8 (design D3,
"Feasibility"); review round 3 decided to run the study as designed, since its runs are data for
the regeneration change either way.

The production-box decks are new decks in the decided box. The far-field decks go in
`examples/production_settling/reference/`, which is added to list 2 (boundary-study decks) of
the coordinate-convention requirement "New flapping-wing decks use the decided box".

The tooling is `src/mosquito_cfd/benchmarks/production_settling.py` (gated) and
`production_settling_report.py`, driven by `scripts/production_settling.py`. It reuses the
#192 and pilot code without editing it. The run set is data, so later pilots (change 2's mosquito
reference point, the fly pilot) add decks and a pre-registration, not analysis code.

No breaking change. List 2 gains one row, by the delta to the requirement that closes it.

## Delivery

Each PR is pushed with the user's OK when its task sections are done; the next is rebased with
`git rebase --onto main <previous head>` after the previous squash-merges.

- **PR 0** (section 0): this change folder, the deck-rule delta, and the matching update to
  `tests/test_boundary_docs.py`. CI is green on its own.
- **PR 1a** (sections 1–2): pre-registration, constants, run table, decks, manifest and
  `protected --init`, the R3 workflow file, the `## Boundary model` table row and docs wording,
  the `.gitattributes` pins, the active-change predicate, the protected-files test, and the
  `cluster/argo/README.md` and `openspec/runai-dev-workflow.md` notes.
- **PR 1b-i** (section 3): beats, distances, K, ε\*, verdict.
- **PR 1b-ii** (section 4): outcome and controls. Split from PR 1b-i for review size; it is
  rebased with `git rebase --onto main <PR 1b-i head>` after PR 1b-i merges.
- **PR 1c** (section 5): launch, records, the pin closure, `pins.json` and `deviations.json`. The
  freeze starts when it merges.
- **PR 1d** (section 6): report, figures, decision tooling, `openspec/project.md`,
  `docs/CHANGELOG.md`. Merged before any run; then #253 is closed with a comment the user
  approves.
- **Runs** (section 7), each launch with the user's explicit go-ahead: the probe, then the gh-04
  runs and the cluster run (/submit-cluster-sweep). Raw data: one copy on `Z:`.
- **PR 2** (section 8): results, `DECISION.md`, docs updates, `docs/CHANGELOG.md` entry, and the
  R3 retry window corrected to 60 h under `deviations.json` (design D2, "Why 60 h instead of
  18 h"). After it
  merges, comments on #192, #204, #197 and #222. No spec text depends on the outcome; a change to
  "Decided boundary model" belongs to the regeneration change.
- **Archive PR** (section 9).

## Not in this change

- **Corpus regeneration.** A separate change, gated on this outcome and on the kinematics
  decisions (change 2: ν\* as a deck parameter and the reference point; #142).
- **A fine-grid run.** Confirming N on the fine grid belongs to the regeneration change.
- **Other kinematics.** N holds for the three p30 configurations at ν\* = 0.115. The regeneration
  change confirms N for pitch 45 and 60; change 2 and the fly pilot confirm their own.
- **An R4 run.** A larger reference for late beats (about 140 h, multi-GPU) is a possible
  follow-up after the study shows ρ past beat 4.
- **#253's wake-front figure and old-box runs.**

## Impact

- **New:**
  - `examples/production_settling/`: pre-registration, README, decks, reference decks, manifest,
    `pins.json`, `deviations.json`, `protected_deviations.json`, `cluster/R3_s55.yaml`; later
    `records/<run>.json`, data and the decision;
  - `src/mosquito_cfd/benchmarks/production_settling.py` and `production_settling_report.py`;
  - `scripts/production_settling.py`;
  - `tests/test_production_settling*.py` and `tests/fixtures/production_settling/`.
- **Specs:** new capability `production-box-settling`; `coordinate-convention` (MODIFIED "New
  flapping-wing decks use the decided box": one row in list 2).
- **Changed:**
  - `tests/test_boundary_docs.py`: `STUDY_PATHS`, and the deck-table test reads it;
  - `.gitattributes`: LF for `examples/production_settling/` and `docker/build-args.env` (a
    protected file, checked out with CRLF on Windows today); no conversion (`-text`) for
    `tests/fixtures/production_settling/`;
  - `cluster/argo/README.md`: the stale `maxDuration` line, plus a pointer to the R3 workflow
    file;
  - `openspec/runai-dev-workflow.md`: a note that the pilot's and this study's R3 run use
    `priorityClassName: high`, whose numeric value and preemptibility are not visible to the
    `argo-user` service account.
- **Docs:**
  - `docs/coordinate-convention.md`: in PR 1a the table row marked "(decided box)" and, if this
    change merges before change 2, the five sentences (about lines 303, 312, 315, 321, 344) that
    stop being true once a decided-box row exists, in the wording agreed with change 2; results in
    PR 2;
  - `docs/future-work.md`: PR 2, the passages on corpus length and domain at about lines 102–110,
    120, 265–273, 294–298 and 338, and the pointer to the regenerated corpus at line 128;
  - `openspec/project.md`: tree entries for `boundary_pilot/` and `production_settling/` (near
    line 41), and the `benchmarks/` lines 27 and 57;
  - `docs/CHANGELOG.md`.
- **Unchanged:**
  - `src/mosquito_cfd/force_surrogate/settling.py`, `boundary_pilot.py`,
    `boundary_pilot_report.py`;
  - every existing deck and corpus, `examples/settling_check/` and `examples/boundary_pilot/`;
  - the CI ruff paths: the new example folder holds no Python.
- **Hardware:** gh-04 (RTX A5000, 12 GiB arena); one cluster A40 run (32 GiB arena,
  `priorityClassName: high`, as the pilot's R3; preemptibility not verified).
