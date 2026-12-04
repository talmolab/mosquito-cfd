# run-metadata Specification

## Purpose
TBD - created by archiving change automate-run-metadata-capture. Update Purpose after archive.
## Requirements
### Requirement: final_time and timesteps are derived from the committed force CSV, never the deck's stop_time

The metadata generator SHALL read the committed force CSV's actual last data row and use its
`time` value for `timing.final_time`, and its **distinct-timestep count** for `timing.timesteps`. It
SHALL NOT use the deck's `stop_time`/`ns.stop_time` value for `final_time` under any circumstance,
since IB-particle CSVs systematically end exactly one `dt` short of `stop_time` (a pre-existing
writer convention, not a divergence signal).

**BREAKING**: `timing.timesteps` previously recorded the raw data-row count. When `ns.init_iter > 0`
the solver writes `1 + init_iter` rows at `iStep = 0`, so the raw row count exceeds the timestep
count and the field no longer means what its name says. It SHALL now be the count of distinct
`iStep` values. For a corpus generated without `init_iter` the two are identical, so previously
committed force-only metadata is unaffected. The raw row count SHALL remain available internally for
the pod-side cross-check (see "pod-reported row count is cross-validated against the CSV").

#### Scenario: CSV ends one dt short of stop_time

- **GIVEN** a config's committed force CSV whose last row has `iStep=4705, time=2.3525` and a
  deck with `stop_time=2.352941176`
- **WHEN** the generator assembles `run_metadata_<config>.json`
- **THEN** `timing.final_time` is `2.3525` (the CSV's last row) and `timing.timesteps` is `4706`
  (the distinct-timestep count), and neither value equals the deck's `stop_time`

#### Scenario: Initialization rows do not inflate the timestep count

- **GIVEN** a force CSV written with `ns.init_iter = 2`, carrying 4708 data rows of which three
  share `iStep = 0`
- **WHEN** the generator assembles metadata for that config
- **THEN** `timing.timesteps` is `4706`, the number of distinct `iStep` values
- **AND** it equals the configuration's manifest `max_step`

### Requirement: git commit is always recorded as a full 40-character SHA

The metadata generator SHALL source the git commit hash for its output from, in order of
precedence: (1) an explicit `--git-commit` override supplied by the caller, used verbatim after
validation and never consulting the pod's `git` block at all; otherwise (2) the pod-side
`run_metadata.json`'s `git.commit` field, verbatim (already a full SHA when present, produced by
`get_git_info()`). It SHALL NOT truncate, re-derive, or accept a hand-typed abbreviated hash as a
silent substitute in either path: an override that is not a full 40-character SHA SHALL be
rejected with a clear validation error, exactly as an invalid/missing pod-sourced value is today.

"Full 40-character SHA" SHALL mean that `mosquito_cfd._provenance.is_full_commit_sha(value)` is
true. That rule is defined in the `field-surrogate` capability, "Corpus snapshots carry run identity
and digest-pinned provenance". **BREAKING:** a trailing newline was accepted by the previous
`^…$` + `re.match` check and is now refused.

Each rejection of a `git` block, `git.commit` or `--git-commit` value SHALL be a `ValueError`
whatever the value's type, and its message SHALL contain the offending value's `repr`. An absent
key counts as `None` and reports as `None`. That covers:

- a `git` block that is absent, `null`, or not a JSON object (a list of `[key, value]` pairs
  included, which the old `dict(...)` coercion accepted);
- a `git.commit` or `--git-commit` value that is not a string.

A valid override SHALL be checked and returned before the pod's `git` block is read at all, so an
absent or `null` `git` block does not block it.

Loading a pod-side `run_metadata.json` whose top level is not a JSON object SHALL raise `ValueError`
naming the path (previously `AttributeError`). A missing file still raises `FileNotFoundError`.
Every other rejection of the file's contents SHALL also be exactly a `ValueError` labelled
`pod-side run_metadata.json <path>`: bytes that are not valid UTF-8, and JSON the parser refuses
with `ValueError` or `RecursionError` (nesting beyond the recursion limit, an integer beyond
Python's digit limit). See the `force-surrogate` capability, "Force-surrogate JSON files load
through one labelled loader".

#### Scenario: full SHA passes through unmodified when no override is supplied

- **GIVEN** a pod-side `run_metadata.json` with `git.commit` = a 40-character hex string, and no
  `--git-commit` override supplied
- **WHEN** the generator assembles the committed metadata file
- **THEN** the output's `git.commit` is the identical 40-character string

#### Scenario: a truncated pod-sourced commit is rejected

- **GIVEN** a pod-side `run_metadata.json` whose `git.commit` is a truncated (e.g. 7-character)
  string, and no `--git-commit` override supplied
- **WHEN** the generator attempts to assemble metadata
- **THEN** it raises a clear validation error naming the offending value, rather than passing it
  through

#### Scenario: a pod-side git block with no commit key at all is rejected absent an override

- **GIVEN** a pod-side `run_metadata.json` whose `git` block is
  `{"error": "git not available or not a repository"}` (the exact shape produced when the pod
  image has no `.git` directory at all), and no `--git-commit` override supplied
- **WHEN** the generator attempts to assemble metadata
- **THEN** it raises a clear validation error, rather than raising an unrelated `KeyError` or
  silently producing output with a missing/empty `git.commit`

#### Scenario: a manual override bypasses the pod value entirely

- **GIVEN** a pod-side `run_metadata.json` whose `git` block has no valid `commit` (e.g. the
  missing-key shape above), and a caller-supplied `--git-commit` equal to a valid 40-character SHA
- **WHEN** the generator assembles the committed metadata file
- **THEN** the output's `git.commit` is exactly the supplied override value, the output's `git`
  dict includes `"source": "cli-override"`, and the pod's own `git` block is never consulted (the
  generator does not raise even though that block has no valid commit)

#### Scenario: a malformed manual override is rejected

- **GIVEN** a caller-supplied `--git-commit` value that is not a full 40-character hex string
  (e.g. a truncated or non-hex value)
- **WHEN** the generator attempts to assemble metadata
- **THEN** it raises a clear validation error naming the offending override value, rather than
  passing it through or silently falling back to the pod's own value

#### Scenario: an uppercase or mixed-case override is rejected, matching existing validation

- **GIVEN** a caller-supplied `--git-commit` value that is 40 characters long but contains
  uppercase hex digits (e.g. all-uppercase)
- **WHEN** the generator attempts to assemble metadata
- **THEN** it raises a clear validation error, identically to how an uppercase pod-sourced
  `git.commit` is rejected today — case is not folded or normalized for either path

#### Scenario: a manual override wins even when the pod's own commit is valid

- **GIVEN** a pod-side `run_metadata.json` whose `git.commit` is already a valid, different
  40-character SHA, and a caller-supplied `--git-commit` equal to a different valid 40-character
  SHA
- **WHEN** the generator assembles the committed metadata file
- **THEN** the output's `git.commit` is exactly the supplied override value (not the pod's), and
  the output's `git` dict includes `"source": "cli-override"` — the override always takes
  precedence, whether or not the pod's own value happened to be valid

#### Scenario: a trailing newline is not a full SHA

- **GIVEN** a pod-side `git.commit` of `"a" * 40 + "\n"` with no override, and separately a
  `--git-commit` override of `"a" * 40 + "\n"`
- **WHEN** the generator attempts to assemble metadata
- **THEN** each raises exactly `ValueError` whose message contains `repr("a" * 40 + "\n")`, as for a
  truncated SHA

#### Scenario: a wrongly typed pod-side git block is a ValueError

- **GIVEN** pod metadata whose `git` is, in turn: absent, `null`, `["x"]`, `"abc"`,
  `[["commit", "a" * 40]]`, or `{"commit": 123}`
- **WHEN** `extract_git_info` (no override) processes each
- **THEN** each raises exactly `ValueError`, never `TypeError`, and the message contains the
  offending value's `repr`. The list of pairs is refused, not coerced to a dict.

#### Scenario: a wrongly typed override is a ValueError

- **GIVEN** a `--git-commit` override of `123`
- **WHEN** `resolve_git_info` processes it
- **THEN** it raises exactly `ValueError` whose message contains `123`

#### Scenario: a valid override never reads the pod's git block

- **GIVEN** pod metadata with `"git": null`, and separately pod metadata with no `git` key at all,
  each with a `--git-commit` override of `"b" * 40`
- **WHEN** `resolve_git_info` processes each
- **THEN** each returns `{"commit": "b" * 40, "source": "cli-override"}` without raising

#### Scenario: a pod-side file whose top level is not an object is a ValueError

- **GIVEN** pod-side `run_metadata.json` files holding `[]`, and holding `5`
- **WHEN** `load_pod_run_metadata` loads each
- **THEN** each raises exactly `ValueError` naming the path (never `AttributeError`); and a path that
  does not exist still raises `FileNotFoundError`

#### Scenario: an unparseable pod-side run_metadata.json is a labelled ValueError

- **GIVEN** a pod-side `run_metadata.json` nested 100000 levels deep, one holding a 5000-digit
  integer, and one of non-UTF-8 bytes
- **WHEN** `load_pod_run_metadata` reads each
- **THEN** each raises exactly `ValueError`. The first two messages begin
  `pod-side run_metadata.json <path> is not valid JSON: ` and the third begins
  `pod-side run_metadata.json <path> is not valid UTF-8: `.

### Requirement: docker image identity is a single unambiguous, digest-validated field

The metadata generator SHALL record the docker image identity under one field. That field SHALL be
validated through `validate_image_digest` to be a digest-pinned reference, as defined by
`mosquito_cfd._provenance.is_pinned_image_ref` (see the `force-surrogate` and `field-surrogate`
capabilities). That excludes:

- a 64-character hex run embedded within a longer hex sequence;
- a bare `sha256:<64 hex>` with no repository;
- text around the reference;
- surrounding whitespace;
- any non-string, including an absent key.

**BREAKING:** a bare digest was previously accepted. The field SHALL be recorded exactly as the pod
wrote it, never stripped. The generator SHALL NOT split image identity across two inconsistent
fields (a mutable tag under one key and the digest under another).

#### Scenario: digest-pinned image identity

- **GIVEN** a pod-side `run_metadata.json` whose `docker_image` is
  `ghcr.io/talmolab/mosquito-cfd@sha256:<64 hex>`
- **WHEN** the generator assembles the committed metadata file
- **THEN** exactly one field, named `docker_image`, carries the image identity, its value is the
  pod's string unchanged, and no separate mutable-tag field is present

#### Scenario: malformed digest is rejected

- **GIVEN** a pod-side `run_metadata.json` whose docker image field is not a digest-pinned
  reference (e.g. a bare tag like `ghcr.io/talmolab/mosquito-cfd:fp64`, a bare
  `sha256:<64 hex>` with no repository, a valid reference plus a trailing newline, a
  truncated/malformed digest, the integer `5`, `null`, or no `docker_image` key at all)
- **WHEN** the generator attempts to assemble metadata from it, both through `extract_docker_image`
  and end to end through `scripts/generate_run_metadata.py`'s `main()`
- **THEN** it raises exactly `ValueError` whose message contains the offending value's `repr` (an
  absent key reports as `None`), rather than passing the invalid identity through to the committed
  output, and the CLI writes no output file

#### Scenario: an overlong hex run is rejected, not truncated and accepted

- **GIVEN** a candidate digest of the form `sha256:` followed by 65 or more consecutive hex
  characters (one or more characters longer than a real SHA-256 digest)
- **WHEN** `validate_image_digest` checks it
- **THEN** it raises `ValueError` — the validator does not match only the first 64 characters of
  the hex run and silently accept the rest as valid

### Requirement: run context is structured, not free-text narrative, except for one optional notes field

The metadata generator SHALL derive `stability`, `arena_max_mib`, `node`, and `gpu_model` as
independent structured fields rather than composing a free-text narrative paragraph. An optional
`notes` field MAY be present for exceptional human commentary but SHALL NOT be required for a normal
run, and the generator SHALL produce a complete, valid metadata file when `notes` is omitted.

`stability` SHALL reflect the timestep behaviour the run **actually exhibited**, derived from the
run's observed timestep series compared against both the deck's declared `ns.fixed_dt` and the
sweep's nominal `fixed_dt`. It SHALL NOT be derived from the deck's declared value alone.

**BREAKING**: `stability` previously had exactly two forms, `stable_at_5e-4` and
`stable_at_<dt>_fallback`, and was a pure function of the deck's `fixed_dt`. Because `ns.cfl` can
limit the realized timestep below `ns.fixed_dt`, a deck-derived value cannot report a CFL-limited run
and will assert stability for a run that did not have it. Two values are therefore ADDED —
`cfl_limited_at_5e-4` and `cfl_limited_at_<dt>_fallback` — for runs in which any interior step fell
below the deck's declared `ns.fixed_dt`. The two existing values keep their exact current meaning for
runs that held their declared timestep. The new values deliberately do **not** begin with
`stable_at_`, so any consumer matching that prefix fails closed rather than silently accepting a
CFL-limited run; every such consumer SHALL be updated in the same change.

The observed timestep series SHALL be read from the run's `run.log` per-step `DT` output at full
precision, not by differencing the force CSV's `time` column. The CSV writes `time` at six
significant figures, which at `t ≈ 2` quantizes a differenced timestep to roughly ±2% of nominal and
can yield values above the `ns.fixed_dt` ceiling that the solver cannot have taken.

The final step SHALL be excluded from the comparison: the solver clamps its last step to land exactly
on `stop_time`, so a short final step is expected on a healthy run and is not evidence of
instability.

#### Scenario: Arena max parsed from run.log

- **GIVEN** a `run.log` containing an AMReX end-of-run report with a "The Arena" max-used line
  reporting `7998 MiB`
- **WHEN** the generator assembles the committed metadata file
- **THEN** `arena_max_mib` is `7998`, and no free-text field is required to convey this figure

#### Scenario: stability reflects a run that held its declared timestep

- **GIVEN** a config whose deck declares `ns.fixed_dt = 5e-4` and whose observed interior timesteps
  are all `5e-4`, and a second config whose deck declares the `2.5e-4` documented fallback and whose
  observed interior timesteps are all `2.5e-4`
- **WHEN** the generator assembles metadata for each
- **THEN** the first config's `stability` is `"stable_at_5e-4"` and the second's is
  `"stable_at_2.5e-4_fallback"`, with no separate hand-set flag read or required

#### Scenario: A CFL-limited run is not reported as stable

- **GIVEN** a config whose deck declares `ns.fixed_dt = 5e-4` but whose observed interior timesteps
  fall as low as `3.06e-4`
- **WHEN** the generator assembles metadata for that config
- **THEN** `stability` is `"cfl_limited_at_5e-4"`, not `"stable_at_5e-4"`
- **AND** the value does not begin with `stable_at_`, so a prefix-matching consumer fails closed

#### Scenario: A clamped final step is not mistaken for instability

- **GIVEN** a run whose interior timesteps are all `5e-4` and whose final step is `4.41e-4` because
  it was clamped to land on `stop_time`
- **WHEN** the generator assembles metadata for that config
- **THEN** `stability` is `"stable_at_5e-4"`

#### Scenario: notes omitted on a normal run

- **GIVEN** a run with no exceptional circumstances to document
- **WHEN** the generator assembles the committed metadata file without a `--notes` argument
- **THEN** the output is complete and valid with no `notes` key present (not an empty string)

### Requirement: pod-reported run status must be completed

The metadata generator SHALL refuse to assemble metadata when the pod-side `run_metadata.json`'s
reported `status` is not `"completed"`, rather than silently assembling a normalized file for a
failed or incomplete run.

#### Scenario: non-completed status is rejected

- **GIVEN** a pod-side `run_metadata.json` whose `status` field is `"failed"` (or any value other
  than `"completed"`)
- **WHEN** the generator attempts to assemble metadata for that config
- **THEN** it raises a clear error naming the offending status value, rather than producing a
  normalized `run_metadata_<config>.json` for a run that did not actually complete

### Requirement: deck identity is cross-validated against the pod's recorded hash and persisted in the output

The metadata generator SHALL compute a SHA256 hash of the `--deck` file actually supplied and
require it to match the pod-side `run_metadata.json`'s recorded `deck_sha256`, refusing to
assemble metadata on a mismatch or on a missing `deck_sha256`. The verified hash SHALL be
persisted in the assembled output (as `deck_sha256`) so deck identity remains auditable after the
pod-side artifacts (which are not committed) are cleaned up.

#### Scenario: mismatched deck is rejected

- **GIVEN** a `--deck` file whose SHA256 hash does not match the pod-side `run_metadata.json`'s
  recorded `deck_sha256`
- **WHEN** the generator attempts to assemble metadata
- **THEN** it raises a clear error naming both the computed and pod-recorded hashes, rather than
  silently trusting the supplied `--deck` file

#### Scenario: verified deck hash is persisted in the output

- **GIVEN** a `--deck` file whose hash matches the pod-recorded `deck_sha256`
- **WHEN** the generator assembles the committed metadata file
- **THEN** the output includes a `deck_sha256` field with the verified hash, so which exact deck
  produced this file remains auditable even after the pod-side (uncommitted) artifacts are gone

### Requirement: kinematics, grid, fixed_dt, and max_step are sourced from the sweep manifest or deck

The metadata generator SHALL read `stroke_amp_deg`, `frequency_fstar`, `pitch_amp_deg`,
`reynolds`, grid resolution, `fixed_dt`, `cfl`, and `max_step` from the committed
`sweep_manifest.json` or the generated deck file for the given config, rather than accepting them as
freeform CLI input or requiring a human to re-type them. These fields describe what the run was
**asked** to do.

Fields describing what the run **did** SHALL be derived from the run's own output and recorded
alongside them, so intent and outcome are both present and comparable. The output SHALL therefore
also carry, per run:

- `realized_dt`: the observed timestep series summarized as `min`, `mean`, `max`, and
  `frac_below_nominal` over interior steps
- `interior_dt_below_nominal`: whether any interior step fell below the deck's declared `ns.fixed_dt`
- `cycles_completed`: `final_time * frequency_fstar`, the whole wingbeats actually covered
- `reached_stop_time`: whether the run terminated on `stop_time` rather than on `max_step`

`realized_dt` SHALL NOT be summarized by its median. The median is provably blind to this failure
mode: on the affected corpus every config — including one whose timesteps fell to 3.06e-4 for 40.7%
of its steps — has a median interior timestep of exactly the nominal value, because the majority of
steps still sit at the `ns.fixed_dt` ceiling. `min` and `frac_below_nominal` are the discriminating
statistics.

The field is named `interior_dt_below_nominal` rather than `dt_reduced` because `dt_reduced` already
exists in the pilot metadata schema with different semantics — a deck-level fallback marker asserting
`fixed_dt == 2.5e-4` — and reusing the name would silently collide with it.

#### Scenario: kinematics, grid, and timestep fields match the manifest entry

- **GIVEN** a config present in `sweep_manifest.json` with a specific `stroke_amp_deg`,
  `frequency_fstar`, `pitch_amp_deg`, `reynolds`, grid resolution, `fixed_dt`, `cfl`, and `max_step`
- **WHEN** the generator assembles metadata for that config
- **THEN** the output's `kinematics` block, `grid`, `fixed_dt`, `cfl`, and `max_step` fields all match
  the manifest entry's values exactly, with no CLI flag available to override any of them

#### Scenario: Observed fields are recorded alongside intent

- **GIVEN** a completed run's `run.log` and force CSV
- **WHEN** the generator assembles metadata for that config
- **THEN** the output records `realized_dt`, `interior_dt_below_nominal`, `cycles_completed`, and
  `reached_stop_time`

#### Scenario: A truncated run is machine-readable as truncated

- **GIVEN** a run that exhausted `max_step` at `final_time = 1.5904` with `frequency_fstar = 1.15`
- **WHEN** the generator assembles metadata for that config
- **THEN** `cycles_completed` is approximately `1.829` and `reached_stop_time` is false
- **AND** `realized_dt.min` is below the deck's `ns.fixed_dt` while `realized_dt.mean` is between
  them, so the shortfall is legible without recomputing it from the `time` column

#### Scenario: No hand-set stability or observation input is accepted

- **GIVEN** the metadata generator's command-line interface
- **WHEN** its available options are inspected
- **THEN** none of `stability`, `realized_dt`, `interior_dt_below_nominal`, `cycles_completed`, or
  `reached_stop_time` can be supplied or overridden by a flag

### Requirement: wall-clock timing is computed from a completed Argo workflow's persisted status, with a manual override for garbage-collected workflows

The metadata generator SHALL compute `timing.wall_time_s` from a completed Argo workflow's
persisted start/finish timestamps, retrieved via a read-only status query (e.g. `argo get
<workflow-name> -o json`) given a workflow name supplied by the caller, reflecting only the
final successful attempt's duration (not any earlier retried/failed attempt). It SHALL NOT require
any modification to `run_one_config.py`, the Argo WorkflowTemplate, or any live `pods/exec` access.
Since completed Argo workflow objects may be garbage-collected before this tool is run, the
generator SHALL accept an optional `--wall-time-s` override that, when supplied, is used instead
of querying Argo at all.

When a workflow's status contains more than one `Succeeded`, non-`Retry` candidate node (a
multi-config fan-out workflow, where several configs' pods share one Argo workflow), the
generator SHALL select the node belonging to the specific pod being processed — identified by the
pod's own name, sourced from that pod's `orchestration.pod` field (already recorded in its
`run_metadata.json`) — rather than an unfiltered global maximum across every node in the
workflow. Argo status node dict keys are the pod's own full name, so this selection SHALL be a
direct lookup by that key. If the pod name is available but no node with that key exists, or the
matched node is not itself a valid `Succeeded`, non-`Retry`, fully-timestamped candidate, the
generator SHALL raise a clear, actionable error rather than silently falling back to the
unfiltered global maximum — a silent fallback would reintroduce the exact cross-config
misattribution this scoped selection exists to prevent. When no pod name is available at all (a
single-config workflow, or pod-side metadata predating the `orchestration.pod` field), the
generator SHALL fall back to today's unfiltered global-maximum behavior unchanged.

#### Scenario: wall time from workflow status timestamps

- **GIVEN** a completed Argo workflow's status JSON with a `startedAt` and `finishedAt` timestamp
  for the relevant node
- **WHEN** the generator is invoked with that workflow's name
- **THEN** `timing.wall_time_s` equals the difference between `finishedAt` and `startedAt` in
  seconds, and no pod-level code change was required to produce it

#### Scenario: wall time reflects only the final successful attempt after a retry

- **GIVEN** a completed Argo workflow's status JSON showing one failed attempt followed by a
  successful retry, each with its own `startedAt`/`finishedAt`
- **WHEN** the generator computes `timing.wall_time_s`
- **THEN** it uses only the successful attempt's duration, not the sum including the failed
  attempt

#### Scenario: manual override bypasses the Argo query entirely

- **GIVEN** the source workflow has already been garbage-collected from the cluster
- **WHEN** the generator is invoked with `--wall-time-s 7032.46` instead of relying on a live Argo
  query
- **THEN** `timing.wall_time_s` is `7032.46` and no Argo query is attempted

#### Scenario: missing timestamps in an otherwise-successful query produce a clear error

- **GIVEN** an Argo status response that parses successfully but omits `startedAt` or
  `finishedAt` for the relevant node
- **WHEN** no `--wall-time-s` override is supplied
- **THEN** the generator raises a clear, actionable error rather than computing a nonsensical or
  `None` duration

#### Scenario: a multi-config fan-out workflow selects only the matching pod's node

- **GIVEN** a completed Argo workflow's status JSON containing three distinct `Succeeded`,
  non-`Retry` `Pod`-type nodes — one per config in a fan-out sweep — keyed by three distinct pod
  names with sequential, non-overlapping `startedAt`/`finishedAt` windows of roughly 1800s,
  3600s, and 9200s respectively (so the third pod has both the longest duration and the latest
  absolute `finishedAt` of the three), and a pod-side `run_metadata.json` whose
  `orchestration.pod` names the **second** pod (the ~3600s one) — neither the longest-duration
  nor the latest-finishing of the three
- **WHEN** the generator assembles that config's metadata
- **THEN** `timing.wall_time_s` is approximately `3600`, matching that specific pod's own
  duration, not the third pod's ~9200s duration despite the third pod finishing last across the
  whole workflow

#### Scenario: an unmatched pod name produces a clear error instead of a silent fallback

- **GIVEN** the same multi-config fan-out status JSON, and a pod name that does not match any
  node's key in `status.nodes` (e.g. a typo, or a node genuinely missing from the status)
- **WHEN** the generator attempts to compute `timing.wall_time_s` for that pod name
- **THEN** it raises a clear, actionable error naming the unmatched pod name, rather than
  silently falling back to the unfiltered global maximum across the other pods' nodes

#### Scenario: a matched pod node that is not itself a valid candidate produces a clear error

- **GIVEN** a workflow status where a node exists under the exact key named by a pod-side
  `run_metadata.json`'s `orchestration.pod`, but that node's `phase` is not `"Succeeded"`, or its
  `type` is `"Retry"`, or it is missing `startedAt`/`finishedAt`
- **WHEN** the generator attempts to compute `timing.wall_time_s` for that pod name
- **THEN** it raises a clear, actionable error naming the pod, rather than treating the mere
  existence of a matching key as sufficient

#### Scenario: no pod name available falls back to the unfiltered global maximum unchanged

- **GIVEN** pod-side `run_metadata.json` whose `orchestration` block has no `pod` field at all
  (metadata predating that field's introduction)
- **WHEN** the generator assembles that config's metadata against a workflow status
- **THEN** `timing.wall_time_s` is computed exactly as it was before pod-scoped selection existed
  — the unfiltered global maximum across all `Succeeded`, non-`Retry` candidate nodes — and no
  error is raised solely for the pod name's absence

### Requirement: pod-reported row count is cross-validated against the CSV

The metadata generator SHALL compare the pod-side `run_metadata.json`'s own reported row/step
count against the force CSV's independently-derived **raw data-row count**, and SHALL raise a clear
error naming both values when they disagree, rather than silently preferring one or producing a
valid-looking output with an unresolved discrepancy.

The comparison SHALL be made against the raw row count, since that is what the pod records. It SHALL
NOT be made against `timing.timesteps`, which is the distinct-timestep count and legitimately differs
from the raw count by `init_iter` when initialization rows are present.

#### Scenario: pod-reported row count disagrees with the CSV

- **GIVEN** a pod-side `run_metadata.json` reporting `rows=4700` and a force CSV containing 4706
  data rows
- **WHEN** the generator attempts to assemble metadata for that config
- **THEN** it raises a clear error naming both the pod-reported and CSV-derived counts, rather than
  producing output that silently picks one

#### Scenario: Initialization rows do not trigger a false mismatch

- **GIVEN** a pod-side `run_metadata.json` reporting `rows=4708` and a force CSV containing 4708
  data rows spanning 4706 distinct `iStep` values
- **WHEN** the generator assembles metadata for that config
- **THEN** the cross-check passes
- **AND** `timing.timesteps` is recorded as `4706`

### Requirement: the generator is testable without live cluster or Argo access

The metadata generator SHALL be exercised by tests using fixture files and a fake/injected Argo
status response — covering CSV last-row parsing, `run.log` Arena-max parsing, manifest sourcing,
and schema assembly — with no live cluster, Argo, or RunAI dependency required to run the test
suite.

#### Scenario: fixture-driven reproduction of a known-correct pilot config

- **GIVEN** fixture copies of a pilot config's pod-side `run_metadata.json`, `run.log`, force CSV,
  manifest entry, and a canned Argo status response
- **WHEN** the generator is run against these fixtures in a test
- **THEN** the output's `final_time`, `git.commit`, and `kinematics` values match the
  already-committed, already-corrected `run_metadata_<config>.json` for that pilot config, and the
  test requires no network, cluster, or live Argo/kubectl call

### Requirement: get_git_info resolves Windows-created worktrees when read from a Linux git binary

`get_git_info()` SHALL correctly recover git provenance (`commit`, `branch`, `dirty`, `diff_hash`
if dirty, `repository`) when invoked against a git worktree whose `.git` pointer file names a
gitdir using a Windows drive-letter path (e.g. `gitdir: C:/repos/mosquito-cfd/.git/worktrees/foo`)
even when the invoking `git` binary is a Linux binary that cannot parse that path as absolute
(e.g. `git` run from WSL against a Windows-created worktree). On the first collection failing, it
SHALL check whether `.git` at the target repo path is a file (not a directory) whose
content matches a Windows drive-letter gitdir pattern; if so, it SHALL translate that path to its
`/mnt/<lowercase-drive>/...` equivalent and retry the git invocation once with `GIT_DIR` and
`GIT_WORK_TREE` set accordingly (inheriting the rest of the caller's environment). The
worktree-pointer check and retry SHALL NOT be invoked, and the first collection's output SHALL be
returned unmodified, for any case where the first collection succeeds, where `.git` is a real
directory, or where `.git` is a worktree pointer using a POSIX-style path. It SHALL NOT raise any
exception under any of these conditions — including a nonexistent or non-directory `repo_path`, or
a `.git` pointer file containing non-UTF-8 byte content — returning the same honest error dict in
every unresolvable case instead.

#### Scenario: Windows-worktree gitdir is translated and retried successfully

- **GIVEN** a repo directory whose `.git` is a file containing
  `gitdir: C:/repos/mosquito-cfd/.git/worktrees/foo`, and the initial `git rev-parse HEAD` call
  against that directory fails
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it retries with `GIT_DIR=/mnt/c/repos/mosquito-cfd/.git/worktrees/foo` and
  `GIT_WORK_TREE=<repo_path>` set (merged with the caller's inherited environment), and if that
  retry succeeds, returns the full git-info dict (`commit`, `branch`, `dirty`, `repository`) with
  no `error` key

#### Scenario: non-worktree failure is not retried

- **GIVEN** a directory with no `.git` at all (or a `.git` directory, not a pointer file), and the
  initial `git rev-parse HEAD` call fails
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it makes exactly one git invocation attempt (no retry) and returns
  `{"error": "git not available or not a repository"}`, identical to current behavior

#### Scenario: POSIX-style worktree pointer is not misinterpreted as a Windows path

- **GIVEN** a repo directory whose `.git` is a file containing a POSIX-style gitdir path (e.g.
  `gitdir: /home/user/repo/.git/worktrees/foo`), and the initial git invocation fails
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** no retry is attempted (the path does not match the Windows drive-letter pattern), and
  the existing `{"error": "git not available or not a repository"}` result is returned

#### Scenario: retry also fails, honest error is preserved

- **GIVEN** a repo directory whose `.git` is a file naming a Windows-style gitdir path, and both
  the initial invocation and the retry (with translated `GIT_DIR`/`GIT_WORK_TREE`) fail
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it returns `{"error": "git not available or not a repository"}` — the same honest
  failure as today, with no fabricated or partial git-info fields

#### Scenario: common case (first attempt succeeds) is unaffected

- **GIVEN** a normal repo directory (or a worktree already resolvable in the current environment)
  where the initial `git rev-parse HEAD` call succeeds
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it returns the first collection's git-info dict unmodified, and the
  worktree-pointer-check/retry logic is never invoked

#### Scenario: no repo_path given resolves against the current working directory

- **GIVEN** the process's current working directory is itself a Windows-created worktree whose
  `.git` names a Windows drive-letter gitdir, and the initial git invocation — run with
  `cwd=repo_dir`, where `repo_dir` has resolved to `Path.cwd()` since no `repo_path` was given —
  fails
- **WHEN** `get_git_info()` is called with no argument (matching the real production call sites in
  `capture_run_metadata()` and `sweep.py`'s `_git_commit()`, neither of which pass `repo_path`)
- **THEN** the worktree-pointer check and retry are performed against that same resolved
  `repo_dir`, and on a successful retry the full git-info dict is returned exactly as it would be
  for an explicit `repo_path`

#### Scenario: pathological inputs degrade to the honest error, never an unhandled exception

- **GIVEN** any of: (a) a `repo_path` pointing at a directory that does not exist (or a file, not
  a directory), (b) a `.git` pointer file whose content is not valid UTF-8, (c) the process's
  current working directory having been deleted when no `repo_path` is given, or (d) a
  permission error while checking or reading the `.git` pointer file
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it returns `{"error": "git not available or not a repository"}` without raising
  `NotADirectoryError`, `FileNotFoundError`, `UnicodeDecodeError`, `PermissionError`, or any other
  exception to the caller

### Requirement: get_git_info falls back to a build-time-baked commit when git itself is completely unavailable

`get_git_info()` SHALL, only after its existing direct git query and Windows-worktree retry (see
the WSL-worktree-resolution requirement below) have both failed, check for a `MOSQUITO_CFD_COMMIT`
environment variable. If that variable is present, is not the literal string `"unknown"`, is a
full 40-character lowercase-hex SHA (`mosquito_cfd._provenance.is_full_commit_sha`), and every
condition listed below holds, it SHALL return
`{"commit": <value>, "source": "docker-image-build-arg"}` instead of the honest error dict — this
is the mechanism by which a pod-side container with no `.git` directory at all (baked with this
value at Docker build time) still yields git provenance. If the variable is absent, empty, exactly
`"unknown"` (the Dockerfile's default for an unparameterized local build), or present but not a
full 40-character lowercase-hex SHA (e.g. truncated, uppercase, or containing whitespace — a
misconfigured build pipeline), or any condition listed below fails, it SHALL fall through to the existing
`{"error": "git not available or not a repository"}` result unchanged, exactly as if no baked
value had been supplied at all — this function SHALL NOT return an unvalidated string as a
`commit` under any circumstance, matching the same format guarantee the CLI-override path applies
to a human-supplied commit. This fallback SHALL NOT be consulted, and SHALL NOT alter behavior or
output, for any case where the direct git query or the Windows-worktree retry already succeeds.
**BREAKING (minor):** a valid SHA followed by a trailing newline was accepted by the previous
`^…$` + `re.match` check and is now treated as malformed.

The baked commit describes the code only when no repository is visible, since then the image is
the only source of that code. The conditions are:
- no attempt raised `ValueError`. A `ValueError` is unexpected: either git ran and its output could
  not be parsed, or the arguments were invalid before git started. Neither shows that no working tree
  was present;
- `GIT_DIR` is unset or empty in the process environment;
- no `.git` entry (file, directory or symlink) exists in the calling directory or any of its
  parents. The calling directory is `repo_path`, or `Path.cwd()` when `repo_path` is `None`. The
  directories walked are the union of `os.path.realpath(<calling directory>)` and
  `os.path.abspath(<calling directory>)` and each one's parents. `realpath` gives the physical path
  git discovers from. `abspath` adds the logical parents of a path reached through a link, from
  which git does not discover, so that half only over-detects and fails closed. Any `OSError`
  (including `FileNotFoundError`, for a deleted working directory) or `ValueError` raised by
  `os.path.abspath` or `os.path.realpath` counts as present. Each candidate SHALL be checked with
  `os.lstat`, looked up through the `os` module at call time: `FileNotFoundError` or
  `NotADirectoryError` from `os.lstat` means absent; any other `OSError`, and any `ValueError`,
  counts as present. `os.path.lexists`, `os.path.exists` and `Path.exists` SHALL NOT be used for
  this check: they return `False` on every error, which would let the baked commit through when the
  check could not be completed.

When the `GIT_DIR` or `.git` condition fails, `get_git_info` SHALL log one warning on the
`mosquito_cfd.benchmarks.metadata` logger naming it: `GIT_DIR` set, the `.git` path found, or the
path that could not be checked (or that the calling directory could not be resolved). It SHALL do
so without reading `MOSQUITO_CFD_COMMIT`. A `ValueError` is already logged when it is caught.
When every condition holds, nothing new is logged, so a directory outside any repository still
logs nothing.

Git can fail part-way on a real tree, for example when `rev-parse HEAD` succeeds and `status`
fails, or when it refuses a mounted checkout for "dubious ownership". The `.git` condition makes
those cases end in the error dict rather than in a commit that may not describe the tree. The
check does not detect a bare repository, or a git directory used as the working directory, which
git also discovers. In the Argo pod (working directory `/opt/cfd/mosquito-cfd`, no `GIT_*`
variables) there is no `.git` at or above the calling directory, so its records are unchanged.

The source string SHALL be written as `mosquito_cfd._provenance.BAKED_COMMIT_SOURCE`, so the
value written is the value the field corpus's `run_provenance` accepts (see the `field-surrogate`
capability). No module under `src/mosquito_cfd/` other than `_provenance.py` SHALL contain a string
constant equal to `"docker-image-build-arg"`, and `_provenance.py` SHALL contain exactly one.

**BREAKING (minor, #234):** each of the following returned the baked-commit dict before this
change and now returns the error dict:
- a `ValueError` with no successful attempt;
- `GIT_DIR` set;
- a `.git` at or above the calling directory;
- a `.git` check that could not be completed.

The documented `docker run -v $(pwd):/workspace ...:fp64` workflow, run from a checkout's root, now
records the error dict instead of the baked commit whenever git fails on the mounted checkout (for
example "dubious ownership" as root). Where git succeeds there, the real git information is
recorded, as before.

#### Scenario: baked commit is used when git is entirely unavailable

- **GIVEN** a repo directory with no `.git` at or above it, the initial `git rev-parse HEAD` call fails,
  and the `MOSQUITO_CFD_COMMIT` environment variable is set to a 40-character commit SHA
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it returns `{"commit": <that SHA>, "source": "docker-image-build-arg"}` with no `error`
  key

#### Scenario: the "unknown" sentinel is treated as absent

- **GIVEN** the same no-`.git` setup, but `MOSQUITO_CFD_COMMIT` is set to the literal string
  `"unknown"` (the Dockerfile's default value for a `docker build` run without
  `--build-arg MOSQUITO_CFD_COMMIT=...`)
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it returns `{"error": "git not available or not a repository"}`, identical to today's
  behavior — it does not fabricate a commit from the sentinel value

#### Scenario: a malformed baked commit is treated as absent, not silently trusted

- **GIVEN** the same no-`.git` setup, but `MOSQUITO_CFD_COMMIT` is set to a value that is not a
  full 40-character lowercase-hex SHA — e.g. whitespace (`" "`), a truncated short SHA
  (`"abc1234"`), an uppercase value, or a valid 40-hex SHA followed by a trailing newline (which
  the previous `^…$` + `re.match` check accepted) — the kind of value a misconfigured build
  pipeline could produce
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it returns `{"error": "git not available or not a repository"}` — the malformed value
  is never returned as a `commit`, and this holds for every caller of `get_git_info()`
  (including ones outside the `force_surrogate/metadata_capture.py` pipeline, such as
  `force_surrogate/sweep.py`'s `_git_commit()`, which applies no format validation of its own and
  would otherwise propagate an unvalidated value straight into a committed provenance file)

#### Scenario: a successful direct git query is never overridden by the baked commit

- **GIVEN** a normal repo directory where the initial `git rev-parse HEAD` call succeeds, and
  `MOSQUITO_CFD_COMMIT` also happens to be set in the environment to some other value
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it returns the real git-derived info dict (the actual `git rev-parse` commit, plus
  `branch`/`dirty`/`repository`), and the `MOSQUITO_CFD_COMMIT` environment variable is never
  consulted

#### Scenario: a successful Windows-worktree retry is never overridden by the baked commit

- **GIVEN** a Windows-created worktree whose `.git` pointer file resolves successfully via the
  existing WSL-worktree retry, and `MOSQUITO_CFD_COMMIT` is also set in the environment
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** it returns the retry's real git-derived info dict, and the `MOSQUITO_CFD_COMMIT`
  environment variable is never consulted

#### Scenario: the direct git query is always attempted before the baked commit is consulted

- **GIVEN** no `.git` at or above the directory, so the direct git query is bound to fail, and `MOSQUITO_CFD_COMMIT`
  is set to a valid 40-character commit SHA
- **WHEN** `get_git_info(repo_path)` is called
- **THEN** the direct `git rev-parse HEAD` invocation is attempted (and observably fails) before
  the baked-commit dict is returned — the fallback tier is never consulted first, only after the
  direct attempt (and the Windows-worktree retry, when applicable) has already failed

#### Scenario: an unexpected ValueError never yields the baked commit

- **GIVEN** `MOSQUITO_CFD_COMMIT` set to a valid 40-character SHA, every `GIT_*` variable removed,
  a temporary directory with no `.git` at or above it (a test precondition), `_baked_commit_env`
  replaced by a recorder that returns a valid SHA, and in turn:
  (a) a `repo_path` of that directory joined with a name containing a NUL character;
  (b) `subprocess.run` faked so that every command succeeds and `ls-files` returns a record with
  no tab;
  (c) `_worktree_retry_env` replaced to return a retry environment, and `_collect_git_info`
  replaced so that the direct attempt raises `ValueError` and the retry raises
  `CalledProcessError`;
  (d) the same, but the direct attempt raises `CalledProcessError` and the retry raises
  `ValueError`
- **WHEN** `get_git_info` is called
- **THEN** each returns exactly `{"error": "git not available or not a repository"}`, the recorder
  was never called, and a warning naming the `ValueError` is logged on the
  `mosquito_cfd.benchmarks.metadata` logger
- **AND** given `_worktree_retry_env` replaced to return a retry environment and `_collect_git_info`
  replaced so that the direct attempt raises `ValueError` and the retry returns a given dict, that
  dict is returned

#### Scenario: a visible repository never yields the baked commit

- **GIVEN** `MOSQUITO_CFD_COMMIT` set to a valid 40-character SHA, every `GIT_*` variable other
  than the one a case sets removed, a temporary directory with no `.git` at or above it before the
  case plants its own (a test precondition), `_baked_commit_env` replaced by a recorder that
  returns a valid SHA, `subprocess.run` faked in every case, and in turn:
  (e) a directory holding a `.git` directory, with `rev-parse HEAD` succeeding and `status`
  raising `CalledProcessError`;
  (f) a subdirectory of a directory holding a `.git` file containing `gitdir: /nonexistent`, with
  every command failing with `CalledProcessError`;
  (f2) the same layout, with the working directory changed to that subdirectory and
  `repo_path=Path(".")`;
  (g) no `.git` at or above, every command failing, and `GIT_DIR` set to a non-empty path;
  (h) no `.git` at or above, every command failing, and `os.lstat`, as seen by
  `mosquito_cfd.benchmarks.metadata`, replaced by a function that raises, in turn,
  `PermissionError` and `ValueError` for a path whose last component is `.git`, records
  `os.fspath(path)`,
  and otherwise calls the real `os.lstat`; the test also asserts that
  `os.path.join(os.path.abspath(<dir>), ".git")` was among the recorded paths;
  (h2) on POSIX, as a non-root user: a calling directory `<tmp>/locked/child` with `<tmp>/locked`
  set to mode `0` (restored afterwards), every command failing with `CalledProcessError`;
  (h3) on POSIX: a calling directory holding a dangling `.git` symlink, every command failing;
  (h4) on POSIX: the working directory changed to a directory under `<tmp>` that is then removed,
  `repo_path=Path(".")`, every command failing;
  (i) where a directory link can be made (`os.symlink`, or on Windows a directory junction): a
  `repo_path` that is a link, outside any repository, to a subdirectory of a directory holding
  `.git`, every command failing;
  (i2) where a directory link can be made: a `repo_path` that is a link inside a directory holding
  `.git`, pointing to a directory outside any repository, every command failing
- **WHEN** `get_git_info` is called
- **THEN** each returns exactly `{"error": "git not available or not a repository"}`, and the
  recorder was never called

#### Scenario: a refused baked commit leaves a warning naming why

- **GIVEN** every command failing, `MOSQUITO_CFD_COMMIT` unset, and in turn:
  - a directory holding a `.git` directory;
  - a directory with no `.git` at or above it and `GIT_DIR` set to a non-empty path;
  - a directory with no `.git` at or above it and `os.lstat` raising `PermissionError` for `.git`
- **WHEN** `get_git_info` is called
- **THEN** it returns the error dict and logs one warning on the `mosquito_cfd.benchmarks.metadata`
  logger containing, in turn, that `.git` path, `GIT_DIR`, and that `.git` path with "cannot be
  checked"
- **AND** a directory with no `.git` at or above it and `GIT_DIR` unset logs no warning

#### Scenario: the baked commit is still used when no repository is visible

- **GIVEN** `MOSQUITO_CFD_COMMIT` set to a valid 40-character SHA, every `GIT_*` variable removed,
  and a temporary directory with no `.git` at or above it (a test precondition), with every git
  command failing with, in turn:
  - `CalledProcessError`;
  - `FileNotFoundError` (git not installed);
  - `CalledProcessError` with `GIT_DIR` set to the empty string;
  - `CalledProcessError` with `repo_path` a regular file in that directory (the `.git` check then
    raises `NotADirectoryError` or `FileNotFoundError`);
  - `CalledProcessError` with `repo_path` `<tmp>/cfd/mosquito-cfd`, beside
    `<tmp>/cfd/IAMReX/.git` and above `<tmp>/cfd/mosquito-cfd/vendor/x/.git`
- **WHEN** `get_git_info` is called on that path
- **THEN** each returns exactly `{"commit": <that SHA>, "source": "docker-image-build-arg"}`
- **AND** in the first case, the `source` value is the object
  `mosquito_cfd._provenance.BAKED_COMMIT_SOURCE`

#### Scenario: the source string has one definition

- **GIVEN** every `.py` file under `src/mosquito_cfd/`
- **WHEN** each is parsed with `ast` and its string constants are collected, docstrings excluded
- **THEN** a constant equal to `"docker-image-build-arg"` occurs exactly once, in
  `mosquito_cfd/_provenance.py`, and `mosquito_cfd.benchmarks.metadata` has no attribute
  `_SOURCE_DOCKER_BUILD_ARG`

### Requirement: The generator reads the sweep manifest through the shared validated reader

`metadata_capture.source_config_fields` SHALL read the sweep manifest through
`mosquito_cfd._manifest.load_manifest_configs`, the same reader `build_dataset` and `FieldCorpus`
use (see the `force-surrogate` capability, "Sweep-manifest reading lives in a shared
standard-library-only module"). Every manifest that reader rejects SHALL raise its `ValueError`
before the config lookup. That covers:

- a file that is not valid UTF-8 or not valid JSON;
- a top level that is not an object, or a missing or non-list `configs`;
- a non-mapping config, a config missing one of the reader's required keys, or a duplicate config
  name.

A config absent from the manifest SHALL still raise `KeyError` naming the config and listing the
available names. A manifest entry missing `max_step` SHALL still raise `KeyError` naming
`max_step`; `max_step` is not one of the reader's required keys. Every committed sweep manifest
SHALL still be accepted.

#### Scenario: A config missing a required key is a ValueError

- **GIVEN** a sweep manifest whose only config has `name` and `max_step` and no other key
- **WHEN** `source_config_fields` is called for that config
- **THEN** it raises exactly `ValueError` naming the missing required keys, including
  `stroke_amp_deg`, and does not raise `KeyError`

#### Scenario: A missing max_step is still a KeyError

- **GIVEN** a sweep manifest whose only config has every key the reader requires, but no `max_step`
- **WHEN** `source_config_fields` is called for that config, with a deck that has every key it reads
- **THEN** it raises `KeyError` naming `max_step`

#### Scenario: An absent config is still a KeyError

- **GIVEN** the committed fixture sweep manifest
- **WHEN** `source_config_fields` is called for a config name it does not contain
- **THEN** it raises `KeyError` naming that config

#### Scenario: Unparseable and wrongly shaped manifests are ValueErrors

- **GIVEN** sweep manifests nested 100000 levels deep, holding a 5000-digit integer inside an
  object, of non-UTF-8 bytes, of `[]`, of `5`, and of `{}`
- **WHEN** `source_config_fields` reads each
- **THEN** each raises exactly `ValueError` naming the manifest path, never `RecursionError`,
  `AttributeError`, `TypeError` or `KeyError`
- **AND** the `[]` message is `manifest <path> top level is a list, not an object; not a sweep
  manifest`

#### Scenario: Wrongly shaped config lists are ValueErrors

- **GIVEN** sweep manifests of `{"configs": 5}`, of `{"configs": [5]}`, and with two otherwise
  valid configs sharing one name
- **WHEN** `source_config_fields` reads each
- **THEN** each raises exactly `ValueError` with the shared reader's message (`manifest 'configs'
  must be a list`, `manifest config 0 is not a mapping`, `duplicate config name`). These messages
  do not name the path; that is the shared reader's existing wording.

#### Scenario: Every committed sweep manifest is still accepted

- **GIVEN** each config of the committed sweep manifests under `examples/prelim_sweep`,
  `examples/prelim_sweep_fine` and `examples/prelim_sweep_fine_pilot`, with the deck its
  `input_file` names; and config `s35_f085_p45` of `tests/fixtures/run_metadata/sweep_manifest.json`
  with `tests/fixtures/run_metadata/inputs.3d.s35_f085_p45`
- **WHEN** `source_config_fields` is called for each
- **THEN** each returns the config's fields without raising

### Requirement: get_git_info reports untracked and hidden files as dirty, independent of the call location

`mosquito_cfd.benchmarks.metadata.get_git_info()` SHALL determine `dirty` at the repository's top
level (`git rev-parse --show-toplevel`). `dirty` SHALL be true if and only if at least one of these
is non-empty:

- the porcelain status, with submodules not ignored, listing every untracked file individually. An
  untracked nested repository appears as one `dir/` entry;
- the set of index entries that `git ls-files -v` tags skip-worktree (`S`) or assume-unchanged (any
  lower-case tag), called **hidden** entries.

A file that git ignores (`.gitignore`, `.git/info/exclude`, `core.excludesFile`) SHALL NOT make the
tree dirty.

When the tree is clean, the result SHALL contain `dirty: false` and no `diff_hash` key. `commit`,
`branch` (`"detached"` when HEAD is detached) and `repository` (the `origin` URL, absent when there
is no `origin`) SHALL be reported exactly as before this change.

`dirty` and `diff_hash` SHALL be equal whether `get_git_info` is given the top level, given a
subdirectory, or called with no argument from a subdirectory.

Which files git reports as changed or ignored still follows these settings, and this requirement
does not override them:

- `core.autocrlf` and `eol`/`text` attributes;
- `core.filemode`;
- `core.ignoreCase`;
- `core.symlinks`;
- `core.excludesFile`;
- git's stat cache, including `core.fsmonitor` and `core.untrackedCache`. An edit that restores a
  file's size and mtime is not seen.

So `dirty` and `diff_hash` describe the local checkout. A `diff_hash` is comparable only between
checkouts with the same line-ending, file-mode, case and symlink settings. A sparse checkout is
always dirty, because sparse-checkout marks the files it excludes skip-worktree.

#### Scenario: a clean tree is clean

- **GIVEN** a freshly committed repository with no changes and an `origin` remote
- **WHEN** `get_git_info(repo)` is called
- **THEN** `dirty` is `False`, there is no `diff_hash` key, `branch` is `"main"`, `commit` is the
  40-character HEAD SHA, and `repository` is the `origin` URL

#### Scenario: a detached HEAD is reported as detached

- **GIVEN** a clean repository with HEAD checked out at a commit, not a branch
- **WHEN** `get_git_info(repo)` is called
- **THEN** `branch` is `"detached"` and `dirty` is `False`

#### Scenario: an untracked source file makes the tree dirty

- **GIVEN** a clean repository plus one new, non-ignored file `new.py`
- **WHEN** `get_git_info(repo)` is called
- **THEN** `dirty` is `True` and `diff_hash` is 12 lowercase hex characters

#### Scenario: gitignored output does not make the tree dirty

- **GIVEN** a clean repository whose `.gitignore` lists `scratch/`, plus a new file `scratch/out`
- **WHEN** `get_git_info(repo)` is called
- **THEN** `dirty` is `False` and there is no `diff_hash` key

#### Scenario: the result does not depend on the call location

- **GIVEN** a repository with a subdirectory `sub/`, an untracked file at the top level, an
  untracked file in `sub/`, and an edit to a tracked file
- **WHEN** `get_git_info` is called three ways: with the top level, with `sub/`, and with no argument
  while the process cwd is `sub/`
- **THEN** all three results have equal `dirty` and `diff_hash`
- **AND** after the top-level untracked file is renamed, the result for `sub/` has a different
  `diff_hash`

#### Scenario: hidden edits are dirty

- **GIVEN** a clean repository in which a tracked file is marked `--skip-worktree`, or in a second
  case `--assume-unchanged`, and then edited, so that `git status --porcelain` is empty
- **WHEN** `get_git_info(repo)` is called
- **THEN** `dirty` is `True`
- **AND** a second, different edit to that file changes `diff_hash`

#### Scenario: the Windows-worktree retry reports the same dirty semantics

- **GIVEN** a Windows-worktree pointer repository, where the first collection fails and the retry
  is faked to succeed, with the retry's `status` output listing one untracked file
- **WHEN** `get_git_info(repo)` is called
- **THEN** the retry runs `rev-parse --show-toplevel`, `status` and `ls-files` with the translated
  `GIT_DIR`/`GIT_WORK_TREE` env, and the result has `dirty: True` and a `diff_hash`

### Requirement: get_git_info's diff_hash is a versioned digest of the working-tree state

The output of `rev-parse --show-toplevel`, `status` and `ls-files` SHALL be read as bytes: run
without `text`, `encoding` or `errors`. `status` and `ls-files` output is split on NUL. The
`--show-toplevel` output has its trailing newline removed. Every piece SHALL be decoded with
`bytes.decode("utf-8", "surrogateescape")` on every platform, so decoding never raises and does not
depend on the locale.

When the tree is dirty, `diff_hash` SHALL be the first 12 lowercase hex characters of the sha256 of:

```
json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "surrogateescape")
```

`payload` SHALL contain:

- `version`: the integer `2`;
- `status`: the list of status entries, each `"XY path"`, in git's order. The status is read with
  rename detection off, so each entry names one path;
- `hidden`: the sorted list of distinct hidden paths;
- `index`: an object mapping each changed path to the list of its index entries, each
  `"<mode> <object> <stage>"`, in `ls-files` order, or `[]` when the index has none. An unmerged
  path has one entry per stage;
- `worktree`: an object mapping each changed path to the value of a module-level
  `_worktree_marker(path)`. `path` is the absolute path `<top level>/<changed path>`, a `str`
  decoded as above. On POSIX the marker opens it as the bytes
  `path.encode("utf-8", "surrogateescape")`; on Windows, as the `str`. It reads the path with
  `os.lstat`, never following symlinks:
  - `"sha256:<64 hex>"` of a regular file's complete raw bytes, with no clean filters or line-ending
    conversion;
  - `"symlink:<64 hex>"`, the sha256 of the link target's bytes (POSIX: `os.readlink` on the bytes
    path; Windows: the target `str` encoded `utf-8` with `surrogatepass`);
  - `"directory"` for a directory, such as a nested repository or a submodule;
  - `"missing"` when nothing is at the path: `FileNotFoundError`, or `NotADirectoryError` (a path
    under a regular file, which Windows reports as `FileNotFoundError`);
  - `"unreadable"` for anything else, or when reading raises a `ValueError` or any other
    `OSError`.

The **changed paths** SHALL be every path named in `status`, together with every hidden path. A
trailing `/`, which only an untracked nested-repository entry carries, is removed. So `status`
keeps `nest/`, and `index`/`worktree` use the key `nest`. Paths SHALL be relative to the top level,
with `/` separators.

`diff_hash` SHALL NOT depend on these settings, whose effect the command lines override:

- `status.renames` and `diff.renames`;
- `status.showUntrackedFiles`;
- `diff.ignoreSubmodules` and `submodule.<name>.ignore`.

It covers neither the contents of a nested repository or submodule, nor the commit a submodule has
checked out. Two states that differ only there have the same `diff_hash`.

A record does not carry the hash version. Any `diff_hash` recorded at a commit that contains this
requirement is version 2.

On a dirty tree the cost grows with the bytes of the changed and untracked files. Large outputs
belong outside the checkout or in `.gitignore`.

#### Scenario: editing an untracked file changes the hash

- **GIVEN** a repository whose only change is an untracked file `cfg.py`
- **WHEN** `get_git_info` is called, then `cfg.py`'s contents change with its name unchanged, then
  it is called again
- **THEN** the two `diff_hash` values differ

#### Scenario: states that only git status sees stay distinct

- **GIVEN** state A: `X` staged into `a.txt`, with the working copy then restored to HEAD's
  content, so that the status is `MM a.txt` and `git diff HEAD` is empty
- **AND** state B: the same, but staging `Y` instead of `X`
- **WHEN** `get_git_info` is called in each state
- **THEN** both are dirty, and the two `diff_hash` values differ

#### Scenario: an unmerged path records every stage

- **GIVEN** a repository with a merge conflict on `c.txt`, so that `status` lists `UU c.txt`
- **WHEN** `get_git_info(repo)` is called
- **THEN** `dirty` is `True`, and the payload's `index["c.txt"]` lists the stage 1, 2 and 3 entries
  in that order

#### Scenario: worktree markers

- **GIVEN** these paths:
  - a regular file;
  - a regular file larger than 1 MiB;
  - a symlink (where the platform can create one);
  - a nested git repository `nest`;
  - a file the process cannot read (on Linux as non-root, or simulated by a fake that raises
    `PermissionError`);
  - a path that does not exist;
  - a path under a regular file (`<file>/child`);
  - a path containing a NUL character;
  - a FIFO (where the platform has them)
- **WHEN** `_worktree_marker` is called on each
- **THEN** the results are, in order:
  - `sha256:<hex of the bytes>`;
  - for the large file, `sha256:` of all its bytes, so a change after the first MiB changes it;
  - `symlink:<hex of the target string>`;
  - `directory`;
  - `unreadable`;
  - `missing`;
  - `missing`, on every platform;
  - `unreadable`;
  - `unreadable`
- **AND** `get_git_info` on a repository holding the untracked regular file, the nested repository
  and the unreadable file returns `commit`, `dirty: True` and a `diff_hash`, with no `error` key

#### Scenario: unusual path names

- **GIVEN** an untracked file whose name contains a space and a non-ASCII character, and (on
  platforms that allow them) files whose names contain a newline, a carriage return, or a byte
  that is not valid UTF-8
- **WHEN** `get_git_info(repo)` is called
- **THEN** each name appears exactly once in `status`, as the `utf-8`/`surrogateescape` decoding of
  git's bytes, and its `worktree` marker is a `sha256:` digest
- **AND** a file named `c\rr` and a file named `c\nr` give different `diff_hash` values

#### Scenario: a non-UTF-8 path in the index does not break collection

- **GIVEN** a repository whose committed index holds a path whose name is not valid UTF-8
  (`badÿ.txt`, entered with `git update-index -z --index-info`), on any platform
- **WHEN** `get_git_info(repo)` is called, with that path missing from the working tree
- **THEN** it returns `commit`, `dirty: True` and a `diff_hash`, with no `error` key, and does not
  raise

#### Scenario: a repository under a non-UTF-8 directory

- **GIVEN** (on Linux) a repository whose top-level directory path contains a byte that is not valid
  UTF-8, with one untracked file
- **WHEN** `get_git_info(repo)` is called
- **THEN** it returns `commit`, `dirty: True` and a `diff_hash`, with no `error` key

#### Scenario: overridden git settings do not change the hash

- **GIVEN** one fixed dirty state containing a staged rename, an untracked file in an untracked
  directory, and a gitlink submodule entry whose nested repository is dirty
- **WHEN** `get_git_info` is called with an empty global config, and again with the repository
  configured with `status.renames=false`, `diff.renames=copies`, `status.showUntrackedFiles=no`
  and `diff.ignoreSubmodules=all`
- **THEN** both `diff_hash` values are equal

#### Scenario: the payload format is pinned

- **GIVEN** a fixed repository state built in the test from literal bytes, with
  `core.autocrlf=false`. It contains:
  - a tracked text edit;
  - a tracked binary edit;
  - a staged rename;
  - a deletion;
  - a staged new file;
  - a staged-then-reverted edit;
  - an assume-unchanged edit;
  - an untracked file with a non-ASCII name;
  - a nested repository
- **WHEN** `get_git_info(repo)` is called
- **THEN** `diff_hash` equals a literal constant committed in the test
- **AND** it equals the hash the test computes from a payload it assembles itself from git's output
  by the rule above

### Requirement: get_git_info is read-only and fails whole on a git error

A successful collection SHALL run exactly these commands, in this order. The tree being clean or
dirty does not change them.

1. `git rev-parse HEAD`, in the caller's directory;
2. `git symbolic-ref --short HEAD`, in the caller's directory;
3. `git rev-parse --show-toplevel`, in the caller's directory;
4. `git --no-optional-locks status --porcelain=v1 -z --untracked-files=all --no-renames --ignore-submodules=none`,
   at the top level;
5. `git --no-optional-locks ls-files -v -s -z`, at the top level;
6. `git remote get-url origin`, at the top level.

All six SHALL use the same environment: none on the first attempt, the translated
`GIT_DIR`/`GIT_WORK_TREE` on the Windows-worktree retry. Commands 3, 4 and 5 SHALL be read as bytes
(previous requirement). `get_git_info` SHALL NOT run any command that writes the repository's index.

A non-zero exit of command 2 SHALL yield `branch: "detached"`, and of command 6 SHALL omit
`repository`. Neither fails the collection.

A failure (non-zero exit) of command 1, 3, 4 or 5 SHALL fail the whole collection. The result then
follows the existing chain:

1. the Windows-worktree retry, when a Windows `.git` pointer is present;
2. otherwise, the baked commit, under the conditions of "get_git_info falls back to a
   build-time-baked commit when git itself is completely unavailable";
3. otherwise, `{"error": "git not available or not a repository"}`.

A `ValueError` raised anywhere in the collection SHALL be treated like a failing command for the
retry, as a backstop, and SHALL be logged at warning level on the `mosquito_cfd.benchmarks.metadata`
logger. It SHALL NOT lead to the baked commit (see that requirement). A git or OS failure is
expected and is not logged. No partial result SHALL be returned. A worktree marker of `unreadable`
or `missing` SHALL NOT fail the collection.

#### Scenario: metadata capture does not write the index, clean or dirty

- **GIVEN** a repository with a stale index (a tracked file's mtime moved back with `os.utime`,
  its content unchanged). In one case the tree is otherwise clean; in the other, a second tracked
  file is edited.
- **WHEN** `get_git_info(repo)` is called
- **THEN** the bytes and `st_mtime_ns` of `.git/index` are unchanged

#### Scenario: a failing git command fails the whole collection

- **GIVEN** `subprocess.run` faked so that every command succeeds except one, which raises
  `CalledProcessError`. That command is, in turn, `rev-parse --show-toplevel`, `status` and
  `ls-files`. The directory has no Windows worktree pointer, and `MOSQUITO_CFD_COMMIT` is unset.
- **WHEN** `get_git_info(path)` is called
- **THEN** the failing command was called, and the result is exactly
  `{"error": "git not available or not a repository"}`

#### Scenario: an unexpected ValueError is caught and logged

- **GIVEN** either a `repo_path` containing a NUL character (which makes `subprocess.run` raise
  `ValueError`), or `ls-files` output with a record that has no tab, with `MOSQUITO_CFD_COMMIT`
  unset
- **WHEN** `get_git_info` is called
- **THEN** it returns `{"error": "git not available or not a repository"}` without raising
- **AND** in both cases a warning naming the `ValueError` is logged on the
  `mosquito_cfd.benchmarks.metadata` logger
- **AND** a directory that is not a repository returns the same error dict and logs nothing

#### Scenario: a missing origin remote does not fail the collection

- **GIVEN** a clean repository with no `origin` remote
- **WHEN** `get_git_info(repo)` is called
- **THEN** the result has `commit`, `branch` and `dirty: false`, and no `repository` or `error` key

#### Scenario: a failing status call triggers the Windows-worktree retry

- **GIVEN** a Windows-worktree pointer repository whose first collection fails at `status`, and a
  retry that succeeds
- **WHEN** `get_git_info(repo)` is called
- **THEN** the retry is attempted with the translated env, and its result is returned

#### Scenario: the git command lines are pinned

- **GIVEN** `subprocess.run` faked to record each argv and `cwd`, for a clean collection and for a
  dirty one
- **WHEN** `get_git_info(path)` is called
- **THEN** both recorded sequences equal the six commands above, with their `cwd`s, literally
- **AND** commands 3, 4 and 5 were run in bytes mode: none of `text`, `universal_newlines`,
  `encoding` or `errors` was set
- **AND** no command was given an `env` keyword, so all six inherit the caller's environment

