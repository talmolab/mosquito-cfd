# fly-data-inventory

This delta changes the findings and the generated pages:
- findings may now cite a loader check from
  [fly-data-loaders](../fly-data-loaders/spec.md);
- the findings check moves from `tests/` into `src/` (issue #280);
- six findings are added;
- the gate rule says when the clip-mapping finding becomes confirmed;
- the generated pages become three, with the loader-checks page.

## MODIFIED Requirements

### Requirement: Findings cite inventory fields, registry entries or statements that exist

`examples/fly_data/findings.json` SHALL hold `{"schema": 1, "findings": [...]}` with exactly one
finding for each of these ids, and no other:

`flybody_clips_have_wing_angles`, `flybody_clip_species`, `flybody_clip_scale`,
`flybody_clips_map_to_muijres_sequences`, `flybody_wingbeat_pattern_source`,
`flybody_wingbeat_pattern_data_in_hand`, `flybody_2025_file_units`, `muijres_s1_body_kinematics`,
`muijres_s1_wing_kinematics`, `muijres_s1_sequence_count`, `muijres_s1_force_sets_exist`,
`muijres_s1_force_set_count`, `muijres_s1_force_frame`, `muijres_s1_force_unit`,
`muijres_s1_force_reference_point`, `muijres_s1_force_inertial_and_gravity_subtraction`,
`muijres_s1_force_scaling`, `muijres_s1_filtering_and_averaging`, `muijres_s1_angle_definitions`,
`muijres_s1_wing_side`, `muijres_s1_time_base`, `muijres_s1_body_mass_per_sequence`,
`muijres_s1_file_units`, `muijres_robot_wing_outline`, `muijres_robot_wing_planform`,
`melis_robot_wing_planform`, `melis_robot_scaling_disagreement`,
`melis_robot_scaling_in_data_files`, `melis_robot_commanded_camber`, `melis_robot_force_frame`,
`melis_robot_force_unit`, `melis_robot_gravity_subtraction`, `paired_wing_body_free_flight`,
`whitehead_2022_file_units`, `van_veen_2019_available`, `van_veen_2019_force_traces`,
`van_veen_2019_wing_motion`, `van_veen_2019_file_units`, `drosophila_body_inertia_source`.

Each finding SHALL carry a non-empty `question` and `answer`, a `status` in {`confirmed`,
`refuted`, `unresolved`}, a `note` and `evidence`. Every evidence item SHALL be exactly one of:
- `{"inventory": {"source_id", "file", "member", "path"}}`, naming a field `has_field` finds that
  is not `/`; `member` is present exactly when the file is an archive;
- `{"registry": name}`, naming an entry in `SOURCED`;
- `{"statement": name}`, naming an entry in `STATEMENTS`;
- `{"check": id}`, naming a record in `examples/fly_data/checks.json` (see
  [fly-data-loaders](../fly-data-loaders/spec.md)).

A `confirmed` or `refuted` finding SHALL have at least one evidence item, and its evidence SHALL
meet these rules:
- registry evidence SHALL name entries with a value;
- statement evidence SHALL name statements whose reading is not `not stated`;
- check evidence SHALL name records whose `result` is `pass` or `report`.

An `unresolved` finding SHALL have a non-empty note saying what would settle it. Its check
evidence may name a record with any `result`, since a failed check is a fact about what was found.

Each answer SHALL name every evidence item it cites in backticks: the path, entry name, statement
name or check id. Answers come from the committed inventories, the registry, the statements and
the committed check results, not from opening the data by hand. These are reported:
- a finding with a key outside these six;
- a finding without a `note`;
- a `schema` that is not the integer 1 (a bool is not).

The check SHALL live in `src/mosquito_cfd/fly/findings.py`, as functions over explicit inputs:
findings, manifest, inventories, registry, statements, check results and the design's text. It
SHALL be importable without h5py or scipy. `tests/test_fly_findings.py` SHALL test it with
synthetic inputs and run it once over the committed files.

Five findings are the stage 0 gate: `muijres_s1_force_sets_exist`, `muijres_s1_force_scaling`,
`paired_wing_body_free_flight`, `flybody_clips_map_to_muijres_sequences` and
`melis_robot_scaling_disagreement`. The first, second, third and fifth SHALL be `confirmed`.

The clip-mapping finding, `flybody_clips_map_to_muijres_sequences`, SHALL be in exactly one of
three states, each pinned in `findings.py` with a fixed phrase:
- **matched**: the committed record of check `flybody_evasion_match` has `result` `pass`. The
  finding is `confirmed` and cites the check, and its note contains the phrase `the saccade clips
  have no wing data in hand`.
- **failed**: that record has `result` `fail`. The finding is `unresolved` and cites the check,
  and its note contains `the design's fallback is taken`.
- **not yet run**: there is no such record. The finding is `unresolved`, and its note contains
  `held open, not failed`.

The note SHALL contain its state's phrase and neither of the other two.

A gate finding that is not `confirmed` SHALL say so in its note. The design's gate section, which
ends at the next rule or heading, SHALL name each gate finding in backticks. The list item that
names the clip-mapping finding SHALL contain the same fixed phrase as the finding's note, and
neither of the other two.

#### Scenario: The findings cover exactly the required questions

- **GIVEN** findings with an id missing, an id repeated, or an id not in the list
- **WHEN** the findings check runs
- **THEN** it reports each

#### Scenario: Status and text are required

- **GIVEN** findings with:
  - status `maybe`;
  - an empty question or answer;
  - a `confirmed` finding with no evidence;
  - an `unresolved` finding with an empty note;
  - an unknown key;
  - no note
- **WHEN** the check runs
- **THEN** it reports each, naming the finding

#### Scenario: Evidence points at something that exists

- **GIVEN** these evidence items, each on any finding:
  - inventory evidence naming a missing field, or naming `/`;
  - archive evidence with no member;
  - inventory evidence that is not an object, lacks a key or has an unknown key;
  - an item with two kinds, no kind, or an unknown key;
- **AND** these evidence items, each on a `confirmed` and on a `refuted` finding:
  - registry evidence naming an unknown entry, or one with `value=None`;
  - statement evidence naming an unknown statement, or one read as `not stated`;
  - check evidence naming no record, or a record whose `result` is `fail`
- **WHEN** the check runs
- **THEN** it reports each, naming the finding and the evidence item

#### Scenario: An unresolved finding may cite a failed check

- **GIVEN** an `unresolved` finding citing a check whose record has `result` `fail`, and one citing
  a check with no record
- **WHEN** the check runs
- **THEN** it reports the second and not the first

#### Scenario: Answers name their evidence in backticks

- **GIVEN** four findings:
  - one citing `/t` whose answer mentions only `/time`;
  - one citing an entry named without backticks;
  - one citing a check whose id is not in backticks;
  - one citing a statement named in backticks
- **WHEN** the check runs
- **THEN** it reports the first three and not the fourth

#### Scenario: The clip-mapping gate follows the gate check

- **GIVEN** synthetic check results where `flybody_evasion_match` passes, fails, or is absent;
- **AND** for each, the clip-mapping finding `confirmed` and `unresolved`, with each of the three
  fixed phrases, citing the check and not;
- **AND** a design list item with each phrase
- **AND** a note, and a design list item, holding two of the phrases
- **WHEN** the gate check runs
- **THEN** it accepts exactly the three states above, each with its own phrase alone in the note
  and in the design's list item, and reports every other combination, including a passing check
  with the finding `unresolved`, a failing check the finding does not cite, and a note holding a
  second phrase

#### Scenario: Report results are accepted as evidence

- **GIVEN** a `confirmed` finding citing a check whose record has `result` `report`
- **WHEN** the check runs
- **THEN** it reports nothing for that evidence item

#### Scenario: The gate findings have the accepted statuses

- **GIVEN** the committed findings, check results and design
- **WHEN** the gate test runs
- **THEN** each gate finding has the status the rule above gives it, and the design's gate
  section names all five and states the clip-mapping finding's outcome

#### Scenario: The findings check imports without the data libraries

- **GIVEN** a fresh interpreter
- **WHEN** `mosquito_cfd.fly.findings` is imported
- **THEN** neither `h5py` nor `scipy` is in `sys.modules`

#### Scenario: The committed findings pass

- **GIVEN** the committed findings, inventories, registry, statements and check results
- **WHEN** the check runs
- **THEN** it reports nothing

### Requirement: Generated blocks equal their rendering

`tests/_fly_blocks.py` SHALL render, check and rewrite marked blocks in three pages, with markers
`<!-- fly:<name> begin (generated by tests/_fly_blocks.py) -->` and `<!-- fly:<name> end -->`:
- `docs/fly/data-inventory.md`: `sources` (id, citation, DOI, licence, files, total bytes,
  retrieved; and each `not_obtained` record of the manifest with its reason), `inventory` (per
  source and file: kind; nodes with path, node, dtype, shape with its order, units, and
  `element 0 of N` for sampled structs) and `findings` (id, question, status, answer, evidence,
  note), where check evidence renders as `check` with the id in backticks;
- `docs/fly/sourced-values.md`: `values` (name, quantity, qualifier with value and unit,
  convention, spread with its kind, `n` with `n_of`, subject, species, condition, side,
  retargeted, source, locator, kind, effective, note), with the members of each conflict group
  shown together; `statements` (name, question, reading, source, file, locator, kind, note); and
  `review`, the items of the three heuristic checks under one heading each: entries that may
  disagree (both names, and `units differ` where marked), prompts that may give the answer (read
  key, part, kind of match) and possible restatements (path or finding id, line number, entry
  name). The block prints no registry value. Items under each heading are sorted, and a path
  is relative to the repository root with forward slashes;
- `docs/fly/loader-checks.md`: `checks` (id, role, kind, result, failed conditions, condition
  texts and values of every record in `examples/fly_data/checks.json`), rendered as the
  [fly-data-loaders](../fly-data-loaders/spec.md) capability specifies.

Rendering SHALL follow these rules:
- no rendered block opens an HTML comment: every `<!--` in a block's text is written
  `&lt;!--`, so text from a downloaded file or a record cannot forge a marker;
- the blocks of a page lie apart: `check` and `rewrite` SHALL fail, leaving every file
  untouched, when a marker is missing, duplicated or reversed, when a marker shares its line
  with anything but white space, or when one block starts inside another;
- archive members are grouped by kind and structure, so members without nodes of different
  kinds are never shown as one structure; a sampled struct's `element 0 of N` covers every
  member of its group, counting a struct of one element as 1;
- archive members that share a structure render once, headed "N files with this structure" with
  the first and last member path; the other members are listed only in the committed JSON, which
  the page says; each shape axis that varies renders as a range;
- the inventory units column shows each unit-like attribute as `<value> [file]` and each
  documented unit as `<value> [doc]`, and is otherwise empty, never inferred;
- a value renders as `repr(float)` without a trailing `.0`, after its qualifier, followed by the
  unit, which carries `[implied]` when its basis is `implied by unit system` and `[doc]` when it
  is `documented elsewhere`; a range renders both bounds;
- `|` and line breaks in any cell are escaped;
- an empty registry, statement list, manifest, findings list or check-results list renders the
  single line `_None yet._`, and so does the `review` block when no check gives an item;
  otherwise each of its three headings is rendered, with `_None._` under one that has no item.
  The pages are committed with empty blocks in the tooling pull request and filled in the data
  pull request.

Each block SHALL have exactly one marker pair. `check` SHALL raise one `AssertionError` naming
every mismatched block; `rewrite` SHALL write UTF-8 with LF, and SHALL change no file when any
marker is missing, duplicated or reversed in any file.

The fixed prose of `docs/fly/data-inventory.md` SHALL state that: the page describes what the
downloaded files contain, not what papers say; a listed name, shape, dtype or stated unit may be
relied on only for the file with the listed SHA-256; anything not listed (array contents, frames,
sign conventions, sampling, time axis, units not stated in the file) may not be relied on, and an
empty units cell means "not stated in the file", never dimensionless or SI; statistics are over
finite values, with NaN and infinity counted apart, and a sentinel value in integer data is not
detected; an `unresolved` finding means the inventory cannot answer it, not that the answer is no;
a quote from a PDF is checked only by its second read, while quotes from text files and code are
also checked against the file; the data itself is not in the repository. The fixed prose of
`docs/fly/sourced-values.md` SHALL state that: each number has one home, here, as the source
prints it and in the printed unit, not converted to SI and not carried across species or from
robot to animal; `secondary` means seen only in a source quoting another and is not to be cited
as primary; a second read is an independent re-read of the locator and shows the number was
transcribed correctly, not that it suits a given use; `None` means the source does not print the
value; robot and model entries are not animal measurements; the review block lists what three
heuristic checks found for a person to read, an item there is neither an error nor cleared, no
test fails on it, and the checks can miss cases (a value in another unit, a unit not directly
after its number). The fixed prose of `docs/fly/loader-checks.md` is the one the
fly-data-loaders capability specifies. `docs/fly/data-inventory.md` SHALL also state that
conventions the loaders confirm are on the loader-checks page, and may not be relied on until
a check passes. Each page SHALL link to the other two.

#### Scenario: The committed pages equal their rendering

- **GIVEN** the committed pages
- **WHEN** `check` runs
- **THEN** it passes, and each block has exactly one marker pair

#### Scenario: A hand edit is caught and the rewrite restores it

- **GIVEN** temporary copies of the three pages with one character changed inside a block of
  each
- **WHEN** `check` runs, then `rewrite` runs twice
- **THEN** `check` names the three blocks, the first rewrite restores byte-identical files with no
  carriage return, and the second changes nothing

#### Scenario: Empty inputs render as none yet

- **GIVEN** an empty registry, statement list, manifest, findings list and check-results list
- **WHEN** the blocks are rendered
- **THEN** each renders the single line `_None yet._`

#### Scenario: Members that share a structure are grouped

- **GIVEN** an inventory with three members that share a signature and have shapes `[10, 3]`,
  `[12, 3]` and `[11, 3]`, and a fourth with its own signature
- **WHEN** the inventory block is rendered
- **THEN** it contains `3 files with this structure`, `[10–12, 3]`, and the fourth member alone

#### Scenario: Units are shown only as stated or documented

- **GIVEN** a node with `Units` `furlong`, a node with no unit attribute, and a `FieldUnit` giving
  `widget` for a node whose `units` attribute is `furlong`
- **WHEN** the inventory block is rendered
- **THEN** the cells read `furlong [file]`, empty, and `furlong [file]` with `widget [doc]` beside
  it, never merged

#### Scenario: Sampled structs say so

- **GIVEN** a struct node with `elements: 3` and `sampled: true`
- **WHEN** the inventory block is rendered
- **THEN** its row contains `element 0 of 3`

#### Scenario: Values render as printed with their qualifier and basis

- **GIVEN** entries with values `-317.25`, `4.25e-17`, `-12.0` and `-0.00031`, one with qualifier
  `<`, one `range` from `-3.0` to `-2.0`, one with unit `widget` and basis
  `implied by unit system`, one with basis `documented elsewhere`, and one with spread `sd` and
  `n_of` `animals`
- **WHEN** the values block is rendered
- **THEN** the cells read `-317.25`, `4.25e-17`, `-12` and `-0.00031` with their units, `< ` before
  the bounded value, both range bounds, `widget [implied]`, the unit with `[doc]`, and the spread
  with its kind and `n` with `animals`

#### Scenario: Conflicting entries are shown together

- **GIVEN** two entries in one conflict group, entered apart in the registry
- **WHEN** the values block is rendered
- **THEN** their rows are adjacent under the group's name

#### Scenario: Review items are rendered without values

- **GIVEN** a synthetic registry, reads and fly documents giving one item of each kind, then the
  same with only a possible restatement, then with none
- **WHEN** the review block is rendered
- **THEN** the first shows each item under its heading and holds no registry value; the second
  shows `_None._` under the other two headings; the third is the single line `_None yet._`

#### Scenario: A new review item makes the committed page stale

- **GIVEN** temporary copies of the pages and a fly document changed so that the restatement
  scan gives one more item
- **WHEN** `check` runs, then `rewrite`, then `check`
- **THEN** the first `check` names the `review` block and the second passes

#### Scenario: Every registry entry reaches its block

- **GIVEN** the committed registry with, in turn, each entry's value increased by 1, each
  `value=None` entry's note extended by one character, and each statement's reading changed to
  another of its options
- **WHEN** `check` runs
- **THEN** it names the `values` or `statements` block each time

#### Scenario: Table cells cannot break the table

- **GIVEN** a locator, an answer and a citation holding `|` and a line break
- **WHEN** the blocks are rendered
- **THEN** each table row stays one line with the same number of cells

#### Scenario: A bad marker leaves every file untouched

- **GIVEN** temporary copies of the three pages, one with a marker missing, one duplicated, or
  one reversed
- **WHEN** `rewrite` runs
- **THEN** it raises and no file changes

#### Scenario: The pages state what they may be relied on for

- **GIVEN** the committed pages
- **WHEN** their fixed prose is read
- **THEN** each required statement is present outside the blocks and each page links to the
  other two
