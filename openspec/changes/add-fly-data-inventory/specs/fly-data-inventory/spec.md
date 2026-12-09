## ADDED Requirements

### Requirement: Downloaded data lives outside the repository

Downloaded fly data SHALL live under the directory named by the environment variable
`FLY_DATA_ROOT`, one subdirectory per source id. A git source is cloned into its subdirectory.

`mosquito_cfd.fly.paths.data_root()` SHALL return `None` when the variable is unset or empty,
and otherwise the resolved root. It SHALL raise `ValueError` when the value is whitespace only,
is a relative path, is not an existing directory, or lies at or below a directory that holds a
`.git` entry (a directory, as in a clone, or a file, as in a worktree), checked on the path as
given and as resolved.

`source_dir(source_id)` SHALL raise `RuntimeError` naming `FLY_DATA_ROOT` when the variable is
unset or empty, raise `ValueError` for an id that does not fully match `[a-z0-9_]+` or is a
Windows device name (`con`, `prn`, `aux`, `nul`, `com1` to `com9`, `lpt1` to `lpt9`), and
otherwise return the root joined with the id.

The pytest fixture `fly_data_root` SHALL skip with the reason
`FLY_DATA_ROOT is not set: tests that read downloaded fly data are skipped` when the variable is
unset or empty, and SHALL fail, not skip, when it is set to a root that `data_root()` refuses.

#### Scenario: An unset or empty variable means no data

- **GIVEN** `FLY_DATA_ROOT` unset, then set to the empty string
- **WHEN** `data_root()` and `source_dir("demo")` are called
- **THEN** `data_root()` returns `None` and `source_dir` raises `RuntimeError` naming
  `FLY_DATA_ROOT`, both times

#### Scenario: A valid root is joined with the id

- **GIVEN** `FLY_DATA_ROOT` set to a temporary directory with no `.git` entry above it
- **WHEN** `source_dir("demo")` is called
- **THEN** it returns the resolved directory joined with `demo`

#### Scenario: A root inside a clone or a worktree is refused

- **GIVEN** a temporary directory holding a `.git` directory, and another holding a `.git` file,
  with `FLY_DATA_ROOT` set to a subdirectory of each in turn
- **WHEN** `data_root()` is called
- **THEN** it raises `ValueError` matching `inside a git` both times

#### Scenario: A malformed root is refused

- **GIVEN** `FLY_DATA_ROOT` set to whitespace, to a relative path, or to a path that does not exist
- **WHEN** `data_root()` is called
- **THEN** it raises `ValueError`

#### Scenario: A source id is a plain name

- **GIVEN** a valid root and a source id of ``, `..`, `a/b`, `a\b`, `C:x`, `ABC`, `abc\n` or `con`
- **WHEN** `source_dir` is called
- **THEN** it raises `ValueError`

#### Scenario: The fixture skips only when the variable is unset

- **GIVEN** the `fly_data_root` fixture with the variable unset, empty, and set to a path inside a
  git tree
- **WHEN** a test uses it
- **THEN** the first two skip with the stated reason and the third fails

### Requirement: Committed fly records are read from the source checkout

`mosquito_cfd.fly.paths.REPO_DATA_DIR` SHALL be `<repository>/examples/fly_data`, computed at
import time without touching the file system. Importing any `mosquito_cfd.fly` module SHALL
succeed when that directory is absent (as in an installed wheel or a Docker image). A function
that reads a committed record SHALL raise `FileNotFoundError` whose message says the records live
under `examples/fly_data/` in a source checkout.

#### Scenario: The data directory is the repository's

- **GIVEN** a source checkout
- **WHEN** `REPO_DATA_DIR` is read
- **THEN** it equals the repository's `examples/fly_data` directory and that directory exists

#### Scenario: An absent data directory fails only on use

- **GIVEN** `REPO_DATA_DIR` patched to a directory that does not exist
- **WHEN** the fly modules are imported, then `load_sources()` is called
- **THEN** the import succeeds and `load_sources()` raises `FileNotFoundError` naming
  `examples/fly_data`

### Requirement: Missing optional libraries fail loudly

Importing `mosquito_cfd.fly` or any of its modules SHALL NOT import h5py or scipy, which are in
the `fly` dependency group. A describer that needs one SHALL import it when called
and, when it is missing, raise `ImportError` whose message contains `uv sync --group fly`. Fly
tests SHALL NOT skip because a library is missing; a missing library is a failure.

#### Scenario: Importing the package loads neither library

- **GIVEN** a fresh Python process
- **WHEN** it imports every `mosquito_cfd.fly` module
- **THEN** neither `h5py` nor `scipy` is in `sys.modules`

#### Scenario: A missing library names the install command

- **GIVEN** `sys.modules["h5py"]` set to `None`, then `sys.modules["scipy"]` and
  `sys.modules["scipy.io"]` set to `None`
- **WHEN** an HDF5 file, then a MATLAB v5 file, is described
- **THEN** each raises `ImportError` whose message contains `uv sync --group fly`

### Requirement: The sources manifest records identity, licence and checksums

`mosquito_cfd.fly.sources.load_sources()` SHALL read the committed manifest
`examples/fly_data/sources.json` into a mapping from source id to source.

Each source SHALL carry an id (fully matching `[a-z0-9_]+`, unique), a kind (`dataset`, `paper`
or `git`), a citation, a DOI (empty only for kind `git`), a licence as the landing page states
it (an SPDX id or `none stated`), a landing URL, a retrieval date in `YYYY-MM-DD` form, its files
(none for kind `git`, at least one otherwise), a commit (40 lowercase hexadecimal characters for
kind `git`, empty otherwise) and a note.

Each file SHALL carry a plain name with no directory part (unique within its source), a
non-negative integer size (not a bool), our SHA-256 (64 lowercase hexadecimal characters), the
publisher's checksum as `md5:<32 hex>`, `sha1:<40 hex>`, `sha256:<64 hex>` or empty, a checksum
note that is required when the publisher's checksum is empty, and an `http` or `https` URL.

Loading SHALL raise `ValueError` naming the problem for: a field outside these rules; a missing or
unknown key; a duplicate source id; a duplicate file name within a source; a duplicate JSON key;
a non-finite number (`NaN`, `Infinity`); text that is not JSON; a top level that is not an
object; a `schema` that is absent or not `1`. A missing manifest SHALL raise `FileNotFoundError`
naming the path.

#### Scenario: A valid manifest loads

- **GIVEN** a manifest with one dataset source holding one file
- **WHEN** `load_sources` reads it
- **THEN** it returns that source under its id, with its files as a tuple

#### Scenario: The committed manifest loads

- **GIVEN** the committed manifest
- **WHEN** `load_sources()` runs
- **THEN** it returns without error

#### Scenario: A malformed source field is refused

- **GIVEN** a valid manifest changed in one source field: an id `Bad-Id`, a kind `website`, a
  dataset with an empty DOI, a retrieval date `last week` or `20261208` or `2026-13-01`, or an
  empty licence
- **WHEN** it is loaded
- **THEN** `ValueError` is raised naming the field

#### Scenario: A malformed file field is refused

- **GIVEN** a valid manifest changed in one file field: a SHA-256 in uppercase or with a
  non-hexadecimal character, a size of `-1`, `True`, `1.0` or `"1"`, a name `a/b.mat` or `..\x`,
  or a URL `ftp://x`
- **WHEN** it is loaded
- **THEN** `ValueError` is raised naming the field

#### Scenario: A publisher checksum has a known form or a note

- **GIVEN** a file whose publisher checksum is `md5:` followed by 31 hex characters, or `crc:1234`,
  or empty with an empty checksum note
- **WHEN** it is loaded
- **THEN** `ValueError` is raised

#### Scenario: A git source has a commit and no files

- **GIVEN** a git source whose commit is not 40 hexadecimal characters, or that lists a file
- **WHEN** it is loaded
- **THEN** `ValueError` is raised

#### Scenario: Duplicates are refused

- **GIVEN** two sources with one id, two files with one name in a source, or a JSON object with a
  repeated key
- **WHEN** the manifest is loaded
- **THEN** `ValueError` is raised

#### Scenario: Keys are checked both ways

- **GIVEN** a manifest with a misspelled key, and one with a required key missing
- **WHEN** each is loaded
- **THEN** `ValueError` is raised naming the key

#### Scenario: Malformed documents are refused

- **GIVEN** a manifest holding `NaN`, a manifest that is not JSON, a manifest whose top level is a
  list, one with no `schema`, and one with `schema` `2`
- **WHEN** each is loaded
- **THEN** `ValueError` is raised

#### Scenario: A missing manifest names its path

- **GIVEN** a manifest path that does not exist
- **WHEN** `load_sources` is called with it
- **THEN** `FileNotFoundError` is raised naming the path

### Requirement: Downloaded files are verified before use

`verify_file(source, name, source_dir)` SHALL return the file's path when its size and then its
SHA-256 match the manifest, reading the file in bounded chunks. It SHALL raise `KeyError` for a
name the manifest does not list for that source, `FileNotFoundError` naming the path for a
missing file, `ValueError` mentioning `bytes` for a size mismatch (checked before the hash), and
`ValueError` mentioning `sha256` for a hash mismatch.

Where `FLY_DATA_ROOT` is set, a test SHALL recompute each file's publisher checksum with the
publisher's algorithm and compare it with the manifest.

#### Scenario: A matching file is returned

- **GIVEN** a source directory holding a file that matches its manifest entry
- **WHEN** `verify_file` runs
- **THEN** it returns the file's path

#### Scenario: An unlisted name is refused

- **GIVEN** a name the source does not list
- **WHEN** `verify_file` runs
- **THEN** `KeyError` is raised

#### Scenario: A missing file names its path

- **GIVEN** a listed file absent from the source directory
- **WHEN** `verify_file` runs
- **THEN** `FileNotFoundError` is raised naming the path

#### Scenario: Size is checked before the hash

- **GIVEN** a file of a different size, and a file of the same size with different bytes
- **WHEN** `verify_file` runs on each
- **THEN** the first raises `ValueError` mentioning `bytes` and the second `ValueError` mentioning
  `sha256`

#### Scenario: Publisher checksums are recomputed where the data is present

- **GIVEN** `FLY_DATA_ROOT` set and a manifest file with a publisher checksum
- **WHEN** the data-gated checksum test runs
- **THEN** the checksum recomputed with the named algorithm equals the manifest's, and without
  the variable the test skips with the fixture's reason

### Requirement: Files are identified by their content

`mosquito_cfd.fly.identify.identify(path)` SHALL return one of `hdf5`, `mat5`, `mat73`, `zip`,
`npy`, `npz`, `pickle`, `pdf`, `text` and `unknown` from the file's leading bytes and, for a
zip, its member names. The file's extension SHALL never be read.
- `hdf5`: bytes 0–7 are the HDF5 signature.
- `mat73`: bytes 0–5 are `MATLAB` and bytes 512–519 are the HDF5 signature.
- `mat5`: bytes 0–18 are `MATLAB 5.0 MAT-file` and the file is not `mat73`.
- `npz`: a zip with at least one member, every member name ending `.npy`.
- `zip`: bytes 0–3 are `PK\x03\x04` or `PK\x05\x06` and the file is not `npz`, including an empty
  archive and an archive whose directory cannot be read.
- `npy`: bytes 0–5 are `\x93NUMPY`.
- `pickle`: byte 0 is `\x80` and byte 1 is in 2..5. Protocol 0 and 1 pickles are plain bytes and
  are classified `text` or `unknown`; they are never loaded.
- `pdf`: bytes 0–4 are `%PDF-`.
- `text`: the first 4096 bytes decode as UTF-8, allowing a multi-byte character cut by the end of
  the read, and contain no NUL.
- `unknown`: anything else, including an empty file, MATLAB v4 files, UTF-16 text and Latin-1
  text with non-ASCII bytes.

`identify` SHALL NOT raise for a corrupt or truncated file.

#### Scenario: Each kind is identified from real files

- **GIVEN** files written by h5py, `scipy.io.savemat`, a 512-byte MATLAB v7.3 header on an HDF5
  body, `zipfile` with a text member, `np.save`, `np.savez`, `pickle.dumps` with protocols 2 to 5,
  a `%PDF-` header, a CSV text, an empty file and three arbitrary bytes
- **WHEN** `identify` reads each
- **THEN** it returns `hdf5`, `mat5`, `mat73`, `zip`, `npy`, `npz`, `pickle`, `pdf`, `text`,
  `unknown` and `unknown` respectively

#### Scenario: The extension is ignored

- **GIVEN** an HDF5 file saved as `looks_like.mat`
- **WHEN** `identify` reads it
- **THEN** it returns `hdf5`

#### Scenario: An empty zip is a zip

- **GIVEN** a zip archive with no members
- **WHEN** `identify` reads it
- **THEN** it returns `zip`

#### Scenario: A zip with one non-npy member is a zip

- **GIVEN** a zip holding `a.npy` and `readme.txt`
- **WHEN** `identify` reads it
- **THEN** it returns `zip`

#### Scenario: A character cut at the read boundary is still text

- **GIVEN** a UTF-8 file whose 4096th byte falls inside a multi-byte character
- **WHEN** `identify` reads it
- **THEN** it returns `text`

#### Scenario: Early pickle protocols are not called pickles

- **GIVEN** pickles written with protocols 0 and 1
- **WHEN** `identify` reads each
- **THEN** it returns `text` or `unknown`, never `pickle`, and nothing is loaded

#### Scenario: A corrupt file does not raise

- **GIVEN** a file that starts with `PK\x03\x04` followed by garbage, and an HDF5 signature
  followed by garbage
- **WHEN** `identify` reads each
- **THEN** it returns `zip` and `hdf5` without raising

### Requirement: Archives are extracted only when every member is safe

`safe_extract(zip_path, dest)` SHALL check every member before writing any. It SHALL raise
`UnsafeArchive` (a `ValueError`) whose message names the reason, and leave `dest` absent or empty
with no temporary directory left beside it, when:
- a member name has a `..` component (reason `parent`), starts with `/` or `//` (`absolute`),
  contains a backslash (`backslash`), contains a colon, as in a drive letter or an alternate data
  stream (`colon`), contains a NUL (`nul`), is empty or has an empty or `.` component (`empty`),
  has a component that is a Windows device name with or without an extension (`reserved`), or has
  a component ending in a dot or a space (`trailing`);
- a member is a symlink: created on Unix with the `S_IFLNK` file type (`symlink`);
- two member names are equal after Unicode NFC and case folding (`duplicate`), or one member is a
  file and another lies beneath it (`clash`);
- a member is encrypted (`encrypted`);
- the declared total size exceeds `MAX_EXTRACT_BYTES`, or the bytes written while extracting
  exceed it whatever the declared sizes say (`size`);
- `dest` exists and is not empty (`not empty`).

A member whose data fails its CRC or cannot be read SHALL also leave `dest` absent or empty and
no temporary directory. Directory members SHALL be created. The function SHALL return the
extracted files, as paths under `dest`, sorted by their POSIX path relative to `dest`. It SHALL
NOT extract archives nested inside the archive. The rule on backslashes is the same on every
operating system.

#### Scenario: A safe archive extracts in order

- **GIVEN** an archive whose members are written in reverse name order, with one directory member
- **WHEN** `safe_extract` runs into a new directory
- **THEN** it returns the files sorted by relative POSIX path

#### Scenario: Each unsafe name is refused with its reason

- **GIVEN** an archive holding one good member and one of `../evil.txt` (`parent`), `/abs.txt` and
  `//server/share/x` (`absolute`), a literal `a\..\..\b.txt` and `a\b.txt` written so the
  backslash survives on every platform (`backslash`), `C:/x.txt`, `C:x.txt` and `a.txt:stream`
  (`colon`), `CON` and `aux.txt` (`reserved`), `a.` and `a ` (`trailing`), and `` and `a/./b`
  (`empty`)
- **WHEN** `safe_extract` runs on each
- **THEN** `UnsafeArchive` is raised naming the reason given, and the destination's parent lists
  the same entries before and after

#### Scenario: A symlink is refused and an ordinary mode is not

- **GIVEN** a member created on Unix with mode `S_IFLNK | 0o777`, and another with mode `0o100644`
- **WHEN** `safe_extract` runs on each
- **THEN** the first raises `UnsafeArchive` naming `symlink` and the second extracts

#### Scenario: Names that collide on a case-insensitive disk are refused

- **GIVEN** an archive with `A.txt` and `a.txt`, with `ß.txt` and `SS.txt`, with NFC and NFD
  spellings of `é.txt`, with two identical names, and with a file `a` and a file `a/b`
- **WHEN** `safe_extract` runs on each
- **THEN** it raises `UnsafeArchive` naming `duplicate`, or `clash` for the last

#### Scenario: Declared sizes over the cap are refused

- **GIVEN** `MAX_EXTRACT_BYTES` patched to 10 and an archive declaring more
- **WHEN** `safe_extract` runs
- **THEN** it raises `UnsafeArchive` naming `size` before writing anything

#### Scenario: Bytes written are counted whatever the declared sizes say

- **GIVEN** an archive whose member declares a small size and holds more data than the patched cap
- **WHEN** `safe_extract` runs
- **THEN** it raises an error, the destination is absent or empty and no temporary directory
  remains

#### Scenario: An encrypted member is refused

- **GIVEN** an archive with an encrypted member
- **WHEN** `safe_extract` runs
- **THEN** it raises `UnsafeArchive` naming `encrypted`

#### Scenario: A corrupt member part-way through leaves nothing

- **GIVEN** an archive whose second member has a corrupted CRC
- **WHEN** `safe_extract` runs
- **THEN** it raises, the destination is absent or empty, and the parent lists the same entries
  before and after

#### Scenario: A non-empty destination is refused

- **GIVEN** a destination that holds a file
- **WHEN** `safe_extract` runs
- **THEN** it raises `UnsafeArchive` naming `not empty` and the file is untouched

#### Scenario: Nested archives stay packed

- **GIVEN** an archive holding `inner.zip`
- **WHEN** `safe_extract` runs
- **THEN** `inner.zip` is extracted as one file and its members are not

### Requirement: Untrusted content is never executed or followed

`mosquito_cfd.fly.describe.describe_file(path)` SHALL NOT load pickle, PDF, zip or unknown files:
each gives `{"kind": <kind>, "nodes": []}`. An `npz` file SHALL be listed member by member, one
node per member with its name and declared size, and no member SHALL be loaded. An `npy` file
SHALL have its header read without `np.load`, and an object-dtype file SHALL be recorded as one
`opaque` node at `/` without loading data. HDF5 soft and external links SHALL be recorded as
`link` nodes and never dereferenced. HDF5 datasets with external raw storage or virtual-dataset
mappings SHALL be recorded with their shape, dtype and a `storage` field (`external` or
`virtual`), with no statistics and without reading their data. MATLAB v7.3 object references
SHALL be followed to a bounded depth; deeper references and null references SHALL be recorded as
`opaque`. Files SHALL be opened read-only, and HDF5 files with file locking off.

#### Scenario: A pickle is not loaded

- **GIVEN** a pickle whose `__reduce__` would create a marker file if loaded
- **WHEN** `describe_file` describes it
- **THEN** it returns `{"kind": "pickle", "nodes": []}` and the marker file does not exist

#### Scenario: PDF, zip and unknown files are not opened

- **GIVEN** a PDF, a zip and an unknown file
- **WHEN** `describe_file` describes each
- **THEN** each gives its kind and an empty node list

#### Scenario: An npz is listed, not loaded

- **GIVEN** an npz holding `a.npy` and an object-dtype `b.npy`
- **WHEN** `describe_file` describes it
- **THEN** it lists both members with their declared sizes and loads neither

#### Scenario: An object-dtype npy is recorded and not loaded

- **GIVEN** an object-dtype `.npy`
- **WHEN** `describe_file` describes it, with `np.load` patched to raise
- **THEN** it returns exactly one node `{"path": "/", "node": "opaque"}`

#### Scenario: An external link is recorded even when its target exists

- **GIVEN** an HDF5 file with an external link `/ext` to `target.h5:/x`, where `target.h5` exists
  beside it and holds `/x`, and the same file with the target absent
- **WHEN** `describe_file` describes each
- **THEN** the node at `/ext` is exactly `{"path": "/ext", "node": "link",
  "link": "external:target.h5:/x"}` both times and nothing is raised

#### Scenario: A soft link is recorded and not copied

- **GIVEN** an HDF5 file with a soft link `/s` to `/g/x`
- **WHEN** `describe_file` describes it
- **THEN** the node at `/s` is exactly `{"path": "/s", "node": "link", "link": "soft:/g/x"}`

#### Scenario: Data stored in other files is not read

- **GIVEN** an HDF5 dataset with external raw storage in a file beside it, and a virtual dataset
  mapping another file
- **WHEN** `describe_file` describes each, with the other file's read access spied on
- **THEN** each node has `storage` set, a shape and a dtype, no `stats`, and the other file is not
  read

#### Scenario: Reference chains stop at the depth limit

- **GIVEN** a MATLAB v7.3 reference dataset that refers to itself, and one holding a null
  reference
- **WHEN** `describe_file` describes each
- **THEN** the first ends in an `opaque` node whose path carries exactly `MAX_REF_DEPTH` `{0}`
  suffixes, and the second records an `opaque` node without raising

#### Scenario: Describing does not change the file

- **GIVEN** one file of each kind
- **WHEN** `describe_file` describes each
- **THEN** each file's SHA-256 is the same before and after

### Requirement: Files are described as node trees

`describe_file(path)` SHALL return `{"kind": ..., "nodes": [...]}` with nodes sorted by `path`.
A node SHALL carry `path` and `node`, one of `dataset`, `group`, `struct`, `cell`, `link`,
`opaque`, `text`, `member` and `unreadable`, and where they apply:
- `shape`, a list of non-negative integers (`[]` for a scalar, `null` for an HDF5 null
  dataspace), and `shape_order: "matlab"` on every node of a MATLAB file, whose shapes are
  reported in MATLAB order (for v7.3 this reverses the HDF5 order);
- `dtype`, the numpy dtype name without byte order (`>f8` is `float64`);
- `attrs`: string and scalar attributes, formatted as values below; bytes decoded as UTF-8 or
  omitted when they do not decode; array and empty attributes omitted; every attribute kept under
  the name it has, including unit-like names (`units`, `unit`, `Units`, `UNITS`) and fill-value
  names (`_FillValue`, `missing_value`, `fill_value`);
- `stats` for real numeric datasets only (integer and floating dtypes, not bool and not complex):
  `min` and `max` over finite values, or `"none"` when there is none, and integer counts `nan` and
  `inf`; computed in bounded chunks whatever the dataset's shape;
- `step_min` and `step_max` for one-dimensional real numeric datasets with at least two elements:
  the least and greatest difference between consecutive finite elements;
- `elements` and `sampled: true` on a MATLAB v5 struct or cell array with more than one element,
  whose element 0 alone is described beneath it; `elements: 0` with nothing beneath for an empty
  one;
- `sparse: true` for a sparse MATLAB matrix, with shape and dtype and no `stats`;
- `storage`, `link` and `error` as stated elsewhere in this capability.

Values SHALL be formatted as text: integers as exact decimals, floats with `format(x, ".17g")`.
Compound, enum, array, variable-length numeric and reference dtypes outside MATLAB v7.3 SHALL be
`opaque` nodes with shape and dtype text and no `stats`. Variable-length string datasets, bool,
complex, char and logical data SHALL have no `stats`. MATLAB v7.3 files SHALL be described as
HDF5 with the `#refs#` group hidden and a reference dataset shown as a `cell` whose first element
is described at `path + "{0}"`. MATLAB v5 files are loaded whole by scipy: variables beginning
`__` are skipped, function handles and MATLAB objects are `opaque`, and a cell array's first
element is described at `path + "{0}"`. A text file SHALL be one `text` node at `/` whose attrs
hold `lines` (the count of `\n`, plus one when the file does not end in one) and `first_line`
(at most 200 characters, without a byte-order mark or `\r`). A file of any kind that is corrupt or
truncated SHALL give a node `{"path": <where reading stopped>, "node": "unreadable",
"error": <exception class name>}` instead of raising.

#### Scenario: A dataset is described by shape, type, attributes and statistics

- **GIVEN** an HDF5 file with `/g/x` = float64 `[[1, 2], [3, nan]]` and attributes
  `units="mm"`, `scale=2.5`
- **WHEN** `describe_file` describes it
- **THEN** the node is exactly `{"path": "/g/x", "node": "dataset", "shape": [2, 2],
  "dtype": "float64", "attrs": {"scale": "2.5", "units": "mm"}, "stats": {"min": "1",
  "max": "3", "nan": 1, "inf": 0}}` and `/g` is listed as `{"path": "/g", "node": "group"}`

#### Scenario: No finite value gives none

- **GIVEN** an all-NaN dataset, an empty dataset, and a dataset holding only `inf` and `-inf`
- **WHEN** each is described
- **THEN** `min` and `max` are `"none"` in each, and the counts are `nan` and `inf` as held

#### Scenario: Integers are exact and floats round-trip

- **GIVEN** an int64 dataset holding `2**62 + 1`, a uint64 dataset holding its maximum, and a
  float64 dataset holding `0.1`
- **WHEN** each is described
- **THEN** `max` is the exact decimal of each integer, and the float's `max` parses back to
  `0.1` exactly

#### Scenario: Data without real numeric statistics

- **GIVEN** bool, complex and variable-length string datasets
- **WHEN** each is described
- **THEN** each node has a dtype and no `stats`

#### Scenario: Dtype names ignore byte order

- **GIVEN** a big-endian `>f8` dataset
- **WHEN** it is described
- **THEN** its dtype is `float64` and its statistics are correct

#### Scenario: Scalar and null datasets

- **GIVEN** a scalar dataset and a dataset with a null dataspace
- **WHEN** each is described
- **THEN** the first has `shape: []` and statistics, the second `shape: null` and none

#### Scenario: Unusual dtypes are recorded as opaque

- **GIVEN** compound, enum, array, variable-length numeric and object-reference datasets in a
  plain HDF5 file
- **WHEN** each is described
- **THEN** each is an `opaque` node with shape and dtype text and no `stats`

#### Scenario: Unit-like and fill attributes keep their names

- **GIVEN** datasets with attributes `unit`, `Units`, `UNITS` and `_FillValue`, an array
  attribute, an `h5py.Empty` attribute, a non-UTF-8 bytes attribute and an `np.float32(0.1)`
  attribute
- **WHEN** each is described
- **THEN** the first four appear under their own names, the next three are omitted, and the
  last is `format(float(np.float32(0.1)), ".17g")`

#### Scenario: A time vector shows its step

- **GIVEN** a one-dimensional dataset `[0, 2, 4, 7]`
- **WHEN** it is described
- **THEN** `step_min` is `"2"` and `step_max` is `"3"`

#### Scenario: Statistics are the same in chunks

- **GIVEN** a `(1, 10)` dataset, the chunk size patched to 3, and reads spied on
- **WHEN** it is described
- **THEN** the statistics equal those computed unchunked and no read exceeds the chunk size

#### Scenario: Names keep their characters

- **GIVEN** a dataset named `φ`
- **WHEN** it is described
- **THEN** its path is `/φ`

#### Scenario: MATLAB v7.3 shapes are in MATLAB order

- **GIVEN** a 2×3 array saved with `scipy.io.savemat` and the same array written as MATLAB v7.3
- **WHEN** each is described
- **THEN** both nodes have `shape: [2, 3]` and `shape_order: "matlab"`

#### Scenario: MATLAB v7.3 references are shown as cells

- **GIVEN** a MATLAB v7.3 file whose `/c` holds object references into `/#refs#/a`
- **WHEN** it is described
- **THEN** `/c` is a `cell`, `/c{0}` describes the referenced dataset, and no path starts with
  `/#refs#`

#### Scenario: MATLAB v5 variables

- **GIVEN** a MATLAB v5 file with a numeric array, a struct with fields `force` and `t`, a cell
  array, a function handle and a variable `__header_extra`
- **WHEN** it is described
- **THEN** the array has its shape, `/s` is a `struct` with `/s/force` and `/s/t` beneath, `/c` is
  a `cell` with `/c{0}` described, the handle is `opaque`, and no path starts with `/__`

#### Scenario: Only element 0 of a struct array is described

- **GIVEN** a 1×3 struct array whose elements hold fields of different shapes
- **WHEN** it is described
- **THEN** the struct node has `elements: 3` and `sampled: true`, and the fields beneath are
  element 0's

#### Scenario: Empty and sparse MATLAB data

- **GIVEN** a 0×0 struct array, an empty cell array and a sparse matrix in a MATLAB v5 file
- **WHEN** it is described
- **THEN** the first two have `elements: 0` and nothing beneath, and the third has
  `sparse: true` and no `stats`

#### Scenario: A numeric npy

- **GIVEN** a Fortran-ordered float64 `.npy`, and a 0-d `.npy`
- **WHEN** each is described
- **THEN** each is one `dataset` node at `/` with its numpy shape, dtype and statistics

#### Scenario: A text file

- **GIVEN** a UTF-8 file with a byte-order mark, CRLF line endings, no final newline and a first
  line of 201 characters
- **WHEN** it is described
- **THEN** it is one `text` node at `/` whose `first_line` is the first 200 characters without
  the mark and `lines` counts every line

#### Scenario: A corrupt file is recorded, not raised

- **GIVEN** a truncated HDF5 file, a truncated MATLAB v5 file and an `.npy` whose header promises
  more data than it holds
- **WHEN** each is described
- **THEN** each gives an `unreadable` node naming the exception class, and nothing is raised

### Requirement: Inventories are built only from verified files

`mosquito_cfd.fly.inventory.build_inventory(source, source_dir, scratch)` SHALL verify every file
of a `dataset` source against the manifest before describing any, and SHALL refuse a source
directory holding a file, subdirectory or symlink the manifest does not list. It SHALL extract
each archive into a new directory under `scratch`, never beside the data, and describe each
member, with member paths in POSIX form relative to the archive root. It SHALL return
`{"schema": 1, "tool": ..., "source_id": ..., "files": [...]}` with `files` and `members` sorted
by name and, per described file or member, a `structure` signature: the SHA-256 of the sorted
lines `path|node|dtype|ndim|units`, where `units` lists the node's unit-like attributes, so files
that differ only in length share a signature. A `paper` source's files SHALL carry only name,
bytes, sha256 and kind; a `git` source SHALL give `files: []`.

#### Scenario: Files and members are listed

- **GIVEN** a source directory with one HDF5 file and a zip of two MATLAB v5 files
- **WHEN** `build_inventory` runs
- **THEN** both files are listed, the zip with its two members, each with a structure signature

#### Scenario: Every file is verified before any is described

- **GIVEN** a source of two files whose second does not match the manifest, with `describe_file`
  spied on
- **WHEN** `build_inventory` runs
- **THEN** it raises `ValueError` and `describe_file` was not called

#### Scenario: Anything the manifest does not list is refused

- **GIVEN** a source directory holding an extra file, an extra subdirectory or a symlink
- **WHEN** `build_inventory` runs on each
- **THEN** it raises `ValueError` naming the entry

#### Scenario: A missing file is named

- **GIVEN** a manifest file absent from the source directory
- **WHEN** `build_inventory` runs
- **THEN** `FileNotFoundError` is raised naming it

#### Scenario: Extraction happens in scratch

- **GIVEN** a source directory holding a zip
- **WHEN** `build_inventory` runs
- **THEN** the source directory lists the same entries before and after

#### Scenario: Papers and git sources are listed only

- **GIVEN** a paper source with one PDF and a git source
- **WHEN** `build_inventory` runs on each
- **THEN** the paper's file carries exactly name, bytes, sha256 and kind, and the git source
  gives `files: []`

#### Scenario: The signature ignores length but not type or units

- **GIVEN** two files with the same nodes and different lengths, two that differ in one dtype,
  and two that differ in one `units` attribute
- **WHEN** their signatures are computed
- **THEN** the first two are equal, and the others differ

### Requirement: Inventory text is canonical and deterministic

`dumps(inventory)` SHALL produce JSON with sorted keys, `indent=1`, non-ASCII characters kept,
LF line endings and one trailing newline. `write_inventory` SHALL write exactly
`dumps(inventory)` encoded as UTF-8, with no newline translation. An inventory SHALL contain
neither the data root, the source directory nor the scratch directory, in any form (as given,
JSON-escaped, POSIX), nor their names.

Determinism SHALL be shown in two ways: two builds of the same files in one process give
byte-identical text, and a golden inventory built from fixed synthetic bytes (a text file, an
`.npy` and a zip with fixed timestamps, no HDF5) equals the committed
`tests/fixtures/fly/golden_inventory.json` on every platform the suite runs on, Linux in CI and
Windows on the development host. The inventory does not record library versions; an upgrade of
h5py, scipy or numpy may change it, and the data-gated rebuild test is what detects that.

#### Scenario: Keys are sorted whatever the insertion order

- **GIVEN** an inventory whose keys were inserted out of order
- **WHEN** `dumps` renders it
- **THEN** the text equals `json.dumps(inv, sort_keys=True, indent=1, ensure_ascii=False) + "\n"`,
  holds no carriage return, and parses back to the inventory

#### Scenario: Members are sorted whatever the archive order

- **GIVEN** a zip whose members were written in reverse name order
- **WHEN** the inventory is built
- **THEN** `members` is sorted by path

#### Scenario: Files are written as UTF-8 with LF

- **GIVEN** an inventory holding a node named `φ`
- **WHEN** `write_inventory` writes it
- **THEN** the file's bytes equal `dumps(inv).encode("utf-8")`

#### Scenario: A rerun gives the same bytes

- **GIVEN** one source directory
- **WHEN** it is built twice into different scratch directories
- **THEN** the two texts are equal

#### Scenario: The golden inventory is the same on every platform

- **GIVEN** the golden source rebuilt from its fixed bytes
- **WHEN** its inventory is rendered
- **THEN** the text equals the committed golden file byte for byte

#### Scenario: No local path leaks into an inventory

- **GIVEN** an inventory built from a temporary data root
- **WHEN** its text is searched
- **THEN** none of the root, source and scratch paths appears as given, JSON-escaped or in POSIX
  form, and none of their names appears

### Requirement: Committed inventories are consistent with the manifest

Without the data, the suite SHALL check that:
- the committed inventory file names under `examples/fly_data/inventory/` are exactly the
  manifest's source ids, and the manifest's ids are exactly the expected sources less those
  recorded as not obtained, each with a reason;
- each inventory's `schema`, `tool` and `source_id` are the current ones, and its files' names,
  sizes and SHA-256 values equal the manifest's;
- each committed file equals `dumps` of its own parsed content;
- each stored `structure` equals the signature recomputed from its nodes;
- every node is well formed: a known node type, shapes of non-negative integers, statistics that
  parse as exact integers or round-trip through `.17g`, integer counts, and nodes sorted by path.

Where `FLY_DATA_ROOT` is set, a data-gated test SHALL rebuild every committed inventory from the
files and require the committed text exactly. A committed inventory whose source directory is
missing SHALL fail that test, and its message SHALL state how many inventories were rebuilt. The
committed inventories are checked against the files only where `FLY_DATA_ROOT` is set; CI checks
their consistency, not their origin.

#### Scenario: Inventory files match the manifest's ids

- **GIVEN** a synthetic inventory directory with one file more, then one fewer, than the
  manifest's ids
- **WHEN** the consistency check runs
- **THEN** it reports the extra and the missing id

#### Scenario: Unobtained sources are accounted for

- **GIVEN** an expected source that is neither in the manifest nor recorded as not obtained
- **WHEN** the check runs
- **THEN** it reports that source

#### Scenario: File identities agree with the manifest

- **GIVEN** an inventory whose file size or SHA-256 differs from the manifest's
- **WHEN** the check runs
- **THEN** it reports that file

#### Scenario: A hand edit is caught without the data

- **GIVEN** a committed-style inventory with a reordered key, a CRLF line, or a node edited
  without recomputing its signature
- **WHEN** the check runs
- **THEN** it reports the file as not canonical, or the signature as stale

#### Scenario: Malformed nodes are caught

- **GIVEN** a node with an unknown type, a negative shape entry, `min` `"1.0000001x"`, a float
  `nan` count, or nodes out of order
- **WHEN** the check runs
- **THEN** it reports each

#### Scenario: The rebuild fails on a missing source directory

- **GIVEN** `FLY_DATA_ROOT` set and one committed inventory's source directory absent
- **WHEN** the data-gated rebuild test runs
- **THEN** it fails naming that source and the count of inventories rebuilt

### Requirement: Inventories can be queried and regenerated

`has_field(inventory, file, path, member=None)` SHALL be true only when a node with that path
exists in that file or, for an archive, in that member. A path in an archive file SHALL require
`member`; a `member` given for a file that is not an archive SHALL give false.

`python -m mosquito_cfd.fly.inventory <source_id> ...` and `... --all` SHALL write one inventory
per source to the inventory directory, reading data under `FLY_DATA_ROOT` and using a temporary
scratch directory. The command SHALL exit non-zero, naming the problem, when the variable is
unset, when a source id is not in the manifest, or when a source directory is missing.

#### Scenario: Fields are found where they are

- **GIVEN** an inventory where `main.h5` holds `/g/x` and `data.zip` holds member `runs/a.mat`
  with `/a`, and member `runs/b.mat` without it
- **WHEN** `has_field` is asked
- **THEN** `/g/x` in `main.h5` is found and `/g/missing` is not; `/a` in `runs/a.mat` is found;
  `/a` in `data.zip` without a member, `/a` in `runs/b.mat`, and `/g/x` in `main.h5` with a
  member are not

#### Scenario: The command line names what is missing

- **GIVEN** the variable unset; then a valid root with an unknown id; then `--all` with one
  source directory missing
- **WHEN** the command runs
- **THEN** it exits non-zero naming `FLY_DATA_ROOT`, the id, and the directory respectively

#### Scenario: The command line writes inventories

- **GIVEN** a synthetic manifest and data root, with the inventory directory patched to a
  temporary directory
- **WHEN** the command runs with `--all`
- **THEN** it exits 0 and writes one inventory per source, which `load_inventory` reads back

### Requirement: Nothing downloaded is committed

No dataset content and no PDF SHALL be committed by this change, whatever the licence. The
repository holds names, shapes, types, stated units, summary statistics and checksums only.

A test over `git ls-files` SHALL require that:
- tracked files under `examples/fly_data/` and `docs/fly/` are `.json` or `.md` and each is no
  larger than a fixed cap;
- no tracked file anywhere has the size and SHA-256 of a file in the manifest;
- no string in a committed JSON file under `examples/fly_data/`, read after JSON parsing so that
  escaped backslashes are seen, holds a drive-letter path, `/home/`, `/Users/`, `/mnt/`, `/hpi/`
  or, when `FLY_DATA_ROOT` is set, its value.

The check SHALL be a function over an explicit list of tracked files and their bytes, so a test
can feed it a bad list.

#### Scenario: Only JSON and Markdown under the fly paths

- **GIVEN** a tracked list holding `examples/fly_data/x.mat` and `docs/fly/paper.pdf`
- **WHEN** the check runs
- **THEN** it reports both

#### Scenario: A tracked file over the cap is reported

- **GIVEN** a tracked JSON file under `examples/fly_data/` larger than the cap
- **WHEN** the check runs
- **THEN** it reports it

#### Scenario: A downloaded file committed anywhere is caught

- **GIVEN** a tracked file elsewhere in the tree whose bytes hash to a manifest file's SHA-256
- **WHEN** the check runs
- **THEN** it reports the file and the manifest entry

#### Scenario: A local path in committed JSON is caught

- **GIVEN** a committed JSON string `C:\\Users\\x\\data` as JSON text, and one holding the value
  of `FLY_DATA_ROOT`
- **WHEN** the check runs
- **THEN** it reports both

### Requirement: Fly sourced values carry a source, a locator and their meaning

The module `mosquito_cfd.fly.registry` SHALL hold every fly literature and code value in one
registry, `SOURCED`, keyed by entry name. Each frozen `FlyValue` SHALL carry, and construction
SHALL raise `ValueError` for any breach of:
- `name`, fully matching `[a-z0-9_]+` and equal to its key;
- `quantity`, a key of `QUANTITIES`, the controlled vocabulary of what is measured. It keeps
  distinct quantities apart: dynamic and kinematic viscosity are different quantities, and each
  definition of a length (for example hinge to tip, rotation axis to tip) is its own quantity.
  Each quantity states whether it is dimensionless and lists keywords for the restatement scan;
- `value`, a finite number (not a bool) or `None`; `value_high` for a range; `qualifier` in
  {`=`, `≈`, `<`, `≤`, `>`, `≥`, `range`}, where `range` requires a `value_high` greater than
  `value` and any other qualifier forbids it;
- `unit` and `unit_basis` in {`printed`, `implied by unit system`, `documented elsewhere`}. When
  the basis is not `printed`, `unit_source_id` and `unit_locator` SHALL name where the unit is
  stated. An empty unit is allowed only with basis `printed` for a dimensionless quantity;
- `convention`, required when the unit is an angle (`°`, `deg`, `rad` and their spellings), with
  a value in {`peak-to-peak`, `half-amplitude`, `absolute`, `error magnitude`, `mean`}, or a
  frequency or rate (`Hz`, `s^-1`, `rad/s`, `fps` and their spellings), with a value in
  {`cycles per second`, `angular`, `frames per second`}; empty otherwise;
- `subject` in {`animal`, `robot`, `model`, `simulation`, `dataset`}; `species` in
  {`D. hydei`, `D. melanogaster`, `mixed`, `not applicable`}, naming the animal a robot or model
  entry represents, so `not applicable` is refused for subjects `animal`, `robot` and `model`;
  `retargeted`, true when the value comes from animal data replayed on a model of another animal;
- `condition` in {`hovering`, `steady free flight`, `free flight, all`, `manoeuvre`,
  `tethered flight`, `robot experiment`, `simulation setting`, `simulation result`,
  `dataset description`, `morphology`, `assumption`};
- `side` in {`robot`, `animal`, `not applicable`}, required to be `robot` or `animal` for
  subject `robot`, since a robot study prints constants for both sides of its scaling;
- `kind` in {`primary`, `secondary`}; `secondary`, for a value seen only in a source quoting
  another (including a rounded citation), requires a non-empty note;
- `source_id`, an id in the manifest; one entry has one source, so a value printed in a paper and
  in code are two entries (suffixes `_paper` and `_code`);
- `locator`, non-empty, identifying one printed number: a table cell, line, sentence, equation or
  `path:line`. A locator that names only a page is refused;
- `effective` in {`in effect`, `overridden`, `default only`, `not applicable`}: `not applicable`
  exactly when the source is not a git source; `overridden` requires `override_locator`;
- `element` and `of_length`, both set or both unset, for a value that is one member of a printed
  list (`0 ≤ element < of_length`, `of_length ≥ 2`);
- `quote`, verbatim, at most 240 characters, required when `value` is not `None`. With `element`
  set, the `element`-th number of `numbers_in(quote)` SHALL equal the value; otherwise the quote
  SHALL contain the value as a number token and, for basis `printed` with a non-empty unit, the
  unit after it. A range's quote SHALL contain both bounds;
- `spread` and `spread_kind` in {`sd`, `sem`, `ci95`, `range`, `iqr`}, both set or both unset,
  the spread finite and non-negative; `n` and `n_of` in {`animals`, `sequences`, `wingbeats`,
  `runs`, `clips`}, both set or both unset, `n` a positive integer and not a bool;
- `conflict_group`: entries from sources that disagree on one quantity share a group, and each
  group has at least two members whose values or units differ;
- `note`, required when `value` is `None`, saying why.

The registry SHALL hold no derived value: anything computed from entries is computed in code.
This change reads no value off a figure; a value printed only in a figure is entered as
`value=None` with a note.

`value(name)` SHALL raise `KeyError` for an unknown name and `ValueError` when the value is
`None`, when the qualifier is not `=`, or when the entry belongs to a conflict group with no
recorded resolution in `CONFLICT_RESOLUTIONS`.

#### Scenario: A malformed entry is refused

- **GIVEN** a valid entry changed in one field: an unknown quantity, species or condition; a NaN,
  infinite or `True` value; `value=None` with an empty note; an empty or 241-character quote with
  a value; kind `secondary` with an empty note; a negative or NaN spread; `n` of `0`, `-1`, `1.5`
  or `True`; a whitespace-only locator; or an empty name
- **WHEN** it is constructed
- **THEN** `ValueError` is raised

#### Scenario: An angle needs a convention

- **GIVEN** an entry with unit `°` and an empty convention, and one with unit `Hz` and convention
  `peak-to-peak`
- **WHEN** each is constructed
- **THEN** `ValueError` is raised

#### Scenario: A unit not printed needs its own locator

- **GIVEN** an entry with basis `implied by unit system` and no unit locator, and an entry with an
  empty unit for a quantity that is not dimensionless
- **WHEN** each is constructed
- **THEN** `ValueError` is raised

#### Scenario: Robot and model entries name the animal represented

- **GIVEN** a robot entry with species `not applicable`, and a robot entry with side
  `not applicable`
- **WHEN** each is constructed
- **THEN** `ValueError` is raised

#### Scenario: Code values say whether they are in effect

- **GIVEN** an entry from a git source with `effective` `not applicable`, an entry from a paper
  with `effective` `in effect`, and an `overridden` entry with no override locator
- **WHEN** each is constructed
- **THEN** `ValueError` is raised

#### Scenario: Paired fields come together

- **GIVEN** an entry with `element` but no `of_length`, a spread with no kind, an `n` with no
  `n_of`, a `range` with no upper bound, and an upper bound with qualifier `=`
- **WHEN** each is constructed
- **THEN** `ValueError` is raised

#### Scenario: A page alone is not a locator

- **GIVEN** an entry whose locator is `p. 12`
- **WHEN** it is constructed
- **THEN** `ValueError` is raised

#### Scenario: A list element is checked at its position

- **GIVEN** a quote `a b c = 2.0 0.75 3.5` and entries with values `0.75` at element 1 and `0.75`
  at element 2
- **WHEN** each is constructed
- **THEN** the first is accepted and the second refused

#### Scenario: The quote holds the value with its unit

- **GIVEN** a printed unit `mm`, a value `0.75`, and quotes `length 0.75 mm` and
  `0.75 of 3 m`
- **WHEN** each entry is constructed
- **THEN** the first is accepted and the second refused

#### Scenario: An unknown value with a note is allowed

- **GIVEN** an entry with `value=None`, an empty quote and a note saying the source prints the
  value only in a figure
- **WHEN** it is constructed
- **THEN** no error is raised

#### Scenario: Only plain values are returned by value()

- **GIVEN** entries with qualifier `<`, with `value=None`, and in an unresolved conflict group, and
  an unknown name
- **WHEN** `value` is called for each
- **THEN** it raises `ValueError` for the first three and `KeyError` for the last

#### Scenario: Conflict groups hold real disagreements

- **GIVEN** a registry with a conflict group of one member, and one whose two members have equal
  values and units
- **WHEN** the registry check runs
- **THEN** it reports both groups

#### Scenario: The registry agrees with the manifest and its own keys

- **GIVEN** a synthetic registry with an unknown source id and a key that differs from its
  entry's name, then the committed registry
- **WHEN** the registry check runs on each
- **THEN** it reports both problems in the first and nothing in the second, and the committed
  names equal the required-names list

### Requirement: Sourced values are second-read independently and the reads are committed

Every entry in `SOURCED` and `FIELD_UNITS` SHALL have one recorded second read in
`examples/fly_data/second_reads/<source_id>.json`, holding the prompt given and the raw answer
returned. The second reader SHALL be given only the entry name, a one-line description of what to
look for, the source file and the locator, never the value, unit, qualifier, convention or quote.
The answer SHALL be either `no number printed there` or a record with `value_text`, `unit`,
`qualifier`, `convention` and `quote`.

The checks SHALL be functions over an explicit registry and explicit reads, and SHALL report:
- an entry with no recorded read, or a read for no entry;
- for an entry with a value: a `value_text` that does not hold exactly one number (two for a
  range) equal to the value (and upper bound), a unit that differs after normalisation by an
  explicit alias table in which angular and cyclic units never alias, a qualifier or convention
  that differs, or a quote that does not contain the value (at position `element` when set);
- for an entry with `value=None`: any answer other than `no number printed there`;
- a prompt that, outside its locator and file name, contains a number equal to the value, the
  unit as a word, or the quote.

#### Scenario: A disagreeing value is reported

- **GIVEN** a synthetic entry and a recorded read whose `value_text` holds a different number
- **WHEN** the check runs
- **THEN** it reports the entry

#### Scenario: A different unit is reported

- **GIVEN** an entry in `ms` and a read in `s`, and an entry in `Hz` and a read in `rad/s`
- **WHEN** the check runs
- **THEN** it reports both, while `°` against `deg` is not reported

#### Scenario: A different qualifier or convention is reported

- **GIVEN** an entry with qualifier `<` read as `=`, and an entry `peak-to-peak` read as
  `half-amplitude`
- **WHEN** the check runs
- **THEN** it reports both

#### Scenario: A value with extra numbers is not accepted

- **GIVEN** a read whose `value_text` is `Table 2: 0.75`
- **WHEN** the check runs
- **THEN** it reports the entry

#### Scenario: An unknown value must be read as unknown

- **GIVEN** an entry with `value=None` whose read reports a number
- **WHEN** the check runs
- **THEN** it reports the entry

#### Scenario: Every entry has a read

- **GIVEN** a registry entry with no recorded read
- **WHEN** the check runs
- **THEN** it reports the entry

#### Scenario: A prompt that leaks the answer is reported

- **GIVEN** a prompt that contains the value outside its locator, and one that contains the quote
- **WHEN** the check runs
- **THEN** it reports both, while a locator that happens to hold the same digits is not reported

#### Scenario: The committed reads agree

- **GIVEN** the committed registry and second reads
- **WHEN** the checks run
- **THEN** they report nothing

### Requirement: Numbers are parsed from text as printed

`mosquito_cfd.fly.numbers.numbers_in(text)` SHALL return every number in `text`, in order, as a
float, and is the parser used by the registry, the second-read checks and the restatement scan.
It SHALL read: signs from `-`, `+` and the Unicode minus, but not a hyphen or en dash between two
numbers, which separates a range; decimals with or without a leading or trailing digit; exponent
forms `e`, `× 10^n`, `x 10^n` and `× 10` followed by superscript digits and sign, each parsed as
the equivalent `e` literal; a comma followed by exactly three digits, or a thin or narrow
no-break space followed by exactly three digits, as a thousands separator; any other comma or
space as a separator. It lives in product code because the registry checks are product code. On
text holding only unsigned plain decimals it SHALL agree with `tests/_spec_claims.number_tokens`,
which is sign-blind and does not read exponents, so that parser is not reused.

#### Scenario: Printed forms are read as numbers

- **GIVEN** the texts `3.25 apples and 17 pears`, `[2.0, 0.75, 3.5]`, `[1,2,3]`, `4e-07`,
  `4.25 × 10⁻³`, `4.25 × 10^-3`, `1,234`, `1,234,567`, `1 234` with a thin space, `2–3`, `2-3`,
  `x=-5`, `−12` with a Unicode minus, `17.`, `.5` and `no digits`
- **WHEN** `numbers_in` reads each
- **THEN** it returns `[3.25, 17.0]`, `[2.0, 0.75, 3.5]`, `[1.0, 2.0, 3.0]`, `[4e-07]`,
  `[float("4.25e-3")]` twice, `[1234.0]`, `[1234567.0]`, `[1234.0]`, `[2.0, 3.0]` twice, `[-5.0]`,
  `[-12.0]`, `[17.0]`, `[0.5]` and `[]`

#### Scenario: The fly parser agrees with the mosquito tokeniser on plain decimals

- **GIVEN** texts holding only unsigned plain decimals
- **WHEN** both parsers read them
- **THEN** `numbers_in` equals the floats of `number_tokens`

### Requirement: Code-sourced values cite the line in effect

A git source SHALL be cloned to its directory under `FLY_DATA_ROOT` at the manifest's commit, and
read with `git show <commit>:<path>`; no code from it is run. An entry from a git source SHALL
quote the whole line at its `path:line` locator, and SHALL record in `effective` whether that
line is the value the model or task actually uses, after any other file or code that overrides
it, with `override_locator` naming the override. The order and meaning of MuJoCo's ellipsoid
fluid coefficients SHALL be cited from a MuJoCo git source at the version the stack pins, from
its documentation file and its engine source.

Where `FLY_DATA_ROOT` is set, a test SHALL require each git entry's quote to equal its locator's
line, stripped, at the manifest's commit.

#### Scenario: A code quote that is not the line fails

- **GIVEN** a synthetic git repository in a temporary directory, a commit, and an entry whose
  quote differs from the line at its locator
- **WHEN** the code-quote check runs
- **THEN** it reports the entry, and reports nothing once the quote equals the line

#### Scenario: A missing clone fails when the data root is set

- **GIVEN** `FLY_DATA_ROOT` set and a git source with no clone in its directory
- **WHEN** the data-gated test runs
- **THEN** it fails naming the source

### Requirement: Units documented outside a file are recorded separately

A documented unit SHALL be recorded as a `FieldUnit`: a unit or convention that a file does
not state but its documentation does (a README in the deposit, a data descriptor, the paper's
supplement) goes in `FIELD_UNITS` with `source_id`, `file`, `member`, `path`, `unit`,
`convention`, `locator` and `quote`, and is second-read under the same rule as sourced values. Its field SHALL exist by
`has_field` in the committed inventory. A README or text file inside a deposit MAY be cited as
`file:line`; where `FLY_DATA_ROOT` is set, a test SHALL require the quote to appear at that line.
A documented unit SHALL be rendered marked as documented and never merged with a unit the file
states.

#### Scenario: A documented unit must name a real field

- **GIVEN** a `FieldUnit` whose path is not in the inventory
- **WHEN** the check runs
- **THEN** it reports the entry

#### Scenario: Documented and stated units are shown apart

- **GIVEN** a node with a `units` attribute `mm` and a `FieldUnit` for the same node giving `m`
- **WHEN** the inventory block is rendered
- **THEN** the units cell shows `mm [file]` and `m [doc]`

#### Scenario: A README quote is at its line

- **GIVEN** `FLY_DATA_ROOT` set and a `FieldUnit` citing `README.txt:3`
- **WHEN** the data-gated test runs
- **THEN** it requires the quote to appear in line 3 of that file

### Requirement: Generated blocks equal their rendering

`tests/_fly_blocks.py` SHALL render, check and rewrite marked blocks in two pages, with markers
`<!-- fly:<name> begin (generated by tests/_fly_blocks.py) -->` and `<!-- fly:<name> end -->`:
- `docs/fly/data-inventory.md`: `sources` (id, citation, DOI, licence, files, total bytes,
  retrieved; and each source not obtained with its reason), `inventory` (per source and file: kind;
  nodes with path, node, dtype, shape with its order, units, and `element 0 of N` for sampled
  structs) and `findings` (id, question, status, answer, evidence, note);
- `docs/fly/sourced-values.md`: `values` (name, quantity, qualifier with value and unit,
  convention, subject, species, condition, side, source, locator, kind, effective, note), with the
  members of each conflict group shown together.

Rendering SHALL follow these rules:
- archive members that share a structure render once, headed "N files with this structure" with
  the first and last member path; the other members are listed only in the committed JSON, which
  the page says; each shape axis that varies renders as a range;
- the units column shows each unit-like attribute as `<value> [file]` and each documented unit
  as `<value> [doc]`, and is otherwise empty, never inferred;
- a value renders as `repr(float)` without a trailing `.0`, after its qualifier, followed by the
  unit as printed; a range renders both bounds;
- `|` and line breaks in any cell are escaped;
- an empty registry, manifest or findings list renders the single line `_None yet._`. The pages
  are committed with empty blocks in the tooling pull request and filled in the data pull request.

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
the data itself is not in the repository. The fixed prose of `docs/fly/sourced-values.md` SHALL
state that: each number has one home, here, as the source prints it and in the printed unit, not
converted to SI and not carried across species or from robot to animal; `secondary` means seen
only in a source quoting another and is not to be cited as primary; a second read is an
independent re-read of the locator and shows the number was transcribed correctly, not that it
suits a given use; `None` means the source does not print the value; robot and model entries are
not animal measurements. Each page SHALL link to the other.

#### Scenario: The committed pages equal their rendering

- **GIVEN** the committed pages
- **WHEN** `check` runs
- **THEN** it passes, and each block has exactly one marker pair

#### Scenario: A hand edit is caught and the rewrite restores it

- **GIVEN** temporary copies of both pages with one character changed inside a block of each
- **WHEN** `check` runs, then `rewrite` runs twice
- **THEN** `check` names both blocks, the first rewrite restores byte-identical files with no
  carriage return, and the second changes nothing

#### Scenario: Empty inputs render as none yet

- **GIVEN** an empty registry, manifest and findings list
- **WHEN** the blocks are rendered
- **THEN** each renders the single line `_None yet._`

#### Scenario: Members that share a structure are grouped

- **GIVEN** an inventory with three members that share a signature and have shapes `[10, 3]`,
  `[12, 3]` and `[11, 3]`, and a fourth with its own signature
- **WHEN** the inventory block is rendered
- **THEN** it contains `3 files with this structure`, `[10–12, 3]`, and the fourth member alone

#### Scenario: Units are shown only as stated or documented

- **GIVEN** a node with `Units` `mm`, a node with no unit attribute, and a documented unit
- **WHEN** the inventory block is rendered
- **THEN** the cells read `mm [file]`, empty, and the documented value with `[doc]`

#### Scenario: Sampled structs say so

- **GIVEN** a struct node with `elements: 3` and `sampled: true`
- **WHEN** the inventory block is rendered
- **THEN** its row contains `element 0 of 3`

#### Scenario: Values render as printed with their qualifier

- **GIVEN** entries with values `317.0`, `4e-07`, `-12.0` and `0.0003`, one with qualifier `<`, and
  one `range` from `2.0` to `3.0`
- **WHEN** the values block is rendered
- **THEN** the cells read `317`, `4e-07`, `-12` and `0.0003` with their units, `< ` before the
  bounded value, and both range bounds

#### Scenario: Conflicting entries are shown together

- **GIVEN** two entries in one conflict group, entered apart in the registry
- **WHEN** the values block is rendered
- **THEN** their rows are adjacent under the group's name

#### Scenario: Every registry entry reaches the values block

- **GIVEN** the committed registry, each entry's value multiplied by 1.1 in turn
- **WHEN** `check` runs
- **THEN** it names the `values` block each time

#### Scenario: Table cells cannot break the table

- **GIVEN** a locator, an answer and a citation holding `|` and a line break
- **WHEN** the blocks are rendered
- **THEN** each table row stays one line with the same number of cells

#### Scenario: A bad marker leaves every file untouched

- **GIVEN** temporary copies of both pages, one with a marker missing, one duplicated, or one
  reversed
- **WHEN** `rewrite` runs
- **THEN** it raises and neither file changes

#### Scenario: The pages state what they may be relied on for

- **GIVEN** the committed pages
- **WHEN** their fixed prose is read
- **THEN** each required statement is present outside the blocks and each page links to the
  other

### Requirement: Fly documents do not restate registry values

The restatement scan SHALL read the fly documents: `docs/fly/**/*.md`,
`docs/superpowers/specs/*fly*.md` and `openspec/changes/add-fly-*/**/*.md`, plus the `answer` and `note` of every finding in
`examples/fly_data/findings.json`. Plans under `docs/superpowers/plans/` and the mosquito pages
are not scanned. Outside the generated blocks, a scan line is a Markdown paragraph, list item or
table row with its line breaks collapsed.

A scan line SHALL be a hit for a registry entry when `numbers_in` finds a number in it equal to
the entry's value or upper bound and, for an entry with a unit, the unit (normalised through the
alias table, with or without a space, a no-break or thin space between) appears in the same scan
line, or, for an entry without a unit, one of its quantity's keywords does. The scan SHALL be a
function over an explicit registry and explicit `{path: text}`. Files listed in
`ALLOWED_RESTATEMENT` are exempt; it holds only the design doc until the data pull request's last
group empties it. A value written in a different but equivalent unit (a scaled prefix) is not
detected.

#### Scenario: Each printed form of a restated value is caught

- **GIVEN** an entry of `317` `Hz`, an entry of `1234` `fps`, an entry of `-12` `mm` and an entry
  of `4e-07` `kg`, and fly documents holding `317Hz`, `317 Hz` with a no-break space, `317.0 Hz`,
  `317` and `Hz` split across a wrapped line, `317 hertz`, `1,234 fps`, `−12 mm` and `4e-7 kg`
- **WHEN** the scan runs
- **THEN** each line is a hit

#### Scenario: A longer number is not a hit

- **GIVEN** the entry of `317` `Hz` and a fly document holding `2317 Hz`
- **WHEN** the scan runs
- **THEN** nothing is reported

#### Scenario: Unitless values are matched by keyword

- **GIVEN** an entry of `37` for a quantity whose keywords include `runs`, and lines `37 runs`
  and `37 apples`
- **WHEN** the scan runs
- **THEN** only the first is a hit

#### Scenario: Plans and allowlisted files are not hits

- **GIVEN** the same restated value in a plan under `docs/superpowers/plans/`, in a mosquito page,
  and in a file on `ALLOWED_RESTATEMENT`
- **WHEN** the scan runs
- **THEN** nothing is reported for them

#### Scenario: Finding answers are scanned

- **GIVEN** a finding whose answer restates a registry value with its unit
- **WHEN** the scan runs
- **THEN** it reports the finding

#### Scenario: The committed fly documents restate nothing

- **GIVEN** the committed registry and fly documents
- **WHEN** the scan runs
- **THEN** it reports nothing

#### Scenario: The allowlist ends empty

- **GIVEN** the data pull request's last commit
- **WHEN** `test_allowed_restatement_is_empty` runs
- **THEN** `ALLOWED_RESTATEMENT` is empty

### Requirement: Findings cite inventory fields or registry entries that exist

`examples/fly_data/findings.json` SHALL hold `{"schema": 1, "findings": [...]}` with exactly one
finding for each of these ids, and no other:

`flybody_clips_have_wing_angles`, `flybody_clip_species`, `flybody_clip_scale`,
`flybody_clips_map_to_muijres_sequences`, `flybody_wingbeat_pattern_source`,
`flybody_wingbeat_pattern_data_in_hand`, `muijres_s1_body_kinematics`,
`muijres_s1_wing_kinematics`, `muijres_s1_sequence_count`, `muijres_s1_force_sets_exist`,
`muijres_s1_force_set_count`, `muijres_s1_force_frame`, `muijres_s1_force_unit`,
`muijres_s1_force_reference_point`, `muijres_s1_force_inertial_and_gravity_subtraction`,
`muijres_s1_force_scaling`, `muijres_s1_filtering_and_averaging`, `muijres_s1_angle_definitions`,
`muijres_s1_wing_side`, `muijres_s1_time_base`, `muijres_s1_body_mass_per_sequence`,
`muijres_robot_wing_outline`, `muijres_robot_wing_planform`, `melis_robot_wing_planform`,
`melis_robot_scaling_disagreement`, `melis_robot_scaling_in_data_files`,
`melis_robot_commanded_camber`, `melis_robot_force_frame`, `melis_robot_force_unit`,
`paired_wing_body_free_flight`, `van_veen_2019_available`, `van_veen_2019_force_traces`,
`drosophila_body_inertia_source`.

Each finding SHALL carry a non-empty `question` and `answer`, a `status` in {`confirmed`,
`refuted`, `unresolved`}, a `note` and `evidence`. Every evidence item SHALL be exactly one of
`{"inventory": {"source_id", "file", "member", "path"}}` (with `member` present exactly when the
file is an archive), naming a field `has_field` finds that is not `/`, or `{"registry": name}`,
naming an entry in `SOURCED`. A `confirmed` or `refuted` finding SHALL have at least one
evidence item, and its registry evidence SHALL name entries with a value. An `unresolved`
finding SHALL have a non-empty note saying what would settle it. Each answer SHALL name every
evidence item it cites, by path or entry name. Answers come from the committed inventories and
the registry, not from opening the data by hand.

#### Scenario: The findings cover exactly the required questions

- **GIVEN** findings with an id missing, an id repeated, or an id not in the list
- **WHEN** the findings check runs
- **THEN** it reports each

#### Scenario: Status and text are required

- **GIVEN** a finding with status `maybe`, an empty question or answer, a `confirmed` finding
  with no evidence, and an `unresolved` finding with an empty note
- **WHEN** the check runs
- **THEN** it reports each

#### Scenario: Evidence points at something that exists

- **GIVEN** inventory evidence naming a missing field, evidence naming `/`, archive evidence with
  no member, registry evidence naming an unknown entry or one with `value=None` on a
  `confirmed` finding, an item with both kinds, neither kind, or an unknown key
- **WHEN** the check runs
- **THEN** it reports each

#### Scenario: Answers name their evidence

- **GIVEN** a finding whose answer does not mention the path or entry it cites
- **WHEN** the check runs
- **THEN** it reports the finding

#### Scenario: The committed findings pass

- **GIVEN** the committed findings, inventories and registry
- **WHEN** the check runs
- **THEN** it reports nothing
