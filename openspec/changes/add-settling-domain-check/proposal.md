# Proposal: add-settling-domain-check

Advances #204. Follows #192 (`add-settled-beat-corpus`, archived 2026-11-30, decision `stop`).
Related: #205 (no faithful restart); #217 (sourced *A. coluzzii* numbers, merged in #231; it did
not change the corpus kinematics or decks); #142 (kinematics fix, on hold).

## Why

#192's settling check ended in `stop` (`examples/settling_check/DECISION.md`):
- `s35_f085_p30` contracts too slowly;
- `s55_f115_p30` is not contracting;
- `s55`'s coarse and fine runs disagree.

The domain is small: slip walls 4 units below the hinge, outflow 1.5 units past the tip, and a
span period of 4. `s55`'s drift may be a domain effect, a grid effect, or variation from cycle to
cycle that an open domain would show too. The corpus strategy depends on which:
- **(a)** regenerate with more beats, in the current domain or a deeper one;
- **(b)** keep the 2-beat corpora with a documented caveat.

## What changes

A small, pre-registered study on the **coarse grid only**, on gh-04, in
`examples/settling_check_domain/`. The #192 files are not edited.

**Runs**, 12 beats each, with #192's coarse image and dx = 0.125 on every axis:

| domain | size (cells) | hinge | configs |
|---|---|---|---|
| `current` | 8×4×8 (64×32×64) | (4, 0.5, 4) | `s35_f085_p30`, `s45_f100_p30`, `s55_f115_p30` |
| `large` | 16×8×24 (128×64×192) | (8, 0.5, 18) | `s35_f085_p30`, `s45_f100_p30`, `s55_f115_p30` |
| `zonly` | 8×4×24 (64×32×192) | (4, 0.5, 18) | `s55_f115_p30` (attribution, reported only) |

Also run: a 400-step C1 control in the current domain (the first launch), and a 400-step
probe of the large domain, which measures cost before any long run.

**Why z = 24.** #192's own plotfiles give a measured wake-front speed (`design.md` Context).
- It puts `s55`'s downwash at a wall 10 units down at about beat 7–10, inside the beats the rule
  judges.
- A wall 18 units down it reaches at about beat 13–20.
- The study flags any large run whose front gets close to the wall before beat 12.

**Field output.** The long runs and the probe write the same output, chosen for later
visualization and the field surrogates:
- 20 plotfiles per beat, triggered by time so they are locked to phase. They match #192's
  frames.
- `avg_pressure` added to the plotfiles (F3 decision, 2026-10-15). It is registered in the
  pinned IAMReX.
- One checkpoint per beat.

C1 keeps #192's control deck byte for byte.

**Outcome.** The rule is pre-registered in `design.md` D3 and lands in `PREREGISTRATION.md`
before any run. In brief:
- it reuses #192's settling rule unchanged, per run, and compares each configuration's current
  and large runs;
- **settling that happens only in the confined domain** ("confinement-assisted") keeps the
  2-beat corpora;
- **a current-domain regeneration** also requires both domains to settle to the same state, within
  1% of peak at beat 12;
- **the outcome** is one of `regenerate_current_domain_needs_cost_approval`,
  `regenerate_large_domain_needs_cost_approval`, `keep_two_beat_corpora` or `stop`;
- a beat count comes from the coarse grid, so a regeneration must confirm it on the fine grid.

**Reported, not gated:**
- the near-wing field difference between domains;
- the wake-front arrival at fixed depths, measured;
- the z-only attribution;
- the measured cost and the projected corpus cost.

**Controls** (`design.md` D4):
- **C1** and **C3**, as in #192.
- **C5** (new): every current-domain run reproduces #192's 8-beat run over beats 1–8.
- **C4** on every long run and the probe.
- The larger domains are covered by static deck checks in CI.

**Tooling** (`design.md` D2). It reuses `settling.py`'s public functions unchanged, and
`record_settling_run.py launch` unchanged. It adds:
- a gated `settling_domain.py`: constants, rule, records and precedence;
- an ungated `settling_domain_report.py`: diagnostics;
- `scripts/record_domain_run.py`, which writes records outside the checkout;
- the report and figure scripts.

**Delivery:** PR 1 (tooling, merged before any run) → runs → PR 2 (results) → archive
(`design.md` D1).

## Cost

| item | estimate (`design.md` D7) |
|---|---|
| gh-04 compute | ≈1.9 h in the current domain; ≈22 h in the large domain (if cost scales with the cell count; the probe measures it); ≈1.6 h in the z-only domain |
| disk | ≈110 GB, one copy on `Z:` |

## Impact

- **Specs:** `force-surrogate` gains eight requirements. None change.
- **New code:**
  - `src/mosquito_cfd/force_surrogate/{settling_domain,settling_domain_report,settling_domain_figure}.py`;
  - `scripts/{record_domain_run,check_domain_settling,make_domain_figure,make_wake_front_figure}.py`;
  - `examples/settling_check_domain/` (decks, manifests, `PREREGISTRATION.md`, `README.md`,
    `generate_decks.py`);
  - `tests/test_settling_domain*.py`;
  - `examples/settling_check_domain/wake_front_192.json` and `wake_front_192.png` (with sidecars):
    the measured wake front of #192's coarse runs that motivated z = 24, from
    `scripts/make_wake_front_figure.py`. The tests use the JSON as the wake known answer.
- **Changed:**
  - `.github/workflows/ci.yml` (ruff paths);
  - `.gitignore`;
  - `openspec/project.md` (structure tree, lint paths);
  - `docs/field_surrogate/roadmap.md` (`avg_pressure` and corpus-status lines);
  - `docs/CHANGELOG.md`;
  - one pointer in `examples/settling_check/DECISION.md`, which is not pinned.
  - PR 2 also edits `docs/future-work.md` where the result changes a statement.
- **Not touched:** `settling.py`, #192's `PREREGISTRATION.md` and `generate_decks.py` (pinned by
  #192's records), `settling_figure.py`, and the committed corpora.
- **Hardware:** gh-04 only. This workstation's GPU is not used.
- **Parallel work:** from PR 1's merge until PR 2's, no other change may touch the study's gated
  files, `settling.py`, #192's pinned files, or the corpus decks under
  `examples/prelim_sweep/inputs/` (`design.md` D1). The active `fix-mosquito-anchor-claims`
  change shares six doc files with this one; D1 says how the two coexist.

## Limitations

- **Coarse only.** The study cannot separate the domain from the grid.
- **The deeper domain has more room, but it is still a box.** The upper wall moves from 4 to 6
  units above the hinge, the span period from 4 to 8, and the x outflow from 1.5 to 5.5 units
  past the tip.
- **These are the corpus kinematics,** not measured mosquito flight. #217 sourced the real values
  without changing the corpus. If a later change replaces the corpus kinematics (#142) or the
  deck's ν*, a regenerate outcome is re-scoped: its N applies to these kinematics.
