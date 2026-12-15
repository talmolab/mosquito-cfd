# fly-data-inventory Specification

## Purpose
TBD - created by archiving change add-fly-data-inventory. Update Purpose after archive.
## Requirements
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
- **WHEN** the function behind the fixture is called under `monkeypatch`
- **THEN** the first two raise pytest's skip exception with the stated reason and the third
  raises `ValueError`

### Requirement: Committed fly records are read from the source checkout

`mosquito_cfd.fly.paths.REPO_DATA_DIR` SHALL be `<repository>/examples/fly_data`, computed at
import time without touching the file system. Importing any `mosquito_cfd.fly` module SHALL
succeed when that directory is absent (as in an installed wheel or a Docker image). A function
that reads a committed record SHALL raise `FileNotFoundError` whose message says the records live
under `examples/fly_data/` in a source checkout. A function that lists the inventories or the
second reads SHALL return none when the records directory exists and its `inventory` or
`second_reads` subdirectory does not (no record of that kind has been committed yet), and SHALL
raise that `FileNotFoundError` when the records directory itself is absent.

#### Scenario: The data directory is the repository's

- **GIVEN** a source checkout
- **WHEN** `REPO_DATA_DIR` is read
- **THEN** it equals the repository's `examples/fly_data` directory and that directory exists

#### Scenario: An absent data directory fails only on use

- **GIVEN** a copy of the package with no `examples/fly_data` beside it
- **WHEN** every fly module is imported in a new interpreter, then the readers are called
- **THEN** the import succeeds, `load_inventories()`, `inventory_texts()` and
  `load_second_reads()` raise `FileNotFoundError` naming the records directory, and
  `load_sources()` raises `FileNotFoundError` naming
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

Each source SHALL carry an id (fully matching `[a-z0-9_]+`, not a Windows device name, unique),
a kind (`dataset`, `paper`
or `git`), a citation, a DOI (empty only for kind `git`), a licence as the landing page states
it (an SPDX id or `none stated`), a landing URL, a retrieval date in `YYYY-MM-DD` form, its files
(none for kind `git`, at least one otherwise), a commit (40 lowercase hexadecimal characters for
kind `git`, empty otherwise) and a note.

Each file SHALL carry a plain name with no directory part: a name with no `/` that
`safe_extract` would accept as a member name, so no backslash, colon, NUL, control character (C0, DEL or C1), text-direction mark,
`<>"|?*`, Windows device name or trailing dot or space. Names SHALL be unique within their
source after Unicode NFC and case folding. Each file SHALL also carry a
non-negative integer size (not a bool), our SHA-256 (64 lowercase hexadecimal characters), the
publisher's checksum as `md5:<32 hex>`, `sha1:<40 hex>`, `sha256:<64 hex>` or empty, a checksum
note that is required when the publisher's checksum is empty, and an `http` or `https` URL.

The manifest SHALL also hold `not_obtained`, a list of `{id, reason}` records for expected
sources that could not be downloaded, each id fully matching `[a-z0-9_]+`, not a Windows device
name, unique, not also a
source id, and each reason non-empty. The consistency check and the inventory page both read
this list; nothing else records it.

Loading SHALL raise `ValueError` naming the problem for: a field outside these rules; a missing or
unknown key; a duplicate source id; a duplicate file name within a source; a duplicate JSON key;
a non-finite number (`NaN`, `Infinity`); text that is not JSON; a top level that is not an
object; a `schema` that is absent or not `1`. A missing manifest SHALL raise `FileNotFoundError`
naming the path.

#### Scenario: A valid manifest loads

- **GIVEN** a manifest with one dataset source holding one file, and one not-obtained record
- **WHEN** `load_sources` reads it
- **THEN** it returns that source under its id, with its files as a tuple, and the not-obtained
  record is available by id with its reason

#### Scenario: A malformed field is refused

- **GIVEN** a valid manifest changed in one field, each case parametrised with the field it names:
  a source id `Bad-Id`; a kind `website`; a retrieval date `last week`, `20261208` or
  `2026-13-01`; an empty licence; a file SHA-256 in uppercase or with a non-hexadecimal
  character; a size of `-1`, `True`, `1.0` or `"1"`; a file name `a/b.mat` or `..\x`; a URL
  `ftp://x`; a publisher checksum `md5:` followed by 31 hex characters, or `crc:1234`; a git
  commit that is not 40 hexadecimal characters; a not-obtained id `Bad-Id` or an empty reason
- **WHEN** it is loaded
- **THEN** each case raises `ValueError` naming its field

#### Scenario: Fields that go together are checked together

- **GIVEN** a valid manifest changed in one of these ways: a dataset with an empty DOI; a file with
  an empty publisher checksum and an empty checksum note; a git source that lists a file; a
  dataset with a commit; two sources with one id; two files with one name in a source; a
  not-obtained id that is also a source id
- **WHEN** it is loaded
- **THEN** each case raises `ValueError` naming the fields involved

#### Scenario: Malformed documents are refused

- **GIVEN** a manifest holding `NaN`, one that is not JSON, one whose top level is a list, one with
  no `schema`, one with `schema` `2`, one with a repeated JSON key, one with a misspelled key and
  one with a required key missing
- **WHEN** each is loaded
- **THEN** each raises `ValueError`, naming the key for the last three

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
- **WHEN** `verify_file` runs, and `build_inventory` runs on that source
- **THEN** each raises `FileNotFoundError` naming the path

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

#### Scenario: A zip that is not wholly npy members is a zip

- **GIVEN** a zip archive with no members, and a zip holding `a.npy` and `readme.txt`
- **WHEN** `identify` reads each
- **THEN** it returns `zip` for both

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
  stream (`colon`), contains a NUL (`nul`), contains `<`, `>`, `"`, `|`, `?`, `*`, a control
  character (C0, DEL or C1) or a mark that changes the direction text is shown in (U+061C,
  U+200E, U+200F, U+202A to U+202E, U+2066 to U+2069), letters and punctuation of any script
  being accepted (`character`), is empty or has an empty or `.` component (`empty`),
  has a component that is a Windows device name with or without an extension (`reserved`), or has
  a component ending in a dot or a space (`trailing`);
- a member is a symlink: created on Unix with the `S_IFLNK` file type (`symlink`);
- two member names are equal after Unicode NFC and case folding (`duplicate`), or one member is a
  file and another lies beneath it (`clash`);
- a member is encrypted (`encrypted`);
- the declared total size exceeds `MAX_EXTRACT_BYTES`, or the bytes written while extracting
  exceed it whatever the declared sizes say (`size`);
- the archive has more than `MAX_EXTRACT_MEMBERS` members (`count`);
- the archive's directory cannot be read, a member's data fails its CRC or cannot be inflated
  whatever its compression (deflate, bzip2 or LZMA), or a member is stored with a method that
  cannot be read (`corrupt`), with the underlying error as the cause; a failure to write the
  extracted file is not corruption and is raised as it is;
- `dest` exists and is not empty (`not empty`).

The rules on names are the same on every operating system. Directory members SHALL be created. The function SHALL return the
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
- **WHEN** `safe_extract` runs on each, as one parametrised case per name
- **THEN** each case raises `UnsafeArchive` naming its listed reason, and the destination's parent
  lists the same entries before and after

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
- **THEN** it raises `UnsafeArchive` with reason `corrupt`, the destination is absent or empty,
  and the parent lists the same entries before and after

#### Scenario: An archive that cannot be read is refused

- **GIVEN** a file that starts like a zip and has no readable directory, an archive whose member
  is stored with an unknown method, and an archive whose member cannot be inflated
- **WHEN** `safe_extract` runs on each
- **THEN** each raises `UnsafeArchive` with reason `corrupt` and leaves nothing behind

#### Scenario: Too many members are refused

- **GIVEN** `MAX_EXTRACT_MEMBERS` set to 3, an archive of three members and one of four
- **WHEN** `safe_extract` runs on each
- **THEN** the first extracts and the second raises `UnsafeArchive` with reason `count`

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
- `attrs`: string and scalar attributes, formatted as values below; an array attribute of
  exactly one element formatted as that element; bytes decoded as UTF-8, and a string or bytes
  attribute that is not valid UTF-8 omitted; other array attributes and empty attributes omitted;
  every attribute kept under
  the name it has, including unit-like names (`units`, `unit`, `Units`, `UNITS`) and fill-value
  names (`_FillValue`, `missing_value`, `fill_value`);
- `stats` for real numeric datasets only (integer and floating dtypes, not bool and not complex):
  `min` and `max` over finite values, or `"none"` when there is none, and integer counts `nan` and
  `inf`; computed in bounded chunks whatever the dataset's shape; a negative zero reported as
  `"0"`;
- `step_min` and `step_max` for real numeric vectors, that is datasets with exactly one axis of
  two or more elements and every other axis of length one (so a MATLAB N×1 or 1×N array counts):
  the least and greatest difference between consecutive finite elements, exact for every integer
  type, with a negative zero reported as `"0"`; both are left out when a difference between
  two finite floats is too large for a float, so no statistic is ever `inf`;
- `elements` and `sampled: true` on a MATLAB v5 struct or cell array with more than one element,
  whose element 0 alone is described beneath it; `elements: 0` with nothing beneath for an empty
  one, and on an empty MATLAB v7.3 array;
- `sparse: true` for a sparse MATLAB matrix, with shape and dtype and no `stats`;
- `storage`, `link` and `error` as stated elsewhere in this capability.

Values SHALL be formatted as text: integers as exact decimals, floats with `format(x, ".17g")`.
Compound, enum, array, variable-length numeric and reference dtypes outside MATLAB v7.3 SHALL be
`opaque` nodes with shape and dtype text and no `stats`. Variable-length string datasets, bool,
complex, char and logical data SHALL have no `stats`. MATLAB v7.3 files SHALL be described as
HDF5 with the `#refs#` group hidden and a reference dataset shown as a `cell` whose first element
is described at `path + "{0}"`. A MATLAB v7.3 dataset whose `MATLAB_empty` attribute is set
stores the array's dimensions as its data: it SHALL be a `dataset` node whose shape is those
dimensions (in MATLAB order), with `elements: 0` and no `stats`. This applies only to a
one-dimensional integer dataset of at most `MAX_MATLAB_DIMS` non-negative elements; the attribute
on any other dataset SHALL be ignored, so no dataset is read whole on its account. A group
reached a second time, by a hard link, a cycle or a reference, SHALL be recorded as a `link` node
`hard:<path it was described at>` and not described again, unless it is reached through fewer
references than before: it is then described again at the new path, because the earlier
description may have been cut short at `MAX_REF_DEPTH`. An `.npy` whose header gives a
negative axis length, or more data than the file holds, SHALL be `unreadable`. A MATLAB v5 file
whose variables declare more than `MAX_MAT5_BYTES` bytes once inflated SHALL NOT be loaded and
SHALL give one `unreadable` node with error `TooLargeToLoad`. The count is read from the 8-byte
tag of each variable; a compressed variable's stream is fed to the inflater in small pieces
only until its first 8 bytes come out, however far into the stream that is, so the check
itself inflates no data; it counts stored bytes, so a sparse matrix counts by what it stores, and
it trusts what the file declares. A MATLAB v7.3 dataset whose
`MATLAB_class` is `char` (stored as `uint16`) or `logical` (stored as `uint8`) SHALL have no
`stats`. MATLAB v5 files are loaded whole by scipy: variables beginning
`__` are skipped, function handles and MATLAB objects are `opaque`, and a cell array's first
element is described at `path + "{0}"`. A text file SHALL be one `text` node at `/` whose attrs
hold `lines` (the count of `\n`, plus one when the file does not end in one) and `first_line`
(at most 200 characters, without a byte-order mark or `\r`). A file of any kind that is corrupt or
truncated SHALL give a node `{"path": <where reading stopped>, "node": "unreadable",
"error": <exception class name>}` instead of raising.

#### Scenario: A dataset is described by shape, type, attributes and statistics

- **GIVEN** an HDF5 file with `/g/x` = float64 `[[1, 2], [3, nan]]` and attributes
  `units="furlong"`, `scale=-2.5`
- **WHEN** `describe_file` describes it
- **THEN** the node is exactly `{"path": "/g/x", "node": "dataset", "shape": [2, 2],
  "dtype": "float64", "attrs": {"scale": "-2.5", "units": "furlong"}, "stats": {"min": "1",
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

#### Scenario: A one-element array attribute is kept and non-UTF-8 text is omitted

- **GIVEN** a dataset whose `units` attribute is a one-element string array, whose `nested`
  attribute is `[[2.5]]` and which has an empty array attribute; and a dataset whose
  variable-length string `units` attribute and fixed-length bytes attribute hold Latin-1 bytes
- **WHEN** each is described
- **THEN** the first has `units` as the element's text and `nested` as `"2.5"`, the empty array
  is omitted, both Latin-1 attributes are omitted, and every recorded attribute encodes as UTF-8

#### Scenario: A time vector shows its step

- **GIVEN** a one-dimensional dataset `[0, 2, 4, 7]`
- **WHEN** it is described
- **THEN** `step_min` is `"2"` and `step_max` is `"3"`

#### Scenario: A vector stored with unit axes shows its step

- **GIVEN** `[0, 2, 4, 7]` stored with shape 4×1, 1×4 and 1×4×1, in HDF5, MATLAB v7.3, MATLAB v5
  and npy files
- **WHEN** each is described
- **THEN** `step_min` is `"2"` and `step_max` is `"3"`, and an array with two axes longer than
  one, or with one element, has neither field

#### Scenario: Integer steps are exact across the whole range of the type

- **GIVEN** an int8 vector `[-128, 127, -128]` and vectors spanning the range of int16, int32,
  uint8, int64 and uint64
- **WHEN** each is described
- **THEN** the int8 steps are `"-255"` and `"255"`, and every other pair is the exact difference

#### Scenario: Negative zero is reported as zero

- **GIVEN** float vectors `[0.0, -0.0]`, `[-0.0, 0.0]` and `[-0.0, -0.0]`
- **WHEN** each is described
- **THEN** `min`, `max`, `step_min` and `step_max` are all `"0"`

#### Scenario: A group reached by two names is described once

- **GIVEN** an HDF5 file of 40 nested groups in which every group is linked from its parent under
  two names
- **WHEN** it is described
- **THEN** each group is described once, at the first name in sorted order, and the second name
  is a `link` node `hard:<that path>`

#### Scenario: MATLAB_empty on data that cannot be dimensions is ignored

- **GIVEN** MATLAB v7.3 datasets with `MATLAB_empty` set whose data is longer than
  `MAX_MATLAB_DIMS`, two-dimensional, floating, or holds a negative integer
- **WHEN** each is described
- **THEN** each is an ordinary `dataset` node with `stats`, read in bounded blocks

#### Scenario: A MATLAB v5 file over the load budget is not loaded

- **GIVEN** a compressed MATLAB v5 file of two variables, and the same variables saved without
  compression
- **WHEN** the declared bytes of each are counted, and the compressed file is described with
  `MAX_MAT5_BYTES` set one below its declared bytes, then to exactly them
- **THEN** both counts equal the uncompressed file's size less its 128-byte header, with only 8
  bytes inflated per compressed variable, and the same holds for variables of random content
  and for a stream whose first 300 bytes inflate to nothing; the first description gives one `unreadable` node
  with error `TooLargeToLoad` without calling `scipy.io.loadmat` or `scipy.io.whosmat`, and
  the second describes both variables

#### Scenario: A sparse matrix is within the load budget

- **GIVEN** a MATLAB v5 file holding a 100000 by 100000 sparse matrix with two stored values
- **WHEN** it is described
- **THEN** its variables are described and none is `unreadable`

#### Scenario: A step too large for a float is left out

- **GIVEN** an `.npy` vector `[-1.7e308, 1.7e308, -1.7e308]`
- **WHEN** it is described, whole and one element per read
- **THEN** the node has `stats` and no `step_min` or `step_max`, no warning is raised, and
  `node_problems` reports nothing

#### Scenario: A group cut short at the depth limit is described in full when reached sooner

- **GIVEN** a MATLAB v7.3 file with `MAX_REF_DEPTH` set to 2, in which a struct holding a cell
  is reached through two references from one variable and through one from a later variable
- **WHEN** it is described
- **THEN** the struct's cell is `opaque` under the first variable and is a `cell` whose element
  is described under the second; and a struct reached twice through one reference each is
  described once and linked once

#### Scenario: An npy header that promises impossible data is unreadable

- **GIVEN** `.npy` files whose headers give shape `(4294967296, 4294967296)`, `(-1,)` and
  `(2, -3)` with 8 bytes of data
- **WHEN** each is described
- **THEN** each gives one `unreadable` node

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

#### Scenario: MATLAB v7.3 empty, char and logical arrays

- **GIVEN** a MATLAB v7.3 file holding a 0×3 empty array (`MATLAB_empty` set, data `[0, 3]`), a
  char array and a logical array
- **WHEN** it is described
- **THEN** the empty array is a `dataset` with shape `[0, 3]`, `elements: 0` and no `stats`, and
  the char and logical arrays have no `stats`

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

#### Scenario: One unreadable child does not hide its siblings

- **GIVEN** an HDF5 file in which reading one dataset fails, and one in which listing one
  group's members fails
- **WHEN** each is described
- **THEN** the failing dataset is an `unreadable` node and its siblings are described; the
  failing group is one `unreadable` node in the group's place, so no path has two nodes, and
  the other groups are described

### Requirement: Inventories are built only from verified files

`mosquito_cfd.fly.inventory.build_inventory(source, source_dir, scratch)` SHALL verify every file
of a `dataset` source against the manifest before describing any, and SHALL refuse a `dataset` or
`paper` source directory holding a file, subdirectory or symlink the manifest does not list. A
`git` source's directory is a clone and is not checked for unlisted entries; instead
`check_git_head(source, source_dir)` SHALL report a clone whose `HEAD` is not the manifest's
commit. `HEAD` is read from the clone's files without running git: a ref is followed only
under `refs/` of that clone, never through `..` or a backslash, and whatever it resolves to
SHALL be exactly 40 lowercase hexadecimal characters, else the clone is reported. A work tree
whose `.git` is a file (a linked work tree or a separate git directory) SHALL be reported as
such, not as a missing clone. Where `FLY_DATA_ROOT` is set a data-gated test SHALL apply it to every git source.
`build_inventory` SHALL extract
each archive into a new directory under `scratch`, never beside the data, and describe each
member, with member paths in POSIX form relative to the archive root. It SHALL return
`{"schema": 1, "tool": ..., "source_id": ..., "files": [...]}` with `files` and `members` sorted
by name and, per described file or member, a `structure` signature: the SHA-256 of the sorted
lines `path|node|dtype|ndim|units`, where `units` lists the node's unit-like attributes and
`ndim` is the length of `shape`, or of `shape_min` on a grouped node, so files that differ only
in length share a signature. A `paper` source's files SHALL carry only name,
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

- **GIVEN** a dataset source directory, then a paper source directory, holding an extra file, an
  extra subdirectory or a symlink
- **WHEN** `build_inventory` runs on each
- **THEN** it raises `ValueError` naming the entry

#### Scenario: A git clone is checked by its commit

- **GIVEN** a git repository built in a temporary directory, holding files the manifest does not
  list, and a git source naming its `HEAD` commit, then a different commit
- **WHEN** `build_inventory` and `check_git_head` run
- **THEN** `build_inventory` gives `files: []` without refusing the clone's files, and
  `check_git_head` reports nothing for the first commit and the mismatch for the second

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

### Requirement: Repeated siblings are grouped into one node

`build_inventory` SHALL pass the node list of every described file and member through
`group_repeats(nodes)` before computing its `structure` signature, so that an inventory grows with
the kinds of thing a file holds, not with the number of recordings in it. Grouping SHALL read
only the node list; it reads no data.

A node's *name* is the last component of its path. Its *pattern* is the name with every maximal
run of ASCII digits `0`-`9` replaced by `<n>`; a name holding no ASCII digit has no pattern and is
never grouped. A node's *key* is every field of the node except `path`, `shape`, `shape_min`,
`shape_max`, `stats`, `step_min`, `step_max`, `attrs` and `repeat`, together with its number of
axes (the length of `shape` or `shape_min`, or `null`), the sorted names and values of its
unit-like attributes, and the sorted list of each child's name and key, where a grouped child's
name is its grouped name. A cell's element, whose path is the cell's path followed by `{<k>}`,
is a child of the cell for grouping, so a cell's key covers what its element holds, and it is
emitted at its cell's path followed by `{<k>}`. Lengths, statistics, steps and the values of
attributes that are not unit-like are not part of the key; every other field is. Grouping SHALL
raise `ValueError` for a path that is not absolute, has an empty component, names an element
with no cell before it, or occurs twice.

Working from the deepest nodes up, the children of each node SHALL be bucketed by (pattern, key).
A bucket of at least `GROUP_MIN` (3) children SHALL be replaced by one node at
`<parent path>/<pattern>`. When several such buckets of one parent share a pattern, they SHALL
instead be replaced at `<parent path>/<pattern>~1`, `~2` and so on, numbered in the order of
their keys (the key digests as text), so that parents holding the same set of layouts number them
alike and can themselves be grouped; parents holding different sets may number one layout
differently, and their keys then differ, so they are not merged. A bucket of fewer
than `GROUP_MIN` children keeps its literal names. When any path a pattern's buckets would take
is already the path of a sibling, all of that pattern's buckets are left as they are. When
grouped nodes are merged, their children are matched by name, which their equal keys make
one-to-one. The grouped node and each node beneath it stand for every node they
replace and SHALL carry:
- `repeat`: `{"count", "first", "last", "slots"}`, on the grouped node and on each grouped node
  beneath it, where `count` is the number of nodes it stands for across every parent it was
  merged from, `first` and `last` are the least and greatest of their names in code-point order,
  and `slots` holds one entry per run of digits in the pattern, in order: the distinct digit
  strings found there, as text, sorted by integer value and then as text, when there are at most
  `MAX_SLOT_VALUES` (32) of them, else `{"distinct": <count>, "min": <text>, "max": <text>}` by
  integer value;
- `shape` when every replaced node has the same shape, else `shape_min` and `shape_max`, the
  least and greatest length of each axis, and no `shape`;
- `stats` when every replaced node has them: `min` the least finite `min` and `max` the greatest
  finite `max` (`"none"` only when every replaced node gives `"none"`), and `nan` and `inf` the
  sums of their counts;
- `step_min` and `step_max`, the least and the greatest, only when every replaced node has them;
- `attrs` holding only the attributes whose value is the same on every replaced node, and no
  `attrs` when none is;
- every other field as it is on the replaced nodes, which the key makes equal.

A node with no record of its own (an ancestor no node describes) is grouped like a node whose
only fields are its children, and is not emitted.

Grouping SHALL be deterministic: the result does not depend on the order of the input nodes.
`has_field` SHALL find a grouped node by its grouped path (the pattern path, with its `~<k>`
number when it has one) only.

#### Scenario: Numbered siblings with one layout become one node

- **GIVEN** a node list with groups `/run_1`, `/run_2` and `/run_10`, each holding a `float64`
  dataset `t` of shapes `[5]`, `[7]` and `[5]` with different statistics, and a dataset `/note`
- **WHEN** `group_repeats` runs
- **THEN** the result is `/`, `/note`, `/run_<n>` with `repeat` count `3`, first `run_1`, last
  `run_2` and slots `[["1", "2", "10"]]`, and `/run_<n>/t` with `shape_min` `[5]`, `shape_max`
  `[7]`, the least `min`, the greatest `max` and the summed `nan` and `inf` counts

#### Scenario: Too few, or different, siblings are left alone

- **GIVEN** two numbered sibling groups of one layout; three whose datasets differ in dtype; three
  that differ in the number of axes; three that differ in a unit-like attribute name; three that
  differ in a unit-like attribute value; three cells whose elements differ in dtype; three
  `unreadable` nodes with different errors; three `member` nodes of different `bytes`; and three
  names with no digit
- **WHEN** `group_repeats` runs on each
- **THEN** each node list is returned unchanged

#### Scenario: A cell is grouped with its elements

- **GIVEN** three cells `/c1` to `/c3`, each with an element `/c<k>{0}` of one dtype and
  different lengths, and a dataset `/c<k>{0}{0}/v`
- **WHEN** `group_repeats` runs
- **THEN** the result is `/`, `/c<n>` with count `3`, `/c<n>{0}` and `/c<n>{0}{0}/v`

#### Scenario: Paths grouping cannot place are refused

- **GIVEN** a node list with a path twice, a relative path, or a path with a trailing slash
- **WHEN** `group_repeats` runs
- **THEN** it raises `ValueError` naming the path

#### Scenario: Nested repeats are grouped from the bottom up

- **GIVEN** three groups `/s_<k>`, holding three, four and five groups `m_<j>`, each holding one
  dataset `x`
- **WHEN** `group_repeats` runs
- **THEN** the result holds `/s_<n>` with count `3`, `/s_<n>/m_<n>` with count `12` and
  `/s_<n>/m_<n>/x`, and nothing else beneath `/`

#### Scenario: Buckets that share a pattern are numbered by key

- **GIVEN** three numbered `float64` datasets `a1` to `a3`, three numbered `int32` datasets `a4`
  to `a6` and two numbered `uint8` datasets `a7` and `a8` under one group
- **WHEN** `group_repeats` runs
- **THEN** the result is `/`, `/a7`, `/a8`, `/a<n>~1` and `/a<n>~2`, one grouped node holding
  `a1` to `a3` and the other `a4` to `a6`, and no node at `/a<n>`
- **AND** with the dtypes of `a1` to `a3` and `a4` to `a6` swapped, each dtype keeps its number

#### Scenario: Numbered buckets merge across parents

- **GIVEN** three groups `/s1` to `/s3`, each holding `float64` datasets `f1` to `f3` and `int32`
  datasets `f4` to `f6`
- **WHEN** `group_repeats` runs
- **THEN** the result is `/`, `/s<n>`, `/s<n>/f<n>~1` and `/s<n>/f<n>~2`, each `f<n>~<k>` with
  count `9`

#### Scenario: A numbered path that is already a sibling's name is not used

- **GIVEN** the six datasets `a1` to `a6` of the first scenario and a sibling literally named
  `a<n>~2`
- **WHEN** `group_repeats` runs
- **THEN** the node list is returned unchanged

#### Scenario: Many slot values are summarised

- **GIVEN** forty numbered sibling groups of one layout
- **WHEN** `group_repeats` runs
- **THEN** the slot is `{"distinct": 40, "min": ..., "max": ...}` with the least and greatest
  digit strings by value

#### Scenario: A pattern that is already a sibling's name is not used

- **GIVEN** three numbered sibling groups `a1`, `a2`, `a3` and a sibling literally named `a<n>`
- **WHEN** `group_repeats` runs
- **THEN** the node list is returned unchanged

#### Scenario: Attributes that differ are dropped, those that agree are kept

- **GIVEN** three numbered datasets with the same `units` attribute and a different `label`
  attribute
- **WHEN** `group_repeats` runs
- **THEN** the grouped node's `attrs` hold `units` and not `label`

#### Scenario: Grouping does not depend on input order

- **GIVEN** a node list and the same list reversed
- **WHEN** `group_repeats` runs on each
- **THEN** the two results are equal

### Requirement: Inventory text is canonical and deterministic

`dumps(inventory)` SHALL produce JSON with sorted keys, `indent=1`, non-ASCII characters kept,
LF line endings and one trailing newline. `write_inventory` SHALL write exactly
`dumps(inventory)` encoded as UTF-8, with no newline translation. An inventory SHALL contain
neither the data root, the source directory nor the scratch directory, in any form (as given,
JSON-escaped, POSIX), nor their names.

Determinism SHALL be shown in two ways: two builds of the same files in one process give
byte-identical text, and a golden inventory built from fixed synthetic bytes (a text file, an
`.npy` and a zip with fixed timestamps, no HDF5) equals the committed
`tests/fixtures/fly/golden_inventory.json` on every platform the suite runs on: Linux in CI and
Windows locally. The inventory does not record library versions; an upgrade of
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
  manifest's source ids, and the manifest's source ids together with its `not_obtained` ids are
  exactly `EXPECTED_SOURCE_IDS`, a constant of the test;
- each inventory's `schema`, `tool` and `source_id` are the current ones, and its files' names,
  sizes and SHA-256 values equal the manifest's;
- each committed file equals `dumps` of its own parsed content;
- each stored `structure` equals the signature recomputed from its nodes;
- every node is well formed: a known node type, shapes of non-negative integers, statistics that
  are exact integers without leading zeros or finite numbers that round-trip through `.17g`
  (never `nan`, `inf` or `-0`), integer counts, a text `path`, `dtype` and `link`, `attrs` an
  object of text values, nodes sorted by path, and no path described twice; a `repeat` holding
  exactly `count` (an integer of at least `GROUP_MIN`), text `first` and `last` with `first` not
  after `last` in code-point order, and `slots` (a non-empty list whose entries are non-empty
  lists of at most `MAX_SLOT_VALUES` digit strings, or `{distinct, min, max}` objects with
  `distinct` above `MAX_SLOT_VALUES`); and
  `shape_min` with `shape_max` only together, without `shape`, as lists of non-negative integers
  of one length with each minimum at most its maximum;
- the document is well formed: exactly the top-level keys, an integer `schema`, `files` a list
  of objects with integer sizes, each file and member carrying exactly its keys and a kind of
  `FILE_KINDS`, and `members` a list of objects with text paths, sorted by path.

A malformed inventory SHALL be reported as problems, never raised: a test SHALL replace or
delete every key and list item of a built dataset inventory and of a paper inventory, at every
depth, with values of each JSON type, and no replacement may raise.

Where `FLY_DATA_ROOT` is set, a data-gated test SHALL rebuild every committed inventory from the
files and require the committed text exactly. A committed inventory whose source directory is
missing SHALL fail that test, and its message SHALL state how many inventories were rebuilt. The
committed inventories are checked against the files only where `FLY_DATA_ROOT` is set; CI checks
their consistency, not their origin.

#### Scenario: A malformed inventory is reported, not raised

- **GIVEN** a committed inventory changed in one way, each case parametrised: an extra or
  missing top-level key; a bool or float `schema`; `files` that is not a list; a file entry that
  is not an object; a float size; an unknown or missing kind; an extra file or member key;
  `members` that is not a list; a member that is not an object or has no text path; members
  out of order; a statistic of `nan`, `inf`, `007` or `-0`; a path described twice
- **WHEN** the consistency check runs
- **THEN** it reports each and raises nothing

#### Scenario: A clone's HEAD is followed only to a commit inside the clone

- **GIVEN** clones whose `HEAD` names a ref that climbs out of `.git` with `..` or a backslash
  to a file holding a commit id, an absolute path, a file outside `refs/`, a ref file holding
  other text, and text that is not a commit id
- **WHEN** `read_git_head` reads each
- **THEN** each raises `ValueError` whose message holds none of the file's content, and a ref
  among several packed refs resolves to its own commit

#### Scenario: Inventory files match the manifest's ids

- **GIVEN** a synthetic inventory directory with one file more, then one fewer, than the
  manifest's ids
- **WHEN** the consistency check runs
- **THEN** it reports the extra and the missing id

#### Scenario: Unobtained sources are accounted for

- **GIVEN** an expected source that is neither a manifest source nor in its `not_obtained` list,
  and a manifest source that is not expected
- **WHEN** the check runs
- **THEN** it reports both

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
  `nan` count, or nodes out of order; or a grouped node with a `repeat` count below `GROUP_MIN`,
  a `repeat` missing `slots`, a `repeat` with no slot, a slot listing more than
  `MAX_SLOT_VALUES` values, a `repeat` whose `first` comes after its `last`, `shape_min` without
  `shape_max`, `shape_min` beside `shape`, or a
  `shape_min` entry above its `shape_max`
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
unset, when a source id is not in the manifest, when a source directory is missing, or when an
inventory cannot be built or written; it SHALL then name the source, and for a refused or
corrupt archive the file, and SHALL have written no inventory when one cannot be built,
encoded or written: the inventories are written under temporary names and renamed into place
only when every one was written. A source id given twice is written once. `build_inventory` SHALL raise
`ValueError` naming the file for an archive `safe_extract` refuses, and the rebuild SHALL report
it as a problem of that source.

With `--ungrouped`, the command SHALL build each inventory without `group_repeats`
(`build_inventory(..., grouped=False)`), so every node of every file is listed, and SHALL write
them, every one or none, to `<FLY_DATA_ROOT>/_inventory_full/` and never to the committed
inventory directory. These full inventories are for planning loaders; they are not committed, are
not checked by the consistency check, and can be rebuilt from the data at any time.

#### Scenario: The command line writes full inventories beside the data

- **GIVEN** a synthetic manifest and data root whose one file holds three numbered groups of one
  layout, with the inventory directory patched to a temporary directory
- **WHEN** the command runs with `--all --ungrouped`
- **THEN** it exits 0, `<root>/_inventory_full/<id>.json` lists each numbered group by its own
  path, the committed inventory directory is not created, and a run without the flag writes the
  grouped inventory there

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

#### Scenario: A corrupt archive is named, and nothing is written

- **GIVEN** a manifest of two sources, the second holding a verified zip whose member data is
  corrupt; and separately a second source whose inventory cannot be encoded as UTF-8
- **WHEN** `build_inventory`, the rebuild and the command run
- **THEN** `build_inventory` raises `ValueError` naming the file, the rebuild reports one problem
  for that source, and the command exits non-zero with one `error:` line and writes no inventory,
  the first source's included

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
  larger than `MAX_TRACKED_BYTES`, a constant of the check;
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

- **GIVEN** `MAX_TRACKED_BYTES` patched to 10 and a tracked JSON file under `examples/fly_data/`
  of 11 bytes, and one of 10 bytes
- **WHEN** the check runs
- **THEN** it reports the first and not the second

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
registry, `SOURCED`, keyed by entry name. `SOURCED` and `STATEMENTS` SHALL be keyed from their
entry lists by `by_name`, which raises `ValueError` for a name entered twice, so a later entry
cannot silently replace an earlier one that the checks would then never see. Construction of a frozen `FlyValue` checks the form of
its own fields only and SHALL raise `ValueError` for any breach of:
- `name`, fully matching `[a-z0-9_]+`;
- `quantity`, a key of `QUANTITIES`, the controlled vocabulary of what is measured. It keeps
  distinct quantities apart: dynamic and kinematic viscosity are different quantities, and each
  definition of a length (for example hinge to tip, rotation axis to tip) is its own quantity.
  Each quantity states its dimension (`dimensionless` for a dimensionless one) and lists
  keywords for the restatement scan;
- `value`, a finite number (not a bool) or `None`; `value_high` for a range; `qualifier` in
  {`=`, `≈`, `<`, `≤`, `>`, `≥`, `range`}, where `range` requires a `value_high` greater than
  `value` and any other qualifier forbids it;
- `file`, the source's file the value is read from (for a git source, the repository path its
  `path:line` locator names), never empty, and `member`, the member when that file is an archive;
- `unit` and `unit_basis` in {`printed`, `implied by unit system`, `documented elsewhere`}. When
  the basis is not `printed`, `unit_source_id` (fully matching `[a-z0-9_]+`), `unit_file` (never
  empty), `unit_member`, `unit_locator` and `unit_quote` (verbatim, non-empty, at most 240
  characters) SHALL say where the unit or the unit system is stated; with basis `printed`,
  `unit_file` and `unit_member` SHALL be empty. An empty unit is allowed only with basis
  `printed` for a dimensionless quantity. A non-empty unit SHALL be one the alias table `UNIT_ALIASES` knows, and its
  dimension SHALL be the quantity's. In that comparison of dimensions only, an angle counts as
  dimensionless, so an angular and a cyclic frequency unit have one dimension; an entry whose
  quantity is an angle still needs a unit and a convention, and angular and cyclic units still never alias;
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
- `side`, which SHALL be `robot` or `animal` for subject `robot`, since a robot study prints
  constants for both sides of its scaling, and `not applicable` for every other subject;
- `kind` in {`primary`, `secondary`}; `secondary`, for a value seen only in a source quoting
  another (including a rounded citation), requires a non-empty note;
- `source_id`, fully matching `[a-z0-9_]+`; one entry has one source, so a value printed in a
  paper and in code are two entries (suffixes `_paper` and `_code`);
- `locator`, non-empty, identifying one printed number: a table cell, line, sentence, equation or
  `path:line`. A locator that names only a page is refused: one that mentions a page, or
  holds no letter at all, SHALL also hold one of the terms of `LOCATOR_TERMS` (section, sect,
  sec, §, figure, fig, table, tab, equation, eqn, eq, line, sentence, paragraph, para, caption,
  legend, footnote, row, column, col, cell), matched without regard to case as a whole word
  with an optional plural `s` (`Figs.` and `rows` are terms; `tableau`, `online` and `linear`
  are not). A page is mentioned by `p` or `pp` followed by a dot or a space, or by `pg` or
  `page(s)`, standing as a word of its own and followed by a number in digits, in roman
  numerals or with one letter before the digits (`p. 12`, `p.12`, `pp. 3–4`, `page IV`,
  `p. S4`); `P1`, and `p3d` or `page1` inside a file path, are not pages, so a `path:line`
  locator whose path holds no space is never refused for its path. A locator that mentions no page is free text;
- `effective` in {`in effect`, `overridden`, `default only`, `not applicable`}; `overridden`
  requires `override_locator`, and any other value forbids it;
- `element`, `list_start` and `of_length`, all set or all unset, for a value that is one member
  of a printed list: `element` is the 0-based index of the value in `numbers_in(quote)`,
  `list_start` the index there of the list's first number, and `of_length` (at least 2) the
  printed list's length, with `list_start ≤ element < list_start + of_length` and
  `list_start + of_length ≤ len(numbers_in(quote))`;
- `quote`, verbatim, at most 240 characters, required when `value` is not `None`. With `element`
  set, `numbers_in(quote)[element]` SHALL equal the value; otherwise the quote SHALL contain the
  value as a number token and, for basis `printed` with a non-empty unit, the unit as a whole
  unit directly after the value, or directly after the entry's spread or upper bound in one
  of two forms only: the value, `±`, the spread, the unit; or the value, the upper bound, the
  unit; in both with no other number between the value and the unit. Directly after means with nothing between
  or with one space, no-break space, thin space or hyphen between (the hyphen of a compound such as
  `0.05-ms time steps`). A unit is whole where it is not
  directly preceded by a letter and not directly followed by a letter or a digit; this is the
  meaning of "whole" for a unit everywhere in this capability. A range's quote SHALL contain
  both bounds;
- `spread` and `spread_kind` in {`sd`, `sem`, `ci95`, `range`, `iqr`}, both set or both unset,
  the spread finite and non-negative; `n` and `n_of` in {`animals`, `sequences`, `wingbeats`,
  `runs`, `clips`}, both set or both unset, `n` a positive integer and not a bool;
- `conflict_group`, empty or fully matching `[a-z0-9_]+`;
- `note`, required when `value` is `None`, saying why.

The registry SHALL hold no derived value: anything computed from entries is computed in code.
This change reads no value off a figure; a value printed only in a figure is entered as
`value=None` with a note.

The registry check SHALL be a function over explicit `SOURCED`, `FIELD_UNITS`, `STATEMENTS`,
manifest, inventories and findings, and SHALL hold every rule that needs more than one record.
For `SOURCED` it SHALL report:
- a key that differs from its entry's name, and a name used in more than one of `SOURCED`,
  `FIELD_UNITS` and `STATEMENTS`;
- a `source_id` or `unit_source_id` that is not a manifest source; `effective` `not applicable`
  for an entry from a git source, or anything else for an entry from another source;
- a `file` or `unit_file` that is not a file of its source in the manifest; for a git source, one
  that differs from the path its locator names; an archive with no member, a member that is not
  in the archive's inventory, or a member given for a file that is not an archive (any file of a
  git source, which holds no archives; this holds for statements too); and, in a text file, a
  locator not of the form `line <n>`;
- a conflict group with fewer than two members, or whose members all have equal values and
  units;
- through `TOTALS`, which maps an entry that is a printed total to the entries that are its
  printed parts: a total whose difference from the sum of its parts exceeds half a unit in the
  total's last printed decimal place plus half a unit in each part's last printed decimal place;
- through `CONFLICT_RESOLUTIONS`, which maps a conflict group to `{chosen, because}` (`chosen` one
  member of the group, `because` a finding id or an entry name that justifies the choice): a
  resolution for an unknown group, a `chosen` outside the group, or a `because` that names
  neither a finding nor an entry.

Two entries that may disagree without sharing a conflict group are not reported by the registry
check; they are listed for review (see "Heuristic checks list items for review and fail
nothing").

`value(name)` SHALL raise `KeyError` for an unknown name and `ValueError` when the value is
`None`, when the qualifier is not `=`, when `effective` is neither `in effect` nor
`not applicable`, or when the entry belongs to a conflict group that has no resolution or whose
resolution chose another member.

#### Scenario: A name entered twice is refused

- **GIVEN** a list holding one sourced value twice
- **WHEN** `by_name` keys it
- **THEN** it raises `ValueError` naming the entry; and the committed `SOURCED` and `STATEMENTS`
  have as many entries as their entry lists

#### Scenario: A locator that names more than a page is accepted

- **GIVEN** the locators `page 12, Table 2`, `p. 12, second sentence`, `p. 12, Fig. 3 caption`,
  `§2.2, p. 4`, `p. 7, Eq. 3`, `Fig 2B, p. 6`, `Results, p. 5, 2nd para`, `a/model.xml:2`,
  `src/p3d/solver.cpp:12`, `docs/page1.md:3`, `P1 cross, Methods`, `line 3` and `the option
  element of the compiler`
- **WHEN** an entry is constructed with each
- **THEN** each is accepted

#### Scenario: A malformed single field is refused

- **GIVEN** a valid entry changed in one field, each case parametrised: an empty name; an unknown
  quantity, species or condition; a NaN, infinite or `True` value; `value=None` with an empty note;
  an empty or 241-character quote with a value; kind `secondary` with an empty note; a negative,
  NaN or infinite spread; `n` of `0`, `-1`, `1.5` or `True`; a whitespace-only locator; a locator
  that names only a page (`p. 12`, `p. 12.`, `pg 12`, `12`, `page 12 of the PDF`, `p. 12, left`,
  `Methods, p. 4`, `pp. 12–14`); a `source_id` `Bad-Id`; a unit the alias table does not know
- **WHEN** it is constructed
- **THEN** each case raises `ValueError` naming its field

#### Scenario: Fields that depend on each other are refused together

- **GIVEN** a valid entry changed in one of these ways, each case parametrised: unit `°` with an
  empty convention; unit `Hz` with convention `peak-to-peak`; a unit that is neither an angle nor
  a frequency with convention `mean`; basis `implied by unit system` with no unit locator or no
  unit quote; an empty unit for a quantity that is not dimensionless; a unit whose dimension is
  not the quantity's (a length unit for a time quantity); a robot entry with species
  `not applicable`; a robot entry with side `not applicable`; an animal entry with side
  `animal`; a model entry with side `robot`; an `overridden` entry with no override locator; an
  `in effect` entry and a `default only` entry with an override locator; `element` without
  `list_start` or `of_length`; `element` outside `list_start` to `list_start + of_length - 1`; a
  list window that ends past the last number of the quote; a spread with no kind; an `n` with no
  `n_of`; a
  `range` with no upper bound; an upper bound with qualifier `=`
- **WHEN** it is constructed
- **THEN** each case raises `ValueError` naming the fields involved

#### Scenario: A list element is checked at its position

- **GIVEN** a quote `a b c = 2.0 -0.7525 3.5` with a list starting at index 0 of length 3, and
  entries with value `-0.7525` at element 1 and at element 2
- **WHEN** each is constructed
- **THEN** the first is accepted and the second refused

#### Scenario: A list after other numbers on its line

- **GIVEN** the quote `<x a="3" v="0 0 -12.125"/>` and an entry of value `-12.125` with element 3,
  list start 1 and length 3
- **WHEN** it is constructed
- **THEN** it is accepted

#### Scenario: The quote holds the value with its unit

- **GIVEN** a printed unit `furlong`, a value `-0.7525`, and quotes `length -0.7525 furlong`,
  `-0.7525furlong`, `-0.7525 furlong` with a no-break space, `at -0.7525-furlong steps`,
  `-0.7525 widgets, 3 furlong`,
  `-0.7525 furlongs` and `-0.7525 furlong2`; the same entry with spread `0.125` and the quote
  `-0.7525 ± 0.125 furlong`; and a range from `-3.5` to `-2.5` with the quote
  `from -3.5 to -2.5 furlong`
- **WHEN** each entry is constructed
- **THEN** the first four are accepted, the next three refused, and the spread and range
  entries accepted

#### Scenario: An unknown value with a note is allowed

- **GIVEN** an entry with `value=None`, an empty quote and a note saying the source prints the
  value only in a figure
- **WHEN** it is constructed
- **THEN** no error is raised

#### Scenario: Only plain values are returned by value()

- **GIVEN** entries with qualifier `<`, with `value=None`, with `effective` `overridden`, with
  `effective` `default only`, and in an unresolved conflict group, and an unknown name
- **WHEN** `value` is called for each
- **THEN** it raises `ValueError` for the first five and `KeyError` for the last

#### Scenario: A resolved conflict returns only the chosen member

- **GIVEN** a conflict group of two entries and a resolution choosing the first, justified by a
  finding id
- **WHEN** `value` is called for each member
- **THEN** it returns the first member's value and raises `ValueError` for the second

#### Scenario: Conflict groups and resolutions are well formed

- **GIVEN** a registry with a conflict group of one member, a group whose two members have equal
  values and units, a resolution for an unknown group, a resolution choosing an entry outside its
  group, and a resolution whose `because` names nothing
- **WHEN** the registry check runs
- **THEN** it reports each

#### Scenario: Printed parts sum to their printed total

- **GIVEN** a synthetic total entry of `-37.5` with parts `-20.25` and `-17.25`; then parts
  `-20.3` and `-17.3`, printed rounded; then parts `-20.25` and `-16.25`
- **WHEN** the registry check runs with `TOTALS` naming them
- **THEN** it reports nothing for the first two and the total for the third

#### Scenario: The registry agrees with the manifest and its own keys

- **GIVEN** a synthetic manifest, and a synthetic registry with, in turn: a `source_id` that is
  not a manifest source; a `unit_source_id` that is not; a git-source entry with `effective`
  `not applicable`; a paper entry with `effective` `in effect`; a key that differs from its
  entry's name; and one name used in both `SOURCED` and `STATEMENTS`
- **WHEN** the registry check runs on each
- **THEN** it reports each problem

#### Scenario: The committed registry passes

- **GIVEN** the committed registry, field units, statements, manifest, inventories and findings
- **WHEN** the registry check runs
- **THEN** it reports nothing, and the names in `SOURCED`, `FIELD_UNITS` and `STATEMENTS`
  together equal `REQUIRED_NAMES`

### Requirement: Sourced values are second-read independently and the reads are committed

Every entry in `SOURCED`, `FIELD_UNITS` and `STATEMENTS` SHALL have exactly one recorded second
read, keyed by its name, in `examples/fly_data/second_reads/<source_id>.json` (for a `FieldUnit`,
under its `doc_source_id`), holding the prompt given and the raw answer returned. A `FlyValue`
whose `unit_basis` is not `printed` SHALL also have a read keyed `<name>#unit`, filed under its
`unit_source_id`, for its `unit_locator`.

The reader of a `FlyValue` SHALL be given only the entry name, a one-line description of what to
look for (naming the list, for an entry that is one element of a list), the source file and the
locator, never the value, unit, qualifier, convention, side, spread, count or quote. The answer
SHALL be either `no number printed there` or a record with `value_text`, `unit`, `qualifier`,
`convention`, `side`, `spread`, `spread_kind`, `n`, `n_of`, `quote` and, for a list element,
`position`, the 0-based position of the value within the printed list, and `list_length`, the
number of members the printed list has. `n`, `position` and `list_length` SHALL be integers: a
float or a bool that equals the entry's count is reported as differing. The rendered prompt SHALL
say that the unit is the one printed directly after the number (empty otherwise, even when a column
header, a comment or another page gives one), that the convention is given only for a unit printed
there, and that a printed list is several numbers of one attribute printed together, not a
sentence or parenthesis naming several different quantities. A `#unit` read is given the entry
name, the unit's source file and the unit locator, and answers with `units_stated` (a list of
strings, the units printed at the locator, a power-of-ten factor printed with a unit included),
`convention` and `quote`: the convention of a value whose unit is not printed beside it is read
where the unit is printed.

The checks SHALL be functions over an explicit registry and explicit reads, and SHALL report:
- an entry with no recorded read, a missing `#unit` read, or a read for no entry;
- a prompt whose `name`, `file` or locator differs from the entry's (for a `#unit` read, its
  `unit_file` and `unit_locator`);
- for an entry with a value: a `value_text` that does not hold exactly one number (two for a
  range) equal to the value (and upper bound); for basis `printed`, a unit that differs after
  normalisation by an explicit alias table in which angular and cyclic units never alias; for
  another basis, a read unit that is not empty; for basis `printed`, a convention that differs,
  and for another basis, a read convention that is not empty; a qualifier, spread, spread kind,
  `n` or `n_of` that differs, or, for an entry whose subject is `robot`, a side that differs; for a
  list element, a read quote whose numbers do not contain the entry's printed list
  (`numbers_in(quote)[list_start:list_start + of_length]`) as a contiguous run, a `position`
  other than `element - list_start`, or a `list_length` other than `of_length`; otherwise a read
  quote that does not contain the value;
- for a `#unit` read: an answer that does not hold exactly `units_stated`, `convention` and
  `quote`; a convention other than the entry's; a quote that shares no run of eight words with `unit_quote` (or, for a
  `unit_quote` under eight words, is not equal to it) after whitespace and hyphenation are
  normalised; for basis `implied by unit system`, a base unit of the entry's unit missing from
  `units_stated` (a string of `units_stated` that, in capitals, names a unit system of the table
  `UNIT_SYSTEMS`, `CGS` for cm, g and s, `SI` or `MKS` for m, kg and s, states that system's base units), where the base units are the parts left when the unit is split on `/`, `*`,
  `·`, spaces, `^`, signs and digits and the empty parts are dropped, and both those parts and
  each string of `units_stated` are normalised by the alias table before they are compared; for
  basis `documented elsewhere`, `units_stated` that is not one string equal to the unit after
  normalisation;
- for an entry with `value=None`: any answer other than `no number printed there`.

A prompt that may give the reader the answer is not reported by these checks; it is listed for
review (see "Heuristic checks list items for review and fail nothing").

#### Scenario: A disagreeing value is reported

- **GIVEN** a synthetic entry, a read whose `value_text` holds a different number, and a read whose
  `value_text` is `Table 2: -0.7525` for an entry of `-0.7525`
- **WHEN** the check runs on each
- **THEN** it reports the entry both times

#### Scenario: A different unit is reported

- **GIVEN** an entry in `ms` and a read in `s`, and an entry in `Hz` and a read in `rad/s`
- **WHEN** the check runs
- **THEN** it reports both, while `°` against `deg` is not reported

#### Scenario: A convention away from its value is read with its unit

- **GIVEN** an entry of `-317.25` `Hz`, convention `cycles per second`, whose unit is documented
  elsewhere
- **WHEN** the check runs on a value read with an empty convention and a unit read with
  `cycles per second`, then on a value read giving `cycles per second`, a unit read giving
  `angular` or an empty convention, and a unit read with no `convention` field
- **THEN** the first pair reports nothing, and each of the others is reported

#### Scenario: Other fields read differently are reported

- **GIVEN** entries read differently in one field each, parametrised: qualifier `<` read as `=`;
  convention `peak-to-peak` read as `half-amplitude`; side `robot` read as `animal`; spread kind
  `sd` read as `sem`; a different spread; `n_of` `animals` read as `wingbeats`; a different `n`
- **WHEN** the check runs
- **THEN** each case is reported

#### Scenario: A list element is read by its list and position

- **GIVEN** an entry of `-12.125` from the quote `<x a="3" v="0 0 -12.125"/>` with element 3, list
  start 1 and length 3, and reads whose quote is `v="0 0 -12.125"` with position 2 and list
  length 3; the same quote with position 1; the same quote with position 2 and list length 2;
  and the quote `v="0 -12.125"` with position 1 and list length 2
- **WHEN** the check runs on each
- **THEN** it reports nothing for the first and the entry for the other three

#### Scenario: An implied unit is read at its own locator

- **GIVEN** an entry with basis `implied by unit system`, unit `widget/furlong^3` and a unit quote,
  with a main read whose unit is empty and a `#unit` read stating `widget` and `furlong` with the
  unit quote; then the same entry with its unit written `widget·furlong^-3` and
  `widget furlong^-3`; then an entry like the first except for its quantity, whose dimension
  is that of `1/furlong`, and its unit `1/furlong`, with the same reads; then the first entry with the `#unit` read stating
  `widgets` and `furlong`, where the alias table gives `widget` for `widgets`; then the first
  entry with the `#unit` read stating only `widget`, with
  a `#unit` quote sharing no eight-word run with the unit quote, with the `#unit` read missing,
  and with the main read giving a unit; then an entry with basis `documented elsewhere` and unit
  `furlong` whose `#unit` read states `widget`
- **WHEN** the check runs on each
- **THEN** it reports nothing for the first, for each spelling variant, for the `1/furlong`
  entry and for the `widgets` read, and the entry for each of the others

#### Scenario: A named unit system states its base units

- **GIVEN** the entry with basis `implied by unit system` and unit `widget/furlong^3`, a table
  `UNIT_SYSTEMS` patched to hold `WF` for `widget` and `furlong`, and `#unit` reads stating
  `WF`, `wf` and `XY`; then the entry with basis `documented elsewhere` and a read stating `WF`
- **WHEN** the reads are compared
- **THEN** it reports nothing for `WF` and `wf`, and reports the `XY` read and the documented
  entry's read

#### Scenario: An unknown value must be read as unknown

- **GIVEN** an entry with `value=None` whose read reports a number
- **WHEN** the check runs
- **THEN** it reports the entry

#### Scenario: Every entry has exactly one read

- **GIVEN** a registry entry with no recorded read, and a recorded read for a name no entry has
- **WHEN** the check runs
- **THEN** it reports both

#### Scenario: The committed reads agree

- **GIVEN** the committed registry, field units, statements and second reads
- **WHEN** the checks run
- **THEN** they report nothing

### Requirement: Numbers are parsed from text as printed

`mosquito_cfd.fly.numbers.numbers_in(text)` SHALL return every number in `text`, in order, as a
float, and is the parser used by the registry, the second-read checks and the restatement scan.
It SHALL read: a sign from `-`, `+`, the Unicode minus or an en dash written directly before a
digit or a decimal point, except that a hyphen directly after a digit, with no space,
separates a range and is not a sign, and that an en dash is a minus (as text taken from a PDF
often prints it) unless it directly follows something a range can end with: a digit, a letter
of any script, one of the unit marks `°`, `%`, `‰`, `′`, `″`, or a closing bracket `)`, `]`,
`}` (`5°–10°` is 5 and 10, `(2)–(3)` is 2 and 3). After anything else, such as white space,
an opening bracket, a comparison sign, a quotation mark, Markdown emphasis or code marks, a
table bar or another dash, it is a minus (`**–3**` is −3); decimals with or without a leading or trailing digit; exponent forms
`e`, `× 10^n`, `x 10^n` and `× 10` followed by superscript digits and sign, with a middle dot
(`·` or `⋅`) accepted in place of `×` (`115 · 10⁻⁶` is 1.15e-4), each parsed as the equivalent `e` literal, with an en dash accepted as the exponent's minus; a comma followed by exactly three digits, or a thin or narrow no-break
space followed by exactly three digits, as a thousands separator; any other comma or space as a
separator. On text holding only unsigned plain decimals it SHALL agree with
`tests/_spec_claims.number_tokens`, which is sign-blind and does not read exponents, so that
parser is not reused.

#### Scenario: A minus printed as an en dash is read as a minus

- **GIVEN** the texts `–12.5°`, `angle was –12.5`, `(–0.5, 0.5)`, `2 –3`, `2–3`,
  `2 – 3`, `pp. 12–14`, `4e–07`, `5°–10°`, `2 furlong–3 furlong`, `IL–3`, `–2––1`,
  `**–3**`, `≠–3`, `“–3”` and `(2)–(3)`
- **WHEN** `numbers_in` reads each
- **THEN** it returns `[-12.5]`, `[-12.5]`, `[-0.5, 0.5]`, `[2, -3]`, `[2, 3]`, `[2, 3]`,
  `[12, 14]`, `[4e-07]`, `[5, 10]`, `[2, 3]`, `[3]`, `[-2, -1]`, `[-3]`, `[-3]`, `[-3]` and
  `[2, 3]`, and a `FlyValue` of `-12.5` is accepted for the second text while
  one of `12.5` is refused

#### Scenario: Printed forms are read as numbers

- **GIVEN** the texts `3.25 apples and 17 pears`, `[2.0, 0.75, 3.5]`, `[1,2,3]`, `4e-07`,
  `4.25 × 10⁻³`, `4.25 × 10^-3`, `1,234`, `1,234,567`, `1 234` with a thin space, `2–3`, `2-3`,
  `x=-5`, `−12` with a Unicode minus, `0 0 -12`, `1 - 2`, `17.`, `.5` and `no digits`
- **WHEN** `numbers_in` reads each, one parametrised case per text
- **THEN** it returns `[3.25, 17.0]`, `[2.0, 0.75, 3.5]`, `[1.0, 2.0, 3.0]`, `[4e-07]`,
  `[float("4.25e-3")]` twice, `[1234.0]`, `[1234567.0]`, `[1234.0]`, `[2.0, 3.0]` twice, `[-5.0]`,
  `[-12.0]`, `[0.0, 0.0, -12.0]`, `[1.0, 2.0]`, `[17.0]`, `[0.5]` and `[]`

#### Scenario: The fly parser agrees with the mosquito tokeniser on plain decimals

- **GIVEN** texts holding only unsigned plain decimals
- **WHEN** both parsers read them
- **THEN** `numbers_in` equals the floats of `number_tokens`

### Requirement: Code-sourced values cite the line in effect

A git source SHALL be cloned to its directory under `FLY_DATA_ROOT` at the manifest's commit, and
read object by object with `git cat-file`, from the pinned commit through its trees to the
file; no code from it is run. The read names the clone's `.git` as git's repository, so a
clone whose `.git` is not a repository is reported rather than read from a repository in
a folder above it; and since git checks the ownership only of a repository it finds itself, a
clone on a share owned by another account is read rather than refused for "dubious ownership".
Because the clone's own configuration, refs and
objects are then trusted, and another account can write them, the read SHALL pass
`--no-lazy-fetch` and `--no-replace-objects` to git itself, so no transport or upload-pack command
the clone names is run to fetch a missing object, and no replace ref makes the pinned commit show
other content; and, since git does not check an object's hash when it reads one, the check SHALL
hash every object it reads and report a quote whose commit, tree or file object does not match
its name, so content put under an object's name (in the object file, or in a store named in
`objects/info/alternates`) is not quoted. The commit's first line SHALL name its tree, and the path SHALL lead through trees to a
regular file, each entry's kind read from its mode as git reads it (octal digits, so a
zero-padded mode is the same kind); a malformed tree, one naming an entry twice, one with an empty, `.` or `..`
name, or one out of git's order (a tree's name compared as if it ended in `/`) is
reported rather than read, since git, which assumes that order, could read it otherwise. Lines are numbered
as git numbers them: only a newline ends one. Variables in the environment that name another
repository or object store are not passed to git, and each read has a time limit; when it
runs out, the whole process tree of the read is killed (on Windows the `git` found first
can be a launcher whose child holds the output), and a git that cannot be started is
reported. A git older
than 2.45 does not know `--no-lazy-fetch` and exits with an error; a quote that cannot be read is
reported with git's error (its last `fatal:` line, not a warning). (A general
`protocol.allow=never` is not enough: the clone's own `protocol.<name>.allow` overrides it.) A `FlyValue`, `FieldUnit` or
statement whose source (for a `FlyValue`'s unit, its `unit_source_id`; for a `FieldUnit`, its
`doc_source_id`) is a git source SHALL have a `path:line` locator and a quote that is that line
stripped of surrounding whitespace or, when the stripped line is longer than the 240-character
quote cap, a contiguous substring of it; the registry check reports a locator of another form,
and a `path:line` locator whose path differs from a statement's `file` or a field unit's
`doc_file`. A statement whose reading is `not stated` is the exception: its locator names the
paths searched, and neither the `path:line` rule nor the code-quote check applies to it. A
code `FlyValue` SHALL record in `effective` whether that line is the value the model or task
actually uses, after any other file or code that overrides it, with `override_locator` naming
the override; the overriding value is its own entry. The order and meaning of MuJoCo's ellipsoid
fluid coefficients SHALL be cited from a MuJoCo git source at the version the stack pins, from
its documentation file and its engine source.

The code-quote check SHALL be a function over a repository, a commit and quotes with their
`path:line` locators. Where `FLY_DATA_ROOT` is set, a test SHALL apply it to every non-empty
quote and unit quote from a git source.

#### Scenario: A code quote that is not its line fails

- **GIVEN** a synthetic git repository in a temporary directory with a short line and a line of
  300 characters, and quotes of: the short line exactly; part of the short line; text not in the
  long line; a 240-character substring of the long line
- **WHEN** the code-quote check runs
- **THEN** it reports the second and third and not the first and fourth

#### Scenario: A clone configured to fetch through a command runs nothing

- **GIVEN** a synthetic git repository configured as a partial clone whose promisor remote names
  an upload-pack command that writes a marker file, which also allows the `file` transport, and
  a commit it does not hold
- **WHEN** the code-quote check reads a quote at that commit
- **THEN** it reports the quote, and the marker is not written, although a plain `git show` of
  that commit writes it

#### Scenario: A clone cannot replace what its commit holds

- **GIVEN** a synthetic git repository with a replace ref swapping the quoted file's blob for
  another, so a plain `git show` of the commit shows the other content
- **WHEN** the code-quote check reads the quote at that commit
- **THEN** it reports nothing; and every read passes `--no-lazy-fetch` and
  `--no-replace-objects` to git before the command

#### Scenario: Lines are numbered as git numbers them

- **GIVEN** a file whose first line holds a form feed, a lone carriage return and a line
  separator, and whose second ends in a carriage return and a newline
- **WHEN** the code-quote check reads quotes of lines 1, 2 and 3
- **THEN** lines 1 and 2 match, and line 3 is reported as not in the file

#### Scenario: A repository named in the environment is not read

- **GIVEN** `GIT_DIR`, `GIT_COMMON_DIR`, `GIT_OBJECT_DIRECTORY` and `GIT_WORK_TREE` naming
  another repository
- **WHEN** the code-quote check reads a quote of the clone
- **THEN** it reads the clone and reports nothing

#### Scenario: A clone cannot forge an object under its name

- **GIVEN** a synthetic git repository whose quoted file's blob, a tree on its path, or its
  commit has other content written under the same object name, in the object file or in a store
  named in `objects/info/alternates`, so a plain `git show` of the file shows the forged blob;
  including a tree rewritten to name another blob that is itself whole
- **WHEN** the code-quote check reads the quote at that commit
- **THEN** it reports the quote, and reports nothing once the object is restored

#### Scenario: A quote that cannot be read gives the reason

- **GIVEN** a synthetic git repository, a commit it does not hold, and paths that name a
  directory, run through a file, name a symbolic link, or do not exist; commits whose tree is
  malformed or names a file twice; trees with an empty, `.` or `..` name or out of git's
  order; a commit whose first line names no tree; a clone whose `.git` is an empty folder
  inside another repository; a warning from git before its error, and only warnings; a git
  that cannot be started; and a read that does not finish in time, through a stand-in git
  whose child holds the output
- **WHEN** the code-quote check reads a quote there
- **THEN** it reports each quote once as not readable, with git's error (not its warning) for
  the missing commit, and the check does not raise; the stand-in's child is gone before it
  could finish; a tree in git's order with a file after a tree of a shorter name is read, as is
  one with zero-padded modes, and a mode that is not octal digits is reported as malformed

#### Scenario: A missing clone fails when the data root is set

- **GIVEN** `FLY_DATA_ROOT` set and a git source with no clone in its directory
- **WHEN** the data-gated test runs
- **THEN** it fails naming the source

### Requirement: Units documented outside a file are recorded separately

A documented unit SHALL be recorded as a `FieldUnit`: a unit or convention that a file does not
state but its documentation does (a README in the deposit, a data descriptor, the paper's
supplement), kept in `FIELD_UNITS` keyed by its name. Construction of a `FieldUnit` checks the
form of its own fields only and SHALL raise `ValueError` for any breach of:
- `name`, fully matching `[a-z0-9_]+`;
- `data_source_id` and `doc_source_id`, fully matching `[a-z0-9_]+`; `file`, `path` and
  `doc_file` non-empty; `member` and `doc_member` empty or non-empty;
- `locator`, under the `FlyValue` locator rule (a page alone is refused);
- `unit`, non-empty, and `convention`, empty or a value of the `FlyValue` convention allowlist
  for that unit;
- `quote`, verbatim, non-empty, at most 240 characters, containing the unit as a whole unit (the
  `FlyValue` quote rule defines "whole");
- `note`.

The registry check SHALL report, over the explicit manifest and inventories: a `data_source_id`
or `doc_source_id` that is not a manifest source; a field that `has_field` does not find at
`data_source_id`, `file`, `member` and `path`; a `doc_file` that is not one of its source's files
(any repository path for a git source); a `doc_member` that is not given exactly when `doc_file`
is an archive in the inventory, or that is not a member of it; and, when the doc file or member is
`text` in the inventory, a locator that is not `line <n>`.

Its second read SHALL be given the name, a one-line description of the field, the doc file and
member and the locator, never the unit, convention or quote, and SHALL answer with `unit`,
`convention` and `quote`. The check SHALL report a unit that differs after normalisation, a
convention that differs, and a read quote that shares no run of eight words with the entry's
quote (or, for a quote under eight words, is not equal to it) after whitespace and hyphenation
are normalised.

`quote_at_line(text, n, quote)` SHALL report a quote that is not contained in line `n` of
`text`. Where `FLY_DATA_ROOT` is set, a test SHALL apply it to every `FieldUnit` and every
statement with a reading other than `not stated` whose doc file or member is `text`, reading a
member from the archive extracted into scratch. A file SHALL be read or extracted only when it
has the size and SHA-256 its committed inventory records; a file that does not, or whose
inventory records none, SHALL be reported and left unread. A
documented unit SHALL be rendered marked as documented and never merged with a unit the file
states.

#### Scenario: A malformed field unit is refused

- **GIVEN** a valid `FieldUnit` changed in one field, each case parametrised: a name `Bad-Name`; a
  doc source id `Bad-Id`; an empty path; a locator `p. 12`; an empty quote; a quote not
  containing the unit; unit `s` with a quote that holds it only inside `ms`; unit `°` with a
  quote that holds it only inside `°C`; convention `peak-to-peak` for unit `Hz`
- **AND** a valid `FieldUnit` of unit `°` whose quote holds `°` directly after a digit
- **WHEN** each is constructed
- **THEN** each changed case raises `ValueError` naming its field, and the last is accepted

#### Scenario: A field unit must point at what exists

- **GIVEN** a synthetic manifest and inventory with a zip holding a data member and a text member
  `README.txt`, and field units with, in turn: a path the inventory does not hold; an unknown
  doc source; a doc file the source does not list; the zip as doc file with no doc member; a doc
  member the zip does not hold; the `README.txt` member with locator `the second paragraph`; a
  git doc source with doc file `a/readme.md` and locator `b/readme.md:3`; and the `README.txt`
  member with locator `line 3`
- **WHEN** the registry check runs on each
- **THEN** it reports each case but the last

#### Scenario: A field unit read differently is reported

- **GIVEN** reads of a `FieldUnit` giving another unit, another convention, and a quote sharing no
  eight-word run with the entry's
- **WHEN** the check runs on each
- **THEN** it reports the entry each time

#### Scenario: A quote is checked at its text line

- **GIVEN** a synthetic README text whose line 3 holds the quote
- **WHEN** `quote_at_line` runs for line 3 and for line 4
- **THEN** it reports nothing for line 3 and the quote for line 4

#### Scenario: Text-file quotes are at their lines where the data is present

- **GIVEN** `FLY_DATA_ROOT` set and a `FieldUnit` citing line 3 of a README, top-level or inside a
  zip
- **WHEN** the data-gated test runs
- **THEN** it applies `quote_at_line` to the downloaded file or the extracted member and fails if
  the quote is not there

#### Scenario: A text file is read only when it matches its inventory

- **GIVEN** a README whose bytes were changed after its inventory was written, one that grew,
  and one whose inventory records no size or hash
- **WHEN** the text-quote check runs
- **THEN** it reports `sha256`, `bytes` and the missing identity respectively, and extracts no
  archive of an unverified file

### Requirement: Statements printed only in prose are recorded and second-read

A fact a source states in prose, with no number as its payload, SHALL be recorded as a
`DocumentStatement` in `STATEMENTS` in `mosquito_cfd.fly.registry`, keyed by its name.
Construction of a statement checks the form of its own fields only and SHALL raise `ValueError`
for any breach of:
- `name` and `source_id`, fully matching `[a-z0-9_]+`; `file` non-empty; `member` empty or
  non-empty;
- `question`, one line saying what the statement answers;
- `options`, a tuple of at least two short answers that includes `not stated`, and `reading`, one
  of `options`; `numbers_in` of `reading` and of each option SHALL be empty, since a number a
  finding needs is a `FlyValue`; and no option SHALL hold `;`, which separates the options in the
  rendered prompt;
- when `reading` is not `not stated`: `locator` under the `FlyValue` locator rule (one sentence,
  table cell, line or equation, a page alone refused) and `quote` verbatim, non-empty, at most
  240 characters;
- when `reading` is `not stated`: `quote` empty, and `locator` naming what was searched (files and
  sections; a page range is allowed);
- `kind` in {`primary`, `secondary`}, `secondary` requiring a non-empty note; and `note`.

The registry check SHALL report, over the explicit manifest and inventories: a `source_id` that
is not a manifest source; a `file` that is not one of its source's files (any repository path
for a git source); for a reading other than `not stated`, a `member` not given exactly when the
file is an archive, and a locator that is not `line <n>` when the file or member is `text`; for
a reading of `not stated`, a `member` given when the file is not an archive (for an archive it
may be empty, the locator then naming the members searched); a `member` that is given and is
not one of the archive's members; and a `dataset` source with no statement named `<source_id>_species` whose
question asks which species the source's data comes from.

The second reader SHALL be given the name, the question, the options, the file and member and the
locator, never the reading or the quote, and SHALL answer with `reading` and `quote`. The check
SHALL report a different reading; for a reading other than `not stated`, a read quote that
shares no run of eight words with the entry's quote (or, for a quote under eight words, is not
equal to it) after whitespace and hyphenation are normalised; and a missing or orphan read. A
statement prompt that may give the reader the answer is listed for review, not reported (see
"Heuristic checks list items for review and fail nothing").

Non-empty quotes from text files and git sources are checked against the file where
`FLY_DATA_ROOT` is set, by `quote_at_line` and the code-quote check. A quote from a PDF is not machine-checked; its
second read is the only control, and the inventory page says so.

#### Scenario: A malformed statement is refused

- **GIVEN** a valid statement changed in one field, each case parametrised: a name `Bad-Name`; a
  source id `Bad-Id`; a locator `p. 12` with a reading other than `not stated`; a `reading` not
  in `options`; `options` without `not stated`, or with one option; a number in `reading` or in an
  option; an option holding `;`; an empty or 241-character quote with a reading other than `not stated`; a non-empty
  quote with reading `not stated`; kind `secondary` with an empty note
- **WHEN** it is constructed
- **THEN** each case raises `ValueError` naming its field

#### Scenario: A statement that the source does not make is recorded

- **GIVEN** a statement with reading `not stated`, an empty quote and a locator
  `main text pp. 2-5 and supplement sections 1-3`, and a second read answering `not stated` with
  an empty quote
- **WHEN** it is constructed and checked
- **THEN** no error is raised and nothing is reported; a read answering another option is
  reported

#### Scenario: A statement not made in code or in an archive is recorded

- **GIVEN** a synthetic manifest and inventory, a `not stated` statement from a git source with
  an empty quote and a locator naming two repository paths searched, and a `not stated`
  statement whose file is a zip, with an empty member and a locator naming the members searched
- **WHEN** the registry check runs, and the code-quote check and the text-line test are applied
  as they are to the committed registry
- **THEN** nothing is reported for either statement, and neither check is applied to them

#### Scenario: A statement must point at what exists

- **GIVEN** a synthetic manifest and inventory, and statements with an unknown source, a file the
  source does not list, an archive file with no member and a reading other than `not stated`, a
  member the archive does not hold, a `not stated` statement with a member for a file that is
  not an archive, a text member with locator `the second paragraph`, and a git-source statement
  with file `a/model.xml` and locator `b/model.xml:3`
- **WHEN** the registry check runs
- **THEN** it reports each

#### Scenario: A statement read differently is reported

- **GIVEN** a statement and reads giving another option, a quote sharing no eight-word run with the
  entry's, and no read at all; and a read for no statement
- **WHEN** the check runs
- **THEN** it reports each

#### Scenario: Every dataset source states its species

- **GIVEN** a synthetic manifest with two dataset sources and a statement `<id>_species` for one
- **WHEN** the registry check runs
- **THEN** it reports the other source

### Requirement: Heuristic checks list items for review and fail nothing

The three heuristic checks SHALL list items for a person to read and SHALL fail nothing. They
are: entries that may disagree without a conflict group, second-read prompts that may give the
reader the answer, and fly documents that may restate a registry value. Each SHALL be a function over explicit inputs that returns a list of review items. It
SHALL raise nothing, and no test SHALL fail because the committed data gives an item; the tests
of these functions assert which items synthetic input gives. The only test the committed items
affect is the generated-block check, which fails while the committed `review` block differs
from its rendering and passes once the page is rewritten. There SHALL be no acknowledgement
or exemption list for them. The registry check, the second-read checks and `value()` SHALL NOT
depend on them.

The items SHALL be rendered in the `review` block of `docs/fly/sourced-values.md`, so an item
that appears or goes changes the committed page and shows in the pull request's diff. A pull
request that changes the block SHALL list the block's items in its description, each with one
line from the author saying what it is. A person reads the items and decides; the page says so.

An item of the first kind SHALL be a pair of `SOURCED` entries with one `quantity`, `subject`,
`side`, `species` and `condition`, both with a value, both with qualifier `=`, both of kind
`primary`, both with `effective` `in effect` or `not applicable`, not sharing both `source_id`
and `locator`, with no shared `conflict_group`, and either one unit after the alias table and
different values, or units that differ after the alias table. A different-unit pair is marked `units differ`, since
nothing is converted. A pair is unordered and listed once, its names sorted.

An item of the second kind SHALL name a read key, the part of the prompt that matched
(`description`, `question` or `locator`) and the kind of match, never the matched text. There
SHALL be one item for each distinct read key, part and kind of match, so a second kind of match
in a prompt already listed adds an item. For a statement prompt both the question and the
locator are read. The matches are:
- for a `FlyValue` prompt, in the description: a number equal to the value (`value`), any run of
  five words of the quote (`quote words`), the unit when not empty (`unit`), or any value of the
  convention allowlists or a qualifier other than `=` (`convention or qualifier`), the words
  matched whole and case-insensitively; in the locator: the value directly before its unit when
  the unit is not empty (`value`), any run of five words of the quote (`quote words`), or the
  entry's own convention or qualifier other than `=` as a whole word
  (`convention or qualifier`). The file name is not read;
- for a statement prompt: the reading outside its list of options (`reading`), or any run of
  five words of the quote (`quote words`).

An item of the third kind is defined in "Possible restatements of registry values are listed
for review".

#### Scenario: Entries that may disagree are listed

- **GIVEN** two primary entries with qualifier `=`, one quantity, subject, side, species,
  condition and unit, both in effect, from different locators, with different values and no
  conflict group; then the same pair with different units; then the first pair with, in turn,
  equal values, different conditions, one locator and source shared, one conflict group shared,
  one of them `secondary`, one with qualifier `<`, one with `value=None`, and one `overridden`
- **WHEN** the review function runs on each
- **THEN** it returns the first pair once with its names sorted, the second pair marked
  `units differ`, and nothing for each of the other variants

#### Scenario: Prompts that may give the answer are listed

- **GIVEN** prompts for an entry of `-317.25` `Hz` with convention `cycles per second`: (a) a
  description holding `-317.25`; (b) a description holding five consecutive words of the quote;
  (c) a description `peak-to-peak stroke amplitude`; (d) a locator
  `the sentence 'f = -317.25 Hz'`; (e) a locator holding `cycles per second`; (f) a file name
  `mean_x.mat`; (g) a locator `Table 3, row 2` for an entry of value `3`; and statement prompts
  (h) whose question holds the reading, (i) holding five consecutive words of the quote, and
  (j) holding the reading only inside its list of options
- **WHEN** the review function runs
- **THEN** it returns one item each for (a) to (e), (h) and (i), each naming its read key, part
  and kind of match and not holding the matched text, and nothing for (f), (g) and (j)

#### Scenario: Review items fail no check

- **GIVEN** a synthetic registry and reads for which the review functions return an item of each
  kind
- **WHEN** the registry check and the second-read checks run, and `value` is called for each
  entry of the listed pair
- **THEN** the checks report nothing and `value` returns each entry's value

### Requirement: Generated blocks equal their rendering

`tests/_fly_blocks.py` SHALL render, check and rewrite marked blocks in two pages, with markers
`<!-- fly:<name> begin (generated by tests/_fly_blocks.py) -->` and `<!-- fly:<name> end -->`:
- `docs/fly/data-inventory.md`: `sources` (id, citation, DOI, licence, files, total bytes,
  retrieved; and each `not_obtained` record of the manifest with its reason), `inventory` (per
  source and file: kind; nodes with path, node, dtype, shape with its order, units, and
  `element 0 of N` for sampled structs) and `findings` (id, question, status, answer, evidence,
  note);
- `docs/fly/sourced-values.md`: `values` (name, quantity, qualifier with value and unit,
  convention, spread with its kind, `n` with `n_of`, subject, species, condition, side,
  retargeted, source, locator, kind, effective, note), with the members of each conflict group
  shown together; `statements` (name, question, reading, source, file, locator, kind, note); and
  `review`, the items of the three heuristic checks under one heading each: entries that may
  disagree (both names, and `units differ` where marked), prompts that may give the answer (read
  key, part, kind of match) and possible restatements (path or finding id, line number, entry
  name). The block prints no registry value. Items under each heading are sorted, and a path
  is relative to the repository root with forward slashes.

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
- an empty registry, statement list, manifest or findings list renders the single line
  `_None yet._`, and so does the `review` block when no check gives an item; otherwise each of
  its three headings is rendered, with `_None._` under one that has no item. The pages are committed with empty blocks in the tooling pull request and filled
  in the data pull request.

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
after its number). Each page SHALL link to the other.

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

- **GIVEN** an empty registry, statement list, manifest and findings list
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

- **GIVEN** temporary copies of both pages, one with a marker missing, one duplicated, or one
  reversed
- **WHEN** `rewrite` runs
- **THEN** it raises and neither file changes

#### Scenario: The pages state what they may be relied on for

- **GIVEN** the committed pages
- **WHEN** their fixed prose is read
- **THEN** each required statement is present outside the blocks and each page links to the
  other

### Requirement: Possible restatements of registry values are listed for review

The restatement scan SHALL list where a fly document may restate a registry value instead of
pointing to the values page by entry name, since each number has one home there. It is one of
the heuristic checks: its hits are review items, rendered in the `review` block, and fail no
test.

The restatement scan SHALL read the fly documents: `docs/fly/**/*.md`,
`docs/superpowers/specs/*fly*.md` and `openspec/changes/add-fly-*/**/*.md`, plus the `answer`
and `note` of every finding in `examples/fly_data/findings.json`. Plans under
`docs/superpowers/plans/` and the mosquito pages are not scanned. Outside the generated blocks, a
scan line is a Markdown paragraph, list item or table row with its line breaks collapsed. A
generated block runs from a line that is exactly a begin marker to the next line that is exactly
an end marker; a marker quoted inside a sentence is prose, a begin marker that no end marker
line follows starts no block and so hides nothing, and scanning resumes after each block. Before
matching, a list item SHALL drop its label, which is read only at the start of the scan line (an ordered-list number such as `7.`, or the item
number after a task checkbox, such as the `8.6` of `- [ ] 8.6`), and the scan SHALL NOT read
numbers inside a backtick span whose content is an identifier (a letter or underscore followed by
letters, digits, underscores and dots): the scan masks those spans' digits before it calls
`numbers_in`, whose own behaviour does not change. Units and keywords SHALL still be matched
inside such spans.

A scan line SHALL be a hit for a registry entry when `numbers_in` finds a number in it equal to
the entry's value or upper bound and, in the same scan line:
- for an entry with basis `printed` and a unit, the unit appears directly after that number,
  normalised through the alias table, with nothing, a space, a no-break or thin space, or a hyphen
  between;
- for an entry with an empty unit, one of its quantity's keywords appears;
- for an entry whose basis is not `printed`, its unit appears directly after that number as in
  the first bullet, or one of its quantity's keywords appears.

Keywords SHALL match as whole words, case-insensitively. The scan SHALL be a function over an
explicit registry and explicit `{path: text}` and findings, returning one item for each hit: the
path and the number of the file line where the scan line starts (or the finding id and field),
and the entry name. No file is exempt. A value written in a different but equivalent unit (a
scaled prefix) is not detected.

From the data pull request's last commit, the design SHALL no longer hold its paragraph saying
its literature values are not yet verified and SHALL have a heading `Corrections from stage 0`.
Until then the design's own values appear as items in the `review` block.

#### Scenario: Each printed form of a restated value is caught

- **GIVEN** entries of `-317.25` `Hz`, `-1234.5` `fps`, `-12.125` `mm` and `4.25e-17` `kg`, and
  fly documents holding `-317.25Hz`, `-317.25 Hz` with a no-break space, `-317.250 Hz`,
  `-317.25` and `Hz` split across a wrapped line, `-317.25 hertz`, `-1,234.5 fps`, `−12.125 mm`
  with a Unicode minus, `-12.125-mm`, `4.25E-17 kg` and `4.25 × 10⁻¹⁷ kg`
- **WHEN** the scan runs
- **THEN** each line is a hit

#### Scenario: A longer number is not a hit

- **GIVEN** the entry of `-317.25` `Hz` and a fly document holding `-2317.25 Hz`
- **WHEN** the scan runs
- **THEN** it returns no item

#### Scenario: Unitless values are matched by whole-word keyword

- **GIVEN** an entry of `7919` for a quantity whose keywords include `runs`, and lines
  `7919 runs`, `7919 RUNS`, `7919 apples` and `7919 reruns`
- **WHEN** the scan runs
- **THEN** the first two are hits and the last two are not

#### Scenario: An implied unit is matched by unit or keyword

- **GIVEN** an entry of `-0.00037` with basis `implied by unit system`, unit `s` and keyword
  `step_dt`, and lines `step_dt=-0.00037`, a line holding the backticked identifier `step_dt`
  followed by `= -0.00037`, `-0.00037 s` and `-0.00037 apples`
- **WHEN** the scan runs
- **THEN** the first three are hits and the fourth is not

#### Scenario: Only a label at the start of a line is dropped

- **GIVEN** the lines `The number of runs was 7919. Those were repeated.` with the entry of
  `7919` `runs`, and `It spans 1 - 2.5 furlong.` and `Margins of 5 - 10 furlong.` with entries
  of `2.5`, `12.5` and `510` furlong
- **WHEN** the scan runs
- **THEN** the `7919` and `2.5` entries are hits and the `12.5` and `510` entries are not

#### Scenario: The scan resumes after each generated block

- **GIVEN** a page with a restated value before its first block, inside two blocks, between
  them and after the last, and a document that quotes a begin marker inside a sentence
- **WHEN** the scan runs
- **THEN** the three restatements outside the blocks are hits at their lines, the two inside
  are not, and the quoted marker does not stop the scan

#### Scenario: Text from a file or a record cannot forge a marker

- **GIVEN** an inventory whose unit attribute, node path and link hold a block marker, and a
  manifest, registry entry, statement and finding that hold one
- **WHEN** the pages are rewritten twice and checked
- **THEN** no block holds `<!--`, the check passes, and the second rewrite changes nothing

#### Scenario: List-item labels and backticked identifiers are not numbers

- **GIVEN** the entry of `7919` with keyword `runs`, and lines `- [ ] 7919 Count the runs`,
  `7919. Count the runs` and a line holding the backticked identifier `lpt7919` and the word
  `runs`
- **WHEN** the scan runs
- **THEN** none is a hit

#### Scenario: Plans and mosquito pages are not scanned

- **GIVEN** the same restated value in a plan under `docs/superpowers/plans/`, in a mosquito
  page, in the design doc and inside a generated block of a fly page
- **WHEN** the scan runs on the paths it selects from that tree
- **THEN** it returns an item for the design doc only

#### Scenario: Finding answers are scanned

- **GIVEN** a finding whose answer restates a registry value with its unit
- **WHEN** the scan runs
- **THEN** it returns an item naming the finding id, the field `answer` and the entry

#### Scenario: An item names its file line

- **GIVEN** a fly document whose paragraph starting on line 5 wraps over three lines and
  restates a registry value on its last line
- **WHEN** the scan runs
- **THEN** it returns one item with that path, line 5 and the entry name, and the item does not
  hold the value

#### Scenario: The design is corrected

- **GIVEN** the data pull request's last commit
- **WHEN** the design tests run
- **THEN** the design has no paragraph saying its values are not yet verified, and it has a
  heading `Corrections from stage 0`

### Requirement: Findings cite inventory fields, registry entries or statements that exist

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
`refuted`, `unresolved`}, a `note` and `evidence`. Every evidence item SHALL be exactly one of:
- `{"inventory": {"source_id", "file", "member", "path"}}` (with `member` present exactly when the
  file is an archive), naming a field `has_field` finds that is not `/`;
- `{"registry": name}`, naming an entry in `SOURCED`;
- `{"statement": name}`, naming an entry in `STATEMENTS`.

A `confirmed` or `refuted` finding SHALL have at least one evidence item; its registry evidence
SHALL name entries with a value, and its statement evidence SHALL name statements whose reading
is not `not stated`. An `unresolved` finding SHALL have a non-empty note saying what would settle
it. Each answer SHALL name every evidence item it cites in backticks: the path, entry name or
statement name. Answers come from the committed inventories, the registry and the statements,
not from opening the data by hand. A finding with a key outside these six, or without a `note`,
is reported, as is a `schema` that is not the integer 1 (a bool is not).

Five findings are the stage 0 gate: `muijres_s1_force_sets_exist`, `muijres_s1_force_scaling`,
`paired_wing_body_free_flight`, `flybody_clips_map_to_muijres_sequences` and
`melis_robot_scaling_disagreement`. Their statuses SHALL be the ones the user accepted on 2026-12-14, pinned
in `tests/test_fly_findings.py`: the first, second, third and fifth `confirmed`, and
`flybody_clips_map_to_muijres_sequences` `unresolved`, held open, not failed, by the user
(2026-12-14); a gate finding that is not `confirmed` SHALL say so in its note. The design's gate
section, which ends at the next rule or heading, SHALL name each gate finding in backticks, and
the list item that names the open one SHALL say that it is held open, not failed.

#### Scenario: The findings cover exactly the required questions

- **GIVEN** findings with an id missing, an id repeated, or an id not in the list
- **WHEN** the findings check runs
- **THEN** it reports each

#### Scenario: Status and text are required

- **GIVEN** a finding with status `maybe`, an empty question or answer, a `confirmed` finding
  with no evidence, an `unresolved` finding with an empty note, a finding with an unknown key,
  and a finding without a note
- **WHEN** the check runs
- **THEN** it reports each, naming the finding

#### Scenario: Evidence points at something that exists

- **GIVEN** inventory evidence naming a missing field, evidence naming `/`, archive evidence with
  no member, inventory evidence that is not an object, lacks a key or has an unknown key,
  registry evidence naming an unknown entry or one with `value=None`, statement evidence naming
  an unknown statement or one read as `not stated` (the last two on a `confirmed` and on a
  `refuted` finding), an item with two kinds, no kind, or an unknown key
- **WHEN** the check runs
- **THEN** it reports each, naming the finding and the evidence item

#### Scenario: Answers name their evidence in backticks

- **GIVEN** a finding citing `/t` whose answer mentions only `/time`, one citing an entry named
  without backticks, and one citing a statement named in backticks
- **WHEN** the check runs
- **THEN** it reports the first two and not the third

#### Scenario: The gate findings have the accepted statuses

- **GIVEN** the committed findings and the design
- **WHEN** the gate test runs
- **THEN** each gate finding has its pinned status, the unresolved one's note says it is held
  open, not failed, and the design's gate section names all five and says the open one is held
  open

#### Scenario: The committed findings pass

- **GIVEN** the committed findings, inventories, registry and statements
- **WHEN** the check runs
- **THEN** it reports nothing

