## ADDED Requirements

### Requirement: The sources manifest records identity, licence and checksums

The module `mosquito_cfd.fly.sources` SHALL load the committed manifest
`examples/fly_data/sources.json`, a JSON object `{"schema": 1, "sources": [...]}`, into a
`dict[str, Source]` keyed by source id, through `load_sources(path=None)`.

Each frozen `Source` SHALL carry:
- `id` matching `[a-z0-9_]+`, unique in the manifest;
- `kind` in {`dataset`, `paper`, `git`};
- `citation`, `landing_url` and `note`;
- `doi`, empty only for kind `git`;
- `licence`, a non-empty SPDX id or the text `none stated`, as the landing page states it;
- `retrieved`, an ISO date;
- `files`, a tuple of `SourceFile`, empty only for kind `git`;
- `commit`, 40 hexadecimal characters for kind `git` and empty otherwise.

Each frozen `SourceFile` SHALL carry a plain file `name` with no directory part, a
non-negative integer `bytes` (not a bool), a `sha256` of 64 lowercase hexadecimal characters
computed from our download, the `publisher_checksum` as the repository prints it (or empty), a
`checksum_note` that is required when `publisher_checksum` is empty, and an `http` or `https`
`url`.

Loading SHALL raise `ValueError` for any field outside these rules, for a duplicate source id,
for a duplicate JSON key, and for any key the schema does not name.

`verify_file(source, name, root)` SHALL check the file's size and then its SHA-256, hashing in
chunks of 1 MiB, and return its path. It SHALL raise `FileNotFoundError` naming the path when
the file is absent, and `ValueError` mentioning `bytes` or `sha256` when the size or the hash
differs.

#### Scenario: A valid manifest loads

- **GIVEN** a manifest with one dataset source and one file, and the committed manifest
- **WHEN** `load_sources` reads each
- **THEN** the first returns `{"demo": Source(...)}` with `files` as a tuple, and the committed
  manifest loads without error whatever it holds

#### Scenario: A malformed source or file field is refused

- **GIVEN** a manifest that differs from a valid one in one field: an id `Bad-Id`, a kind
  `website`, a dataset with an empty DOI, a `retrieved` of `last week`, an empty licence, a
  `sha256` in uppercase or with a non-hexadecimal character, `bytes` of `-1` or `True`, a file
  name with a directory part (`a/b.mat`, `..\x`), or a `url` of `ftp://x`
- **WHEN** `load_sources` reads it
- **THEN** a `ValueError` is raised, naming the field for a source field

#### Scenario: Checksums, git sources, duplicates and typos

- **GIVEN** a file with neither a publisher checksum nor a checksum note; a git source without a
  40-character hexadecimal commit or with files; two sources with the same id; or a misspelled key
- **WHEN** `load_sources` reads the manifest
- **THEN** a `ValueError` is raised

#### Scenario: A downloaded file is verified before use

- **GIVEN** a source whose manifest entry gives a file's size and SHA-256
- **WHEN** `verify_file` runs on a matching file, a file of a different size, a file of the same
  size with different bytes, and a missing file
- **THEN** it returns the path, raises `ValueError` mentioning `bytes`, raises `ValueError`
  mentioning `sha256`, and raises `FileNotFoundError` naming the path, respectively

### Requirement: Files are identified by content, and untrusted content is never executed or followed

`mosquito_cfd.fly.identify.identify(path)` SHALL return one of `hdf5`, `mat5`, `mat73`, `zip`,
`npy`, `npz`, `pickle`, `pdf`, `text` and `unknown` from the file's leading bytes only, never its
extension:
- `hdf5`: bytes 0–7 are the HDF5 signature;
- `mat73`: bytes 0–5 are `MATLAB` and bytes 512–519 are the HDF5 signature;
- `mat5`: bytes 0–18 are `MATLAB 5.0 MAT-file` and the file is not `mat73`;
- `npz`: a zip whose every member name ends `.npy`;
- `zip`: bytes 0–3 are `PK\x03\x04` (or `PK\x05\x06` for an empty archive) and the file is not
  `npz`;
- `npy`: bytes 0–5 are `\x93NUMPY`;
- `pickle`: byte 0 is `\x80` and byte 1 is in 2..5;
- `pdf`: bytes 0–4 are `%PDF-`;
- `text`: the first 4096 bytes decode as UTF-8 and contain no NUL;
- `unknown`: anything else, including an empty file.

`safe_extract(zip_path, dest)` SHALL check every member before writing any, and SHALL raise
`UnsafeArchive` (a `ValueError`), leaving `dest` absent or empty, when any member has a `..`
component, an absolute path, a drive letter, a backslash path that climbs out, or a symlink
mode; when two member names are equal ignoring case; when the declared total size exceeds
`MAX_EXTRACT_BYTES` (20 GiB); or when `dest` exists and is not empty. It SHALL extract into a
temporary sibling directory and rename it to `dest` at the end, return the extracted files
sorted, and not recurse into nested archives.

The describers SHALL NOT open pickle, npz, PDF, zip or unknown files; SHALL open `npy` files
with `allow_pickle=False` and record an object-dtype file as one `opaque` node without loading
it; SHALL record HDF5 soft and external links without dereferencing them; and SHALL stop
following MATLAB v7.3 object references after `MAX_REF_DEPTH` (8) levels, recording the rest as
`opaque`.

#### Scenario: Each kind is identified from real files

- **GIVEN** files written by h5py, `scipy.io.savemat`, a 512-byte MATLAB v7.3 header on an HDF5
  body, `zipfile`, `np.save`, `np.savez`, `pickle.dumps` with protocols 2 to 5, a `%PDF-` header,
  a CSV text, an empty file and three arbitrary bytes
- **WHEN** `identify` reads each
- **THEN** it returns `hdf5`, `mat5`, `mat73`, `zip`, `npy`, `npz`, `pickle`, `pdf`, `text`,
  `unknown` and `unknown` respectively

#### Scenario: The extension is ignored

- **GIVEN** an HDF5 file saved as `looks_like.mat`
- **WHEN** `identify` reads it
- **THEN** it returns `hdf5`

#### Scenario: An unsafe archive is refused whole

- **GIVEN** an archive holding one good member and one member named `../evil.txt`, `/abs.txt`,
  `C:/x.txt`, `a/../../b.txt` or `a\..\..\b.txt`; or an archive with a symlink member; or two
  members whose names differ only in case; or a declared size over a cap patched to 10 bytes; or
  a destination that is not empty
- **WHEN** `safe_extract` runs
- **THEN** `UnsafeArchive` is raised and the destination is absent or empty

#### Scenario: A safe archive extracts in order

- **GIVEN** an archive of ordinary members
- **WHEN** `safe_extract` runs into a new directory
- **THEN** it returns the extracted files sorted

#### Scenario: Code in a file is never run and links are never followed

- **GIVEN** a pickle whose `__reduce__` would create a marker file if loaded, an object-dtype
  `.npy`, an HDF5 file with an external link to a file that does not exist and a soft link, and
  a MATLAB v7.3 reference dataset that refers to itself
- **WHEN** `describe_file` describes each
- **THEN**:
  - the pickle gives `{"kind": "pickle", "nodes": []}` and the marker file does not exist;
  - the `.npy` gives exactly `[{"path": "/", "node": "opaque"}]`;
  - the links give `{"path": "/ext", "node": "link", "link": "external:missing.h5:/x"}` and a
    `soft:/g/x` link node, and nothing is raised;
  - the reference cycle terminates in an `opaque` node

### Requirement: The inventory is generated, deterministic and committed

`mosquito_cfd.fly.describe.describe_file(path)` SHALL return `{"kind": ..., "nodes": [...]}`
with nodes sorted by `path`. A node SHALL carry `path` and `node` (one of `dataset`, `group`,
`struct`, `cell`, `link`, `opaque`, `text`), and where they apply `shape`, `dtype` (numpy dtype
name), `attrs` (string and scalar attributes as strings, omitted when none), `stats` and `link`.
`stats` SHALL hold `min` and `max` formatted with `format(x, ".9g")` over finite values only, or
`"none"` when no value is finite, and integer counts `nan` and `inf`; it SHALL be present for
real numeric datasets only and computed in chunks of at most `CHUNK_ELEMENTS` (2**22) elements.
MATLAB v7.3 files SHALL be described as HDF5 with `#refs#` hidden and a reference dataset shown
as a `cell` whose first element is described at `path + "{0}"`. MATLAB v5 files SHALL be read
with `scipy.io.loadmat(struct_as_record=True, squeeze_me=False)`: a struct array is a `struct`
node with its first element's fields beneath it, a cell array is a `cell` with its first element
at `path + "{0}"`, and variables beginning `__` are skipped. A text file SHALL be one `text` node
at `/` with `lines` and `first_line` (at most 200 characters) in `attrs`.

`mosquito_cfd.fly.inventory.build_inventory(source, source_dir, scratch)` SHALL verify every
file against the manifest before reading it, refuse a file on disk that the manifest does not
list, extract each zip into a new directory under `scratch` (never beside the data), and return
`{"schema": 1, "tool": "mosquito_cfd.fly.inventory/1", "source_id": ..., "files": [...]}`, with
`files` and archive `members` sorted by name, member paths POSIX and relative to the archive
root, and a `structure` signature per described file: the SHA-256 of the sorted lines
`path|node|dtype|ndim`, so files that differ only in length share it. Sources of kind `git` or
`paper` SHALL carry name, bytes, sha256 and kind per file only.

`dumps` SHALL write JSON with sorted keys, `indent=1`, `ensure_ascii=False`, LF line endings and
a trailing newline. No absolute path and no part of the data root SHALL appear in an inventory.
`has_field(inventory, file, path, member=None)` SHALL report whether a node exists, and SHALL
require `member` for a file inside an archive. One inventory per source SHALL be committed under
`examples/fly_data/inventory/`, written by `python -m mosquito_cfd.fly.inventory`, which SHALL
exit non-zero naming `FLY_DATA_ROOT` when that variable is unset.

#### Scenario: A dataset is described by shape, type, stated units and statistics

- **GIVEN** an HDF5 file with `/g/x` = float64 `[[1, 2], [3, nan]]` and attributes
  `units="mm"`, `scale=2.5`
- **WHEN** `describe_file` describes it
- **THEN** the node is exactly `{"path": "/g/x", "node": "dataset", "shape": [2, 2],
  "dtype": "float64", "attrs": {"scale": "2.5", "units": "mm"}, "stats": {"min": "1",
  "max": "3", "nan": 1, "inf": 0}}` and `/g` is listed as a `group`

#### Scenario: Edge cases of the describers

- **GIVEN** an all-NaN dataset, an empty dataset, an int32 dataset, a variable-length string
  dataset, a dataset named `φ`, MATLAB v5 numeric, struct, cell and dunder variables, and a
  MATLAB v7.3 cell of references
- **WHEN** `describe_file` describes each
- **THEN** min and max are `"none"` for the first two; the int32 node has stats and the string
  node has none; the unicode name survives; the MATLAB v5 nodes have the stated shapes, fields and
  `{0}` elements with no dunder variable; the v7.3 cell shows its `{0}` element and no path
  starts with `/#refs#`

#### Scenario: Statistics are the same in chunks

- **GIVEN** a 10-element dataset and `CHUNK_ELEMENTS` patched to 3
- **WHEN** `describe_file` describes it
- **THEN** the statistics equal those computed unchunked

#### Scenario: A rerun gives byte-identical text

- **GIVEN** a source directory with one HDF5 file and a zip of two MATLAB v5 files
- **WHEN** `build_inventory` runs twice into different scratch directories and each is passed to
  `dumps`
- **THEN** the two texts are equal, contain no carriage return, end with a newline, parse back
  to the inventory, list the files and members, use POSIX member paths, and contain neither the
  temporary directory's path nor its name

#### Scenario: The structure signature ignores length but not type

- **GIVEN** two files with the same nodes and different lengths, and two files that differ in
  one dtype
- **WHEN** their signatures are computed
- **THEN** the first two are equal and the second two differ

#### Scenario: Only verified files are read, and the data directory is not written

- **GIVEN** a source directory where one file does not match the manifest, or holds a file the
  manifest does not list, or is unchanged
- **WHEN** `build_inventory` runs
- **THEN** the first two raise `ValueError` with nothing described, and in the third the source
  directory lists the same entries before and after

#### Scenario: Fields can be queried

- **GIVEN** an inventory with `main.h5` holding `/g/x` and `data.zip` holding member
  `runs/a.mat` with `/a`
- **WHEN** `has_field` is asked
- **THEN** `/g/x` in `main.h5` is found, `/g/missing` is not, `/a` with member `runs/a.mat` is
  found, and `/a` in `data.zip` without a member is not

#### Scenario: The command line names the missing variable, and committed inventories match their files

- **GIVEN** `FLY_DATA_ROOT` unset, then set to the downloaded data
- **WHEN** the command line runs, then `test_committed_inventories_match_their_files` runs
- **THEN** the first exits non-zero naming `FLY_DATA_ROOT`; the second rebuilds every committed
  inventory whose source directory exists and requires exactly the committed text, and without
  the data it reports a visible skip with its reason; `write_inventory` then `load_inventory`
  round-trips

### Requirement: Fly sourced values carry a primary source, a locator, a species, a condition and a second read

The module `mosquito_cfd.fly.registry` SHALL hold every fly literature and code value in one
registry, `SOURCED`, a `dict[str, FlyValue]` keyed by name. Each frozen
`FlyValue(name, value, unit, source_id, locator, species, condition, kind, quote, second_read,
sd=None, n=None, note="")` SHALL carry:
- a `value` that is finite, or `None` with a non-empty `note` saying why;
- the `unit` the source prints (empty for a count or a pure number), not a converted unit;
- a `source_id` that is an id in `examples/fly_data/sources.json`;
- a non-empty `locator` (page, table, figure, equation, or `file:line` / `file:field` at the
  manifest's commit);
- a `species` in {`D. hydei`, `D. melanogaster`, `robot`, `model`, `not applicable`};
- a `condition` in {`hovering`, `steady free flight`, `manoeuvre`, `tethered flight`,
  `robot experiment`, `simulation setting`, `dataset description`, `morphology`, `assumption`};
- a `kind` in {`primary`, `secondary`}, where `secondary` needs a note naming the primary source;
- when `value` is not `None`, a non-empty verbatim `quote` of at most 240 characters containing
  the number, and a non-empty `second_read`: what an independent reader, given only the source
  and the locator, reported there;
- an optional `sd`, finite and non-negative, and an optional `n`, a positive integer and not a
  bool.

Construction SHALL raise `ValueError` otherwise. `value(name)` SHALL raise `KeyError` for an
unknown name and `ValueError` when the value is `None`. Where two sources disagree, both values
SHALL be entered, each with its own locator.

#### Scenario: A malformed entry is refused

- **GIVEN** a valid entry changed in one field: species `fly`, condition `flying`, kind
  `tertiary`, an empty locator, a NaN or infinite value, `value=None` with an empty note, an
  empty quote, an empty second read, kind `secondary` with an empty note, a negative `sd`, or
  `n` of `0` or `True`
- **WHEN** it is constructed
- **THEN** a `ValueError` is raised

#### Scenario: An unknown value with a note is allowed

- **GIVEN** an entry with `value=None`, a note saying the paper does not print it, and an empty
  quote and second read
- **WHEN** it is constructed
- **THEN** no error is raised

#### Scenario: The registry agrees with the manifest, its keys and its second reads

- **GIVEN** the committed registry
- **WHEN** the registry tests run
- **THEN**:
  - every `source_id` is an id in the manifest;
  - every key equals its entry's `name`;
  - for every entry with a value, the first number in `second_read` equals the value exactly as
    a float, and the quote contains a number that parses to the value;
  - `value("no_such_name")` raises `KeyError`

#### Scenario: A second read that disagrees fails the suite

- **GIVEN** a temporary entry whose value is one number and whose second read reports a
  different one
- **WHEN** `test_second_read_agrees_with_value` runs
- **THEN** it fails

#### Scenario: Numbers are read from text as printed

- **GIVEN** texts holding two numbers with units, a bracketed list of decimals, a number in
  exponent form, a number with a thousands comma, a number with a Unicode minus sign, and no
  digits (for example `3.25 ms and 12 Hz`, `[2.0, 0.75, 3.5]`, `4e-07`, `1,234 fps`, `−12`,
  `no digits`)
- **WHEN** the test helper `numbers_in` reads each
- **THEN** it returns every number in order as a float (`[3.25, 12.0]`, `[2.0, 0.75, 3.5]`,
  `[4e-07]`, `[1234.0]`, `[-12.0]`), and `[]` for the text with no digits

### Requirement: Generated blocks equal their rendering

`tests/_fly_blocks.py` SHALL expose `BLOCKS`, `begin`, `end`, `extract`, `render`,
`mismatched`, `check` and `rewrite`, run as `uv run python tests/_fly_blocks.py`, with markers
`<!-- fly:<name> begin (generated by tests/_fly_blocks.py) -->` and `<!-- fly:<name> end -->`.
The blocks SHALL be:
- in `docs/fly/data-inventory.md`: `sources` (one row per source: id, citation, DOI, licence,
  files, total bytes, retrieved), `inventory` (per source and file: kind, and nodes as a table of
  path, node, dtype, shape and units) and `findings` (one row per finding: question, status,
  answer, evidence);
- in `docs/fly/sourced-values.md`: `values` (one row per registry entry: name, value with unit,
  species, condition, source, locator, kind).

Rendering SHALL follow these rules:
- archive members that share a structure signature render once, headed "N files with this
  structure" with the first and last member path, and each shape axis that varies renders as a
  range;
- the units column shows a node's `units` attribute or is empty, and is never inferred;
- a value renders as `repr(float)` without a trailing `.0`, followed by the unit as printed;
- an empty registry, manifest or findings list renders the single line `_None yet._`.

Each block SHALL have exactly one marker pair. `check` SHALL fail when a committed block differs
from its rendering; `rewrite` SHALL write UTF-8 with LF and SHALL leave every file untouched when
any marker is bad.

Outside the generated blocks, no fly document SHALL contain the text `<value> <unit>` for any
registry entry with a unit. Fly documents are `docs/fly/**/*.md`,
`docs/superpowers/specs/*fly*.md` and `openspec/changes/add-fly-*/**/*.md`; plans under
`docs/superpowers/plans/` and the mosquito pages are not scanned. Files listed in
`ALLOWED_RESTATEMENT` are exempt; it holds only the design doc until the last task of this
change empties it.

#### Scenario: The committed pages equal their rendering

- **GIVEN** the committed pages
- **WHEN** `check` runs
- **THEN** it passes, and each block has exactly one marker pair

#### Scenario: A hand edit is caught

- **GIVEN** one character inside a committed block changed by hand
- **WHEN** `test_committed_blocks_equal_their_rendering` runs
- **THEN** it fails

#### Scenario: Empty inputs render as none yet

- **GIVEN** an empty registry, manifest and findings list
- **WHEN** the blocks are rendered
- **THEN** each renders the single line `_None yet._`

#### Scenario: Members that share a structure are grouped

- **GIVEN** an inventory with three members that share a signature and have shapes `[10, 3]`,
  `[12, 3]` and `[11, 3]`
- **WHEN** `render_inventory` renders it
- **THEN** the output contains `3 files with this structure` and `[10–12, 3]`

#### Scenario: Units are shown only when stated

- **GIVEN** a node with `attrs` `{"units": "mm"}` and a node without
- **WHEN** the inventory block is rendered
- **THEN** the first row shows `mm` and the second has an empty units cell

#### Scenario: Every registry entry reaches the values block

- **GIVEN** a two-entry registry, then one of its values changed
- **WHEN** the `values` block is rendered each time
- **THEN** both names and both locators appear, and the block changes with the value

#### Scenario: A bad marker leaves every file untouched

- **GIVEN** temporary copies of both pages, one with a bad marker
- **WHEN** `rewrite` runs
- **THEN** it fails and no file changes

#### Scenario: Fly documents point to the page instead of restating a value

- **GIVEN** a registry entry with a unit, and its `<value> <unit>` text outside the generated
  blocks in a fly document not on `ALLOWED_RESTATEMENT`
- **WHEN** `test_no_other_doc_restates_a_registry_value_with_its_unit` runs
- **THEN** it fails, and the same text in a plan under `docs/superpowers/plans/` or in a mosquito
  page does not make it fail

### Requirement: Findings cite inventory fields or registry entries that exist

`examples/fly_data/findings.json` SHALL hold `{"schema": 1, "findings": [...]}` with exactly one
finding for each of these ids: `flybody_clips_have_wing_angles`,
`flybody_wingbeat_pattern_source`, `muijres_s1_body_and_wing_kinematics`,
`muijres_s1_force_sets`, `muijres_robot_wing_outline`, `melis_robot_scaling_disagreement`,
`melis_robot_commanded_camber`, `paired_wing_body_free_flight`, `van_veen_2019_available` and
`drosophila_body_inertia_source`.

Each finding SHALL carry `id`, `question`, `status` in {`confirmed`, `refuted`, `unresolved`},
`answer`, `note` and `evidence`. Every evidence item SHALL be exactly one of
`{"inventory": {"source_id", "file", "member"?, "path"}}`, which SHALL name a field that
`has_field` finds in the committed inventory, or `{"registry": name}`, which SHALL name an entry
in `SOURCED`. A finding that is not `unresolved` SHALL have at least one evidence item; an
`unresolved` finding SHALL have a non-empty note saying what would settle it. Answers SHALL come
from the committed inventories and the registry, not from opening the data by hand.

#### Scenario: The findings cover exactly the required questions

- **GIVEN** the committed findings
- **WHEN** the findings tests run
- **THEN** the set of ids equals the ten listed, every status is one of the three, every
  resolved finding has evidence, and every unresolved finding has a note

#### Scenario: Evidence points at something that exists

- **GIVEN** the committed findings
- **WHEN** each evidence item is checked
- **THEN** each inventory item names a field `has_field` finds, each registry item names an entry
  in `SOURCED`, and an item with both kinds, neither kind or an unknown key fails

#### Scenario: A wrong path in the evidence fails the suite

- **GIVEN** one inventory evidence `path` changed by one character
- **WHEN** `test_inventory_evidence_points_at_a_real_field` runs
- **THEN** it fails

### Requirement: Nothing licence-restricted is committed

Downloaded data SHALL live under the directory named by the environment variable
`FLY_DATA_ROOT`, outside every git work tree, one subdirectory per source id.
`mosquito_cfd.fly.paths.data_root()` SHALL return `None` when the variable is unset or empty.
`source_dir(source_id)` SHALL raise `RuntimeError` naming the variable when it is unset, raise
`ValueError` when the root lies inside a git work tree (decided by walking up from the resolved
root for a `.git` entry, with no subprocess), raise `ValueError` for a source id that does not
match `[a-z0-9_]+`, and otherwise return the root joined with the id. The pytest fixture
`fly_data_root` SHALL skip with the reason
`FLY_DATA_ROOT is not set: tests that read downloaded fly data are skipped` when it is unset.

`sources.may_commit_content(source)` SHALL be true only for a licence in `LICENCES_COMMITTABLE`
= {`CC0-1.0`, `CC-BY-4.0`, `MIT`, `Apache-2.0`, `BSD-3-Clause`}. Content of a source for which
it is false SHALL NOT be committed: its data arrays and paper PDFs stay under `FLY_DATA_ROOT`,
and the repository holds only names, shapes, types, stated units, summary statistics and
checksums.

#### Scenario: The data root is resolved or refused

- **GIVEN** `FLY_DATA_ROOT` unset, then set to a temporary directory, then set to the
  repository's `examples` directory
- **WHEN** `data_root` and `source_dir("muijres_2014_s1")` are called
- **THEN** `data_root` returns `None` and `source_dir` raises `RuntimeError` naming
  `FLY_DATA_ROOT`; then `source_dir` returns the temporary directory joined with the id; then it
  raises `ValueError` matching `inside a git`

#### Scenario: A source id is a plain name

- **GIVEN** `FLY_DATA_ROOT` set and a source id of ``, `..`, `a/b`, `a\b` or `C:x`
- **WHEN** `source_dir` is called
- **THEN** a `ValueError` is raised

#### Scenario: Only open licences allow committing content

- **GIVEN** sources with licences `CC0-1.0`, `GPL-3.0-or-later` and `none stated`
- **WHEN** `may_commit_content` is called
- **THEN** it returns true, false and false respectively
