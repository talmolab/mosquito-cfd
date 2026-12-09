# Fly stage 0a: data inventory and sourced values — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Download the fruit fly datasets, generate a committed inventory of what each file
actually holds, and enter every literature value the fly design quotes into a registry with a
primary source, a locator and a second read.

**Architecture:** A new subpackage `mosquito_cfd.fly` with four small modules: a sources manifest
(identity, licence, checksums), content-based file identification with safe archive handling,
describers that turn a file into a deterministic tree of names, shapes, types and stated units,
and a registry of sourced values. Two documentation pages are rendered from the committed
inventory JSON and the registry, with tests that the pages equal the rendering. Nothing of the
mosquito's is edited.

**Tech Stack:** Python 3.11+, numpy, h5py and scipy (new `fly` dependency group), pytest, uv,
OpenSpec.

**Spec:** `docs/superpowers/specs/2026-12-08-fly-surrogate-in-the-loop-design.md` (stage 0,
"Rules for data, numbers and tests", "Keeping fly values apart from mosquito values").

**Scope: this is stage 0a, not all of stage 0.** The design's stage 0 also asks for a tested
loader per source, with each convention confirmed by reproducing something published. Loader
signatures and tests depend on what the files hold, which nobody has seen. Under the design's own
rule ("plans follow the data"), loaders are stage 0b: a second OpenSpec change,
`add-fly-data-loaders`, planned from the inventory this plan produces. Task 11 ends by handing
that inventory to the user.

**Two deliberate differences from the design text**, to be written back into the design in
Task 11:

- The fly registry uses its own value class, `FlyValue`, instead of reusing
  `flight_scale.SourcedValue`. `SourcedValue` validates against module-level mosquito allowlists,
  so reusing it means editing `flight_scale.py`, which the mosquito session is working in.
- Registry values are stored in the unit the source prints, as the mosquito registry does, not
  converted to SI. Quoting accurately comes first; conversion belongs with the loaders.

## Global Constraints

- Every stage is an OpenSpec change that passes `/review-openspec` and gets the user's approval
  before implementation. Change id: `add-fly-data-inventory`.
- Work happens in a git worktree at `.claude/worktrees/add-fly-data-inventory` on branch
  `add-fly-data-inventory`, never in the main checkout (the mosquito session uses it).
- Do not edit: `src/mosquito_cfd/flight_scale.py`, `tests/_flight_scale_blocks.py`,
  `docs/mosquito-flight-scale.md`, anything under `examples/prelim_sweep*`,
  `examples/boundary_pilot`, `examples/settling_check`, or `openspec/changes/decide-boundary-model`.
- Downloads go under the directory named by the environment variable `FLY_DATA_ROOT`, which must
  be outside every git repository. Its home is the lab network share, so the cluster, WSL and
  the second lab machine read the same files:
  `Z:\users\eberrigan\fly-proving-ground` on Windows, `/mnt/hpi_dev/users/eberrigan/fly-proving-ground`
  in WSL, `/hpi/hpi_dev/users/eberrigan/fly-proving-ground` on the cluster (Salk VPN required; see
  "Cluster Path Mappings" in `openspec/project.md`). It sits beside the `mosquito-cfd` folder on
  the share, never inside it. Each source gets its own new, empty subdirectory named by its
  source id. Archive extraction and other scratch work stay on the local disk. Because every
  file is checked against the manifest's SHA-256, a local copy of the share is equivalent, and
  `FLY_DATA_ROOT` may point at one when the share is slow.
- Downloaded files are untrusted. Never unpickle. Never follow an HDF5 external link. Run any
  Python that reads them as `uv run python -I -m ...` from the repository root. Never run code
  from a cloned third-party repository.
- Nothing with a restrictive licence is committed: the flybody datasets are GPL 3.0+, the Muijres
  2014 supplement has no open licence. Variable names, shapes, types, stated units and summary
  statistics are committed; data arrays and paper PDFs are not.
- No request to an outside service carries the user's name, email or project name. Use plain
  `curl -L --fail` with its default user agent.
- Tests first. Each guard is run once against a seeded error to show it fails (the "mutation"
  step in each task); restore the file from saved bytes afterwards and set
  `PYTHONDONTWRITEBYTECODE=1` while doing it.
- Text files are written UTF-8 with LF line endings.
- Commit messages end with `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`. Commits go
  on the feature branch; push and open a pull request only when the user says so.
- Paper values printed in the design are claims to check, not answers. Enter what the source
  prints.

## Review Focus

1. **A file whose extension lies.** A MATLAB v7.3 `.mat` is an HDF5 file; a `.h5` may be
   anything. Files are identified by their leading bytes, and an unrecognised file is recorded
   with size and hash, not guessed at. (Task 3)
2. **An archive that writes outside its directory.** A zip member with `..`, an absolute path, a
   drive letter or a symlink makes the whole archive refused, with nothing extracted. (Task 3)
3. **A file that can run code or reach other files.** Pickle files, `.npz`, object-dtype `.npy`
   and HDF5 external or soft links are recorded as present and not opened or followed. (Tasks 3
   and 4)
4. **An inventory that differs between runs.** Re-running on the same files gives byte-identical
   JSON on Windows and Linux: sorted keys, POSIX relative paths, LF, numbers as fixed-format
   strings, `nan` and `inf` as strings. (Task 5)
5. **A value that matches the design but not the paper.** A registry entry whose second read
   differs from its value fails the suite; an entry with no second read fails the suite. (Task 6)

---

## File structure

| File | Responsibility |
|---|---|
| `pyproject.toml`, `uv.lock`, `.github/workflows/ci.yml` | New `fly` group (h5py, scipy), installed in CI |
| `src/mosquito_cfd/fly/__init__.py` | Package marker, one-line docstring |
| `src/mosquito_cfd/fly/paths.py` | Where downloaded data lives |
| `src/mosquito_cfd/fly/sources.py` | Sources manifest: schema, validation, file verification |
| `src/mosquito_cfd/fly/identify.py` | File kind from leading bytes; safe zip extraction |
| `src/mosquito_cfd/fly/describe.py` | One file → list of node records |
| `src/mosquito_cfd/fly/inventory.py` | Build, write, load and query inventories; CLI |
| `src/mosquito_cfd/fly/registry.py` | `FlyValue`, allowlists, `SOURCED` |
| `examples/fly_data/sources.json` | The committed manifest |
| `examples/fly_data/inventory/<source_id>.json` | One generated inventory per source |
| `examples/fly_data/findings.json` | Answers to the design's open data questions, with evidence |
| `tests/_fly_blocks.py` | Renders the generated blocks of the two pages |
| `docs/fly/data-inventory.md`, `docs/fly/sourced-values.md` | The pages |
| `tests/test_fly_*.py` | One test file per module above |
| `openspec/changes/add-fly-data-inventory/` | Proposal, tasks, spec delta `fly-data-inventory` |

---

### Task 0: Worktree, proposal and review gate

**Files:**
- Create: `openspec/changes/add-fly-data-inventory/{proposal.md,tasks.md,specs/fly-data-inventory/spec.md}`
- Move into the worktree: the design doc and this plan (both untracked in the main checkout)

- [ ] **Step 1:** Use superpowers:using-git-worktrees to create
  `.claude/worktrees/add-fly-data-inventory` from `main` on a new branch
  `add-fly-data-inventory`. Move the design doc and this plan from the main checkout into the
  same paths in the worktree, so the main checkout is left clean.
- [ ] **Step 2:** Read `openspec/AGENTS.md` and `openspec/specs/mosquito-flight-scale/spec.md`.
- [ ] **Step 3:** Read every tree-scanning guard and list which ones will see the new files:
  `tests/_repo_guard.py`, `tests/_stale_claims.py`, `tests/_spec_claims.py`,
  `tests/_readme_guards.py`, `tests/test_grid_anchor_tree.py`, `tests/test_grid_anchor_claims.py`,
  `tests/test_boundary_docs.py`. Record, for each, the globs it scans and whether `docs/fly/`,
  `examples/fly_data/`, `src/mosquito_cfd/fly/` and the new change directory fall inside them.
  This list goes in `proposal.md` under "Impact".
- [ ] **Step 4:** Write the change with `/openspec:proposal`. The spec delta adds one capability,
  `fly-data-inventory`, with these requirements (each with at least one scenario taken from the
  tests in Tasks 2 to 7 and 11):
  1. The sources manifest records identity, licence and checksums.
  2. Files are identified by content, and untrusted content is never executed or followed.
  3. The inventory is generated, deterministic and committed.
  4. Fly sourced values carry a primary source, a locator, a species, a condition and a second
     read.
  5. Generated blocks equal their rendering.
  6. Findings cite inventory fields or registry entries that exist.
  7. Nothing licence-restricted is committed.
- [ ] **Step 5:** Run `openspec validate add-fly-data-inventory --strict`. Expected: valid.
- [ ] **Step 6:** Run `/review-openspec` on the change. Fix what it finds.
- [ ] **Step 7:** Commit the proposal, design and plan. **Stop. Wait for the user's approval of
  the proposal before Task 1.**

---

### Task 1: Dependencies, package and data root

**Files:**
- Modify: `pyproject.toml` (new group), `uv.lock`, `.github/workflows/ci.yml:39`
- Create: `src/mosquito_cfd/fly/__init__.py`, `src/mosquito_cfd/fly/paths.py`
- Modify: `tests/conftest.py` (one fixture)
- Test: `tests/test_fly_paths.py`

**Interfaces:**
- Produces: `paths.DATA_ROOT_ENV = "FLY_DATA_ROOT"`;
  `paths.data_root() -> Path | None` (None when the variable is unset or empty);
  `paths.source_dir(source_id: str) -> Path` (raises `RuntimeError` naming the variable when
  unset; raises `ValueError` when the root lies inside a git work tree);
  pytest fixture `fly_data_root -> Path` that calls
  `pytest.skip("FLY_DATA_ROOT is not set: tests that read downloaded fly data are skipped")`
  when unset.

- [ ] **Step 1: Add the group.** Run `uv add --group fly h5py scipy`, then change the CI sync
  line to `uv sync --frozen --group viz --group fly`. Add a comment above the group in
  `pyproject.toml`: h5py reads HDF5 and MATLAB v7.3 files, scipy reads MATLAB v5 files; both are
  needed by `mosquito_cfd.fly`; installed in CI so its tests are not skipped.
- [ ] **Step 2: Write the failing tests** in `tests/test_fly_paths.py`:

```python
def test_data_root_unset_is_none(monkeypatch):
    monkeypatch.delenv("FLY_DATA_ROOT", raising=False)
    assert paths.data_root() is None

def test_source_dir_unset_names_the_variable(monkeypatch):
    monkeypatch.delenv("FLY_DATA_ROOT", raising=False)
    with pytest.raises(RuntimeError, match="FLY_DATA_ROOT"):
        paths.source_dir("muijres_2014_s1")

def test_source_dir_joins_the_id(monkeypatch, tmp_path):
    monkeypatch.setenv("FLY_DATA_ROOT", str(tmp_path))
    assert paths.source_dir("muijres_2014_s1") == tmp_path / "muijres_2014_s1"

def test_data_root_inside_a_git_tree_is_refused(monkeypatch):
    repo = Path(__file__).resolve().parents[1]
    monkeypatch.setenv("FLY_DATA_ROOT", str(repo / "examples"))
    with pytest.raises(ValueError, match="inside a git"):
        paths.source_dir("x")

@pytest.mark.parametrize("bad", ["", "..", "a/b", "a\\b", "C:x"])
def test_source_id_must_be_a_plain_name(monkeypatch, tmp_path, bad):
    monkeypatch.setenv("FLY_DATA_ROOT", str(tmp_path))
    with pytest.raises(ValueError):
        paths.source_dir(bad)
```

- [ ] **Step 3:** Run `uv run pytest tests/test_fly_paths.py -v`. Expected: FAIL, module
  `mosquito_cfd.fly` not found.
- [ ] **Step 4: Implement** `paths.py` and the fixture. "Inside a git work tree" is decided by
  walking up from the resolved root looking for a `.git` entry (file or directory), with no
  subprocess. A source id must match `[a-z0-9_]+`.
- [ ] **Step 5:** Run the tests. Expected: PASS. Run `uv run ruff check src/mosquito_cfd/fly tests/test_fly_paths.py`.
- [ ] **Step 6: Commit** (`feat(fly): add fly dependency group and data-root resolution`).

---

### Task 2: Sources manifest

**Files:**
- Create: `src/mosquito_cfd/fly/sources.py`, `examples/fly_data/sources.json` (content `{"schema": 1, "sources": []}`)
- Modify: `.gitattributes` only if `git check-attr eol examples/fly_data/sources.json` does not report `lf`; then add `examples/fly_data/** text eol=lf`
- Test: `tests/test_fly_sources.py`

**Interfaces:**
- Produces:

```python
KINDS = frozenset({"dataset", "paper", "git"})
LICENCES_COMMITTABLE = frozenset({"CC0-1.0", "CC-BY-4.0", "MIT", "Apache-2.0", "BSD-3-Clause"})

@dataclass(frozen=True)
class SourceFile:
    name: str            # file name as downloaded, no directories
    bytes: int
    sha256: str          # 64 lowercase hex, computed from our download
    publisher_checksum: str   # e.g. "md5:abc..." as printed by the repository, or ""
    checksum_note: str   # required when publisher_checksum is ""
    url: str

@dataclass(frozen=True)
class Source:
    id: str              # [a-z0-9_]+
    kind: str            # one of KINDS
    citation: str
    doi: str             # "" allowed only for kind "git"
    licence: str         # SPDX id, or "none stated"
    landing_url: str
    retrieved: str       # ISO date
    files: tuple[SourceFile, ...]   # empty only for kind "git"
    commit: str          # 40 hex for kind "git", else ""
    note: str

MANIFEST_PATH: Path      # <repo>/examples/fly_data/sources.json
def load_sources(path: Path | None = None) -> dict[str, Source]
def verify_file(source: Source, name: str, root: Path) -> Path   # checks size then sha256; returns the path
def may_commit_content(source: Source) -> bool                   # licence in LICENCES_COMMITTABLE
```

- [ ] **Step 1: Write the failing tests.** Build manifests in `tmp_path` from a helper
  `_manifest(**overrides)` that returns one valid dataset source with one file.

```python
def test_valid_manifest_loads(tmp_path): ...            # returns {"demo": Source(...)} with files as a tuple
def test_committed_manifest_loads():                    # the real file parses, whatever it holds
    load_sources()

@pytest.mark.parametrize("field,value,match", [
    ("id", "Bad-Id", "id"),
    ("kind", "website", "kind"),
    ("doi", "", "doi"),                    # dataset without a doi
    ("retrieved", "last week", "retrieved"),
    ("licence", "", "licence"),
])
def test_bad_source_field_is_refused(tmp_path, field, value, match): ...   # ValueError

@pytest.mark.parametrize("field,value", [
    ("sha256", "ABC"), ("sha256", "g" * 64), ("bytes", -1), ("bytes", True),
    ("name", "a/b.mat"), ("name", "..\\x"), ("url", "ftp://x"),
])
def test_bad_file_field_is_refused(tmp_path, field, value): ...

def test_missing_publisher_checksum_needs_a_note(tmp_path): ...   # "" and "" -> ValueError
def test_git_source_needs_a_40_hex_commit_and_no_files(tmp_path): ...
def test_duplicate_ids_are_refused(tmp_path): ...
def test_unknown_keys_are_refused(tmp_path): ...                  # a typo'd key must not pass silently

def test_verify_file_accepts_matching_bytes(tmp_path): ...
def test_verify_file_reports_size_before_hash(tmp_path): ...      # ValueError mentions "bytes"
def test_verify_file_reports_hash_mismatch(tmp_path): ...         # ValueError mentions "sha256"
def test_verify_file_missing_names_the_path(tmp_path): ...        # FileNotFoundError

def test_may_commit_content():
    assert may_commit_content(src(licence="CC0-1.0"))
    assert not may_commit_content(src(licence="GPL-3.0-or-later"))
    assert not may_commit_content(src(licence="none stated"))
```

- [ ] **Step 2:** Run `uv run pytest tests/test_fly_sources.py -v`. Expected: FAIL (no module).
- [ ] **Step 3: Implement** `sources.py`. Read the JSON through
  `mosquito_cfd._json_loader` if its reader fits (it rejects duplicate keys and non-finite
  numbers); otherwise `json.loads` with an `object_pairs_hook` that rejects duplicate keys.
  `verify_file` hashes in 1 MiB chunks.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5: Mutation.** In `verify_file`, replace the hash comparison with `True`; confirm
  `test_verify_file_reports_hash_mismatch` fails; restore.
- [ ] **Step 6: Commit** (`feat(fly): add data sources manifest with checksum verification`).

---

### Task 3: File identification and safe extraction

**Files:**
- Create: `src/mosquito_cfd/fly/identify.py`
- Test: `tests/test_fly_identify.py`

**Interfaces:**
- Produces:

```python
FILE_KINDS = ("hdf5", "mat5", "mat73", "zip", "npy", "npz", "pickle", "pdf", "text", "unknown")
def identify(path: Path) -> str
MAX_EXTRACT_BYTES = 20 * 1024**3
def safe_extract(zip_path: Path, dest: Path) -> list[Path]   # dest must not exist or be empty; returns extracted files, sorted
class UnsafeArchive(ValueError): ...
```

Identification rules, by leading bytes only (the extension is never read):

| Kind | Rule |
|---|---|
| `hdf5` | bytes 0–7 are `\x89HDF\r\n\x1a\n` |
| `mat73` | bytes 0–5 are `MATLAB` and bytes 512–519 are the HDF5 signature |
| `mat5` | bytes 0–18 are `MATLAB 5.0 MAT-file` and not `mat73` |
| `npz` | zip whose every member name ends `.npy` |
| `zip` | bytes 0–3 are `PK\x03\x04` (or `PK\x05\x06` for an empty archive) and not `npz` |
| `npy` | bytes 0–5 are `\x93NUMPY` |
| `pickle` | byte 0 is `\x80` and byte 1 is in 2..5 |
| `pdf` | bytes 0–4 are `%PDF-` |
| `text` | first 4096 bytes decode as UTF-8 and contain no NUL |
| `unknown` | anything else, including an empty file |

- [ ] **Step 1: Write the failing tests.**

```python
def test_identifies_each_kind(tmp_path): ...
    # write real files: h5py.File -> "hdf5"; scipy.io.savemat -> "mat5";
    # a 512-byte b"MATLAB 7.3 MAT-file" padded header + an h5py file body -> "mat73";
    # zipfile with a .txt -> "zip"; np.save -> "npy"; np.savez -> "npz";
    # pickle.dumps(protocol 2..5) -> "pickle"; b"%PDF-1.7" -> "pdf"; "a,b\n1,2\n" -> "text";
    # b"" and os.urandom-like fixed bytes b"\x00\x01\x02" -> "unknown"

def test_extension_is_ignored(tmp_path):
    p = tmp_path / "looks_like.mat"; write an h5py file there
    assert identify(p) == "hdf5"

def test_safe_extract_returns_sorted_files(tmp_path): ...

@pytest.mark.parametrize("member", ["../evil.txt", "/abs.txt", "C:/x.txt", "a/../../b.txt", "a\\..\\..\\b.txt"])
def test_unsafe_member_refuses_whole_archive(tmp_path, member):
    # archive holds one good member and the bad one
    with pytest.raises(UnsafeArchive): safe_extract(z, dest)
    assert not dest.exists() or not any(dest.iterdir())

def test_symlink_member_is_refused(tmp_path): ...       # external_attr with S_IFLNK
def test_declared_size_over_cap_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(identify_module, "MAX_EXTRACT_BYTES", 10)
    ...
def test_non_empty_destination_is_refused(tmp_path): ...
def test_duplicate_member_names_are_refused(tmp_path): ...   # case-insensitive, for Windows
```

- [ ] **Step 2:** Run `uv run pytest tests/test_fly_identify.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** `safe_extract` checks every member before writing any, extracts into
  a temporary sibling directory and renames it to `dest` at the end, so a failure leaves nothing.
  It does not recurse into nested archives.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5: Mutation.** Remove the `..` check; confirm the parametrised test fails; restore.
- [ ] **Step 6: Commit** (`feat(fly): identify files by content and extract archives safely`).

---

### Task 4: Describers

**Files:**
- Create: `src/mosquito_cfd/fly/describe.py`
- Test: `tests/test_fly_describe.py`

**Interfaces:**
- Consumes: `identify.identify`.
- Produces: `describe_file(path: Path) -> dict` returning
  `{"kind": <str>, "nodes": [<node>, ...]}` with `nodes` sorted by `path`. A node is:

```python
{
  "path": "/group/dataset",      # HDF5 path; for MATLAB v5: "/var/field/subfield"
  "node": "dataset" | "group" | "struct" | "cell" | "link" | "opaque" | "text",
  "shape": [1200, 3],            # datasets, structs and cells only
  "dtype": "float64",            # datasets only; numpy dtype name
  "attrs": {"units": "mm"},      # string and scalar attributes only, values as strings; omitted if none
  "stats": {"min": "-1.25", "max": "3.5", "nan": 0, "inf": 0},   # real numeric datasets only
  "link": "external:other.h5:/x" # links only
}
```

Rules the tests pin:

- Numbers in `stats` are strings formatted `format(x, ".9g")`; `nan` and `inf` counts are ints.
  `min` and `max` ignore non-finite values and are `"none"` when no finite value exists.
- Stats are computed in chunks of at most 2**22 elements, so a multi-gigabyte dataset is not
  loaded whole.
- HDF5 soft and external links are recorded with `node: "link"` and never dereferenced
  (`group.get(name, getlink=True)`).
- MATLAB v7.3 files are described as HDF5. The `#refs#` group is not listed; a dataset of object
  references is recorded as `node: "cell"` with its shape, and its first element is described at
  `path + "{0}"`. References are followed at most 8 levels deep; deeper is recorded as
  `node: "opaque"`.
- MATLAB v5 files are read with `scipy.io.loadmat(struct_as_record=True, squeeze_me=False)`.
  A struct array is `node: "struct"` with its shape, and the fields of its first element are
  described beneath it. A cell array is `node: "cell"`, first element at `path + "{0}"`.
  Function handles and MATLAB objects are `node: "opaque"`. Variables beginning `__` are skipped.
- `npy`: opened with `np.load(mmap_mode="r", allow_pickle=False)`; an object-dtype file is
  recorded as one `node: "opaque"` at path `/` and not loaded.
- `text`: one `node: "text"` at `/` with `attrs` holding `lines` and `first_line` (first 200
  characters).
- `pickle`, `npz`, `pdf`, `zip`, `unknown`: `{"kind": kind, "nodes": []}`. Not opened.

- [ ] **Step 1: Write the failing tests** (each builds its file in `tmp_path`):

```python
def test_hdf5_dataset_shape_dtype_attrs_stats(tmp_path):
    # /g/x = float64 [[1, 2], [3, nan]], attrs units="mm", scale=2.5
    n = node(describe_file(p), "/g/x")
    assert n == {"path": "/g/x", "node": "dataset", "shape": [2, 2], "dtype": "float64",
                 "attrs": {"scale": "2.5", "units": "mm"},
                 "stats": {"min": "1", "max": "3", "nan": 1, "inf": 0}}

def test_hdf5_group_is_listed(tmp_path): ...                 # {"path": "/g", "node": "group"}
def test_hdf5_all_nan_gives_none(tmp_path): ...              # min == max == "none"
def test_hdf5_empty_dataset(tmp_path): ...                   # shape [0], stats min "none"
def test_hdf5_string_and_integer_datasets_have_no_float_surprises(tmp_path): ...
    # int32 -> stats present, min "1"; variable-length string -> no "stats" key
def test_hdf5_external_link_is_recorded_not_followed(tmp_path):
    # target file deliberately does not exist; describe_file must not raise
    assert node(d, "/ext") == {"path": "/ext", "node": "link", "link": "external:missing.h5:/x"}
def test_hdf5_soft_link_is_recorded_not_followed(tmp_path): ...   # "soft:/g/x"
def test_stats_are_chunked(tmp_path, monkeypatch):
    monkeypatch.setattr(describe_module, "CHUNK_ELEMENTS", 3)     # 10-element dataset, same answer
def test_nodes_are_sorted_by_path(tmp_path): ...
def test_unicode_names_survive(tmp_path): ...                # a dataset named "φ"

def test_mat5_numeric_variable(tmp_path): ...                # savemat({"a": arange(6.).reshape(2,3)}) -> shape [2,3]
def test_mat5_struct_fields(tmp_path): ...                   # {"s": {"force": ..., "t": ...}} -> "/s" struct, "/s/force", "/s/t"
def test_mat5_cell_first_element(tmp_path): ...              # object array -> "/c" cell shape, "/c{0}" dataset
def test_mat5_dunder_variables_are_skipped(tmp_path): ...

def test_mat73_is_described_and_refs_are_hidden(tmp_path): ...
    # build with h5py: 512-byte MATLAB header, dataset "/c" of object refs into "/#refs#/a"
    # -> "/c" is cell, "/c{0}" is the referenced dataset, no path starts with "/#refs#"
def test_mat73_reference_cycle_terminates(tmp_path): ...     # a ref dataset that refers to itself -> ends in "opaque"

def test_npy_numeric(tmp_path): ...
def test_npy_object_dtype_is_not_loaded(tmp_path): ...       # nodes == [{"path": "/", "node": "opaque"}]
def test_pickle_is_not_opened(tmp_path):
    # the pickle's __reduce__ would create a marker file if loaded
    assert describe_file(p) == {"kind": "pickle", "nodes": []}
    assert not marker.exists()
def test_text_file(tmp_path): ...
```

- [ ] **Step 2:** Run `uv run pytest tests/test_fly_describe.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `describe.py` with module constants `CHUNK_ELEMENTS = 2**22` and
  `MAX_REF_DEPTH = 8`. Import h5py and scipy inside the functions that need them, raising an
  `ImportError` that names `uv sync --group fly` when absent.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5: Mutation.** Make the external-link branch dereference the link; confirm
  `test_hdf5_external_link_is_recorded_not_followed` fails; restore.
- [ ] **Step 6: Commit** (`feat(fly): describe HDF5, MATLAB, npy and text files as node trees`).

---

### Task 5: Inventory build, query and CLI

**Files:**
- Create: `src/mosquito_cfd/fly/inventory.py`
- Test: `tests/test_fly_inventory.py`

**Interfaces:**
- Consumes: `sources.Source`, `sources.verify_file`, `identify.identify`,
  `identify.safe_extract`, `describe.describe_file`.
- Produces:

```python
SCHEMA = 1
TOOL = "mosquito_cfd.fly.inventory/1"
INVENTORY_DIR: Path                      # <repo>/examples/fly_data/inventory
def structure_signature(nodes: list[dict]) -> str
    # sha256 hex over the sorted lines "path|node|dtype|ndim"; shapes and stats excluded,
    # so files that differ only in length share a signature
def build_inventory(source: Source, source_dir: Path, scratch: Path) -> dict
def dumps(inventory: dict) -> str        # json, sort_keys, indent=1, ensure_ascii=False, trailing "\n"
def write_inventory(inventory: dict, directory: Path | None = None) -> Path
def load_inventory(source_id: str, directory: Path | None = None) -> dict
def has_field(inventory: dict, file: str, path: str, member: str | None = None) -> bool
def main(argv: list[str] | None = None) -> int   # python -m mosquito_cfd.fly.inventory <source_id> [...] | --all
```

Inventory shape:

```json
{"schema": 1, "tool": "mosquito_cfd.fly.inventory/1", "source_id": "demo",
 "files": [
  {"name": "data.zip", "bytes": 123, "sha256": "…", "kind": "zip",
   "members": [{"path": "runs/a.mat", "bytes": 45, "kind": "mat5",
                "structure": "…", "nodes": [ … ]}]},
  {"name": "main.h5", "bytes": 67, "sha256": "…", "kind": "hdf5",
   "structure": "…", "nodes": [ … ]}
 ]}
```

`build_inventory` verifies each file against the manifest before reading it, extracts each zip
into a new directory under `scratch` (never beside the data), and describes each member. Member
paths are POSIX and relative to the archive root. `files` and `members` are sorted by name. The
CLI reads `FLY_DATA_ROOT`, uses a `tempfile.TemporaryDirectory` for scratch, and writes to
`INVENTORY_DIR`. A source of kind `git` or `paper` gets an inventory whose files carry name,
bytes, sha256 and kind only.

- [ ] **Step 1: Write the failing tests.** A helper builds a source directory in `tmp_path` with
  one HDF5 file and one zip of two MATLAB v5 files, plus the matching `Source`.

```python
def test_inventory_lists_files_and_members(tmp_path): ...
def test_inventory_is_byte_identical_on_rerun(tmp_path):
    assert dumps(build_inventory(s, d, tmp_path / "s1")) == dumps(build_inventory(s, d, tmp_path / "s2"))
def test_dumps_is_lf_sorted_and_ends_with_newline(tmp_path):
    text = dumps(inv); assert "\r" not in text and text.endswith("\n")
    assert json.loads(text) == inv
def test_member_paths_are_posix(tmp_path): ...               # no backslash in any member path
def test_no_absolute_path_or_data_root_leaks_into_the_inventory(tmp_path):
    assert str(tmp_path) not in dumps(inv) and tmp_path.name not in dumps(inv)
def test_same_structure_different_length_share_a_signature(tmp_path): ...
def test_different_dtype_changes_the_signature(tmp_path): ...
def test_file_not_matching_the_manifest_is_refused(tmp_path): ...     # ValueError, nothing described
def test_file_on_disk_but_not_in_manifest_is_refused(tmp_path): ...   # a stray file fails the build
def test_extraction_goes_to_scratch_not_the_source_dir(tmp_path):
    before = sorted(p.name for p in d.iterdir()); build_inventory(s, d, scratch)
    assert sorted(p.name for p in d.iterdir()) == before

def test_has_field_top_level_file(tmp_path):
    assert has_field(inv, "main.h5", "/g/x")
    assert not has_field(inv, "main.h5", "/g/missing")
def test_has_field_archive_member(tmp_path):
    assert has_field(inv, "data.zip", "/a", member="runs/a.mat")
    assert not has_field(inv, "data.zip", "/a")               # member is required for a zip
def test_write_then_load_round_trips(tmp_path): ...
def test_cli_without_data_root_exits_nonzero_and_names_the_variable(monkeypatch, capsys): ...

def test_committed_inventories_match_their_files(fly_data_root, tmp_path):
    # for every committed examples/fly_data/inventory/*.json whose source directory exists:
    # rebuilding from the files gives exactly the committed text. Skips visibly without data.
```

- [ ] **Step 2:** Run `uv run pytest tests/test_fly_inventory.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `inventory.py`.
- [ ] **Step 4:** Run the tests. Expected: PASS (the last one skips with the stated reason).
- [ ] **Step 5: Mutation.** Drop `sort_keys`; confirm a determinism test fails; restore.
- [ ] **Step 6: Commit** (`feat(fly): build deterministic data inventories from verified files`).

---

### Task 6: Registry of sourced values

**Files:**
- Create: `src/mosquito_cfd/fly/registry.py`
- Test: `tests/test_fly_registry.py`

**Interfaces:**
- Consumes: `sources.load_sources` (source ids).
- Produces:

```python
SPECIES = frozenset({"D. hydei", "D. melanogaster", "robot", "model", "not applicable"})
CONDITIONS = frozenset({"hovering", "steady free flight", "manoeuvre", "tethered flight",
                        "robot experiment", "simulation setting", "dataset description",
                        "morphology", "assumption"})
KINDS = frozenset({"primary", "secondary"})

@dataclass(frozen=True)
class FlyValue:
    name: str
    value: float | None        # None when no source prints it; note then says why
    unit: str                  # the unit the source prints; "" for a count or a pure number
    source_id: str             # an id in examples/fly_data/sources.json
    locator: str               # page, table, figure, equation, or file:line / file:field
    species: str
    condition: str
    kind: str                  # "secondary" when read from a paper quoting another
    quote: str                 # verbatim text or code containing the number, at most 240 chars
    second_read: str           # what the second reader reported at this locator, as text
    sd: float | None = None
    n: int | None = None
    note: str = ""

SOURCED: dict[str, FlyValue]
def value(name: str) -> float     # raises KeyError for an unknown name, ValueError when value is None
```

Validation in `__post_init__` (all raise `ValueError`): species, condition and kind in their
sets; non-empty locator; value finite or None; when value is None, non-empty note; when value is
not None, non-empty quote and non-empty second_read; `kind == "secondary"` needs a note naming
the primary source; sd finite and ≥ 0; n a positive integer (not bool).

`SOURCED` starts empty in this task; Task 10 fills it.

- [ ] **Step 1: Write the failing tests.**

```python
def _v(**kw): return FlyValue(**{**GOOD, **kw})   # GOOD: a complete valid entry

@pytest.mark.parametrize("kw", [
    {"species": "fly"}, {"condition": "flying"}, {"kind": "tertiary"}, {"locator": ""},
    {"value": float("nan")}, {"value": float("inf")}, {"value": None, "note": ""},
    {"quote": ""}, {"second_read": ""}, {"kind": "secondary", "note": ""},
    {"sd": -1.0}, {"n": 0}, {"n": True},
])
def test_invalid_entry_is_refused(kw):
    with pytest.raises(ValueError): _v(**kw)

def test_unknown_value_with_note_is_allowed():
    _v(value=None, note="not printed in the paper", quote="", second_read="")

def test_every_source_id_is_in_the_manifest():
    known = set(load_sources())
    assert {e.source_id for e in SOURCED.values()} <= known

def test_registry_keys_equal_entry_names():
    assert all(k == e.name for k, e in SOURCED.items())

def test_second_read_agrees_with_value():
    # parse the first number in second_read (float(), accepting "1.0e-4" and "0.25");
    # it must equal value exactly as a float
    for e in SOURCED.values():
        if e.value is not None:
            assert first_number(e.second_read) == e.value, e.name

def test_quote_contains_the_value_as_printed():
    # the quote must contain a number that parses to the value
    for e in SOURCED.values():
        if e.value is not None:
            assert e.value in numbers_in(e.quote), e.name

def test_value_lookup_errors():
    with pytest.raises(KeyError): value("no_such_name")
```

The helpers `first_number` and `numbers_in` live in the test file and are themselves tested:
`numbers_in("0.05 ms and 218 Hz") == [0.05, 218.0]`, `numbers_in("[1.0, 0.5, 1.5]") ==
[1.0, 0.5, 1.5]`, `numbers_in("8e-06") == [8e-06]`, `numbers_in("7,500 fps") == [7500.0]`,
`numbers_in("−981") == [-981.0]` (Unicode minus), `numbers_in("no digits") == []`.

- [ ] **Step 2:** Run `uv run pytest tests/test_fly_registry.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `registry.py`.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5: Mutation.** Add a temporary entry whose `second_read` is `"0.26"` and value
  `0.25`; confirm `test_second_read_agrees_with_value` fails; remove it.
- [ ] **Step 6: Commit** (`feat(fly): add registry of sourced fly values with second-read check`).

---

### Task 7: Generated pages

**Files:**
- Create: `tests/_fly_blocks.py`, `docs/fly/data-inventory.md`, `docs/fly/sourced-values.md`,
  `examples/fly_data/findings.json` (content `{"schema": 1, "findings": []}`)
- Test: `tests/test_fly_blocks.py`

**Interfaces:**
- Consumes: `sources.load_sources`, `inventory.load_inventory`, `inventory.INVENTORY_DIR`,
  `registry.SOURCED`.
- Produces: in `tests/_fly_blocks.py`, the same surface as `tests/_flight_scale_blocks.py`:
  `BLOCKS`, `begin(name)`, `end(name)`, `extract(text, name)`, `render(name)`, `mismatched()`,
  `check()`, `rewrite()`, runnable as `uv run python tests/_fly_blocks.py`. Markers read
  `<!-- fly:<name> begin (generated by tests/_fly_blocks.py) -->` and `<!-- fly:<name> end -->`.

```python
BLOCKS = {
    "sources": "inventory-page",     # one table row per source: id, citation, DOI, licence, files, total bytes, retrieved
    "inventory": "inventory-page",   # per source, per file: kind; nodes as a table of path, node, dtype, shape, units
    "findings": "inventory-page",    # one row per finding: question, status, answer, evidence
    "values": "values-page",         # one row per registry entry: name, value with unit, species, condition, source, locator, kind
}
```

Rendering rules the tests pin:

- In the `inventory` block, archive members that share a `structure` signature are rendered once,
  headed "N files with this structure" followed by the first and last member path, and each
  shape is shown as a range per axis when it varies (`[1180–1320, 3]`).
- The `units` column shows the `units` attribute if the node has one, else is empty. It is never
  inferred.
- Values render with `repr(float)` trimmed of a trailing `.0`, followed by the unit as printed.
- An empty registry, manifest or findings list renders the single line `_None yet._`.

- [ ] **Step 1: Write the pages' fixed prose** with the four empty blocks. The inventory page
  opens by stating that every table on it is generated from files identified by SHA-256 in
  `examples/fly_data/sources.json`, and that a field not listed there may not be relied on by a
  later proposal. The values page opens by stating the rules from the design ("Every number has
  one home and a locator").
- [ ] **Step 2: Write the failing tests.**

```python
def test_committed_blocks_equal_their_rendering():
    blocks.check()

def test_every_block_has_exactly_one_marker_pair(): ...
def test_empty_inputs_render_none_yet(monkeypatch): ...

def test_shared_structure_members_are_grouped():
    # inventory dict with 3 members sharing a signature, shapes [10,3], [12,3], [11,3]
    out = blocks.render_inventory(inv)
    assert "3 files with this structure" in out and "[10–12, 3]" in out

def test_units_are_shown_only_when_stated():
    # node with attrs {"units": "mm"} shows mm; node without shows an empty cell

def test_every_registry_entry_reaches_the_values_block(monkeypatch):
    # with a two-entry registry, both names and both locators appear in render("values")

def test_changing_a_registry_value_changes_the_block(monkeypatch): ...
def test_rewrite_leaves_all_files_untouched_when_one_marker_is_bad(tmp_path): ...

def test_no_other_doc_restates_a_registry_value_with_its_unit():
    # for each entry with a unit: the string "<value> <unit>" must not appear in any
    # docs/**/*.md or openspec/changes/add-fly-*/**/*.md outside the generated blocks,
    # except in files listed in ALLOWED_RESTATEMENT (initially: the design doc, until Task 11)
```

- [ ] **Step 3:** Run `uv run pytest tests/test_fly_blocks.py -v`. Expected: FAIL.
- [ ] **Step 4: Implement** `tests/_fly_blocks.py`; run `uv run python tests/_fly_blocks.py`.
- [ ] **Step 5:** Run the tests. Expected: PASS. Then run the whole suite,
  `uv run pytest -q -m "not gpu"`. Expected: PASS. A tree-scanning guard that fires on a new
  file is a finding: fix the new file, never the guard, and compare with the Task 0 list.
- [ ] **Step 6: Mutation.** Hand-edit one character inside a committed block; confirm
  `test_committed_blocks_equal_their_rendering` fails; restore.
- [ ] **Step 7: Commit** (`feat(fly): render fly data and value pages from committed inputs`).

---

### Task 8: Download and fill the manifest

No product code. This task spends bandwidth and disk (about 6 GB known, more unknown), so its
first step is a check.

**Files:**
- Modify: `examples/fly_data/sources.json`

Sources to enter. DOIs below come from the design and are themselves unverified: open each
landing page and enter what it shows.

| Source id | Kind | What | Where |
|---|---|---|---|
| `muijres_2014_s1` | dataset | Database S1 (`1248955s1.zip`) | CaltechAUTHORS record for doi:10.1126/science.1248955 |
| `muijres_2014_paper` | paper | Main text and supplementary materials PDF | same record, or the journal |
| `melis_2024_caltechdata` | dataset | All files of the deposit | doi:10.22002/aypcy-ck464 |
| `melis_2024_paper` | paper | Nature paper and its supplementary information PDF | doi:10.1038/s41586-024-07293-4 |
| `flybody_2025_figshare` | dataset | Flight imitation data | doi:10.25378/janelia.25309105 |
| `vaxenburg_2025_paper` | paper | Nature paper and supplementary PDF | doi:10.1038/s41586-025-09029-4 |
| `flybody_code` | git | `TuragaLab/flybody` | clone shallow to `c:\repos\flybody`, record the commit |
| `vnl_playground_model` | git | `talmolab/vnl-playground` | already at `c:\repos\vnl-playground`, commit `c154805…` (record all 40 hex) |
| `melis_2024_code` | git | `FlyRanch/mscode-melis-siwanowicz-dickinson` | clone shallow to `c:\repos\`, record the commit |
| `van_veen_2019` | dataset | Fruit fly wing CFD (stage 3 fallback) | figshare collection doi:10.6084/m9.figshare.c.4526372 |
| `whitehead_2022` | dataset | Candidate for paired wing and body kinematics | doi:10.7298/6jdx-1j29 |
| `maya_2023` | dataset | Candidate for paired wing and body kinematics | the paper's supplement |

- [ ] **Step 1:** Confirm the share is mounted (`Test-Path Z:\users\eberrigan`) and check its
  free space (`Get-PSDrive Z`). If it is not mounted, stop and tell the user; do not fall back
  to a local directory silently. Open each landing page and list its files with sizes. **If the total
  exceeds 30 GB, or any single file exceeds 10 GB, stop and report the sizes to the user before
  downloading anything.** If a source needs a login, a request form or payment, do not work
  around it: leave that source out of the manifest, list it in Task 11's handover as not
  obtained with the reason, and continue with the others.
- [ ] **Step 2:** Set `FLY_DATA_ROOT` for the session. For each source, create its empty
  directory and download each file with `curl -L --fail -o <name> <url>`. Do not open, extract
  or run anything yet.
- [ ] **Step 3:** For each file, compute SHA-256 and size (`Get-FileHash -Algorithm SHA256`).
  Compare the checksum the repository publishes (CaltechDATA, figshare and eCommons print MD5)
  with `Get-FileHash -Algorithm MD5`. A mismatch means delete and re-download once; a second
  mismatch stops the task. Where a repository publishes no checksum, say so in `checksum_note`.
- [ ] **Step 4:** Fill `examples/fly_data/sources.json`: licence exactly as the landing page
  states it (SPDX id where one applies, else `none stated`), `retrieved` as today's date.
- [ ] **Step 5:** Run `uv run pytest tests/test_fly_sources.py -v` and, for every dataset and
  paper source, `verify_file` through a one-line
  `uv run python -I -c "..."` loop from the repository root. Expected: PASS, no mismatch.
- [ ] **Step 6:** Run `uv run python tests/_fly_blocks.py` to refresh the `sources` block, then
  `uv run pytest tests/test_fly_blocks.py -v`. Expected: PASS.
- [ ] **Step 7: Commit** (`data(fly): record fly data sources with checksums and licences`).

---

### Task 9: Generate and commit the inventories

**Files:**
- Create: `examples/fly_data/inventory/<source_id>.json` for every source in the manifest
- Modify: `docs/fly/data-inventory.md` (generated block only)

- [ ] **Step 1:** From the repository root run
  `uv run python -I -m mosquito_cfd.fly.inventory --all`. Expected: one JSON per source, exit 0.
  A file the describers cannot read is a finding, not something to skip: if `describe_file`
  raises on a real file, add a failing test to `tests/test_fly_describe.py` that reproduces the
  construct with a synthetic file, fix the describer, and re-run.
- [ ] **Step 2:** Run it a second time into a scratch directory and compare with
  `git diff --no-index`. Expected: no difference.
- [ ] **Step 3:** Run `uv run pytest tests/test_fly_inventory.py -v` with `FLY_DATA_ROOT` set.
  Expected: PASS with `test_committed_inventories_match_their_files` **run, not skipped**.
- [ ] **Step 4:** Check sizes with `ls -l examples/fly_data/inventory`. If any inventory exceeds
  2 MB, stop and report: the grouping of same-structure members needs to move from the page into
  the JSON, and that is a change to Task 5's schema for the user to see.
- [ ] **Step 5:** Search the inventories for anything that must not be committed:
  `grep -n -i -E "c:|users|home/" examples/fly_data/inventory/*.json`. Expected: no local path.
- [ ] **Step 6:** `uv run python tests/_fly_blocks.py`, then
  `uv run pytest -q -m "not gpu"`. Expected: PASS.
- [ ] **Step 7: Commit** (`data(fly): add generated inventories of the fly datasets`).

---

### Task 10: Enter and second-read the sourced values

**Files:**
- Modify: `src/mosquito_cfd/fly/registry.py` (`SOURCED` entries), `docs/fly/sourced-values.md`
  (generated block only)

Entries to make. The "design says" column is the claim to check, read once on 2026-12-08 with no
locator. Enter what the source prints, in the source's unit. If the source prints something else,
enter that and list the difference for Task 11. If the source does not print it, enter
`value=None` with a note.

| Name | Design says | Look in |
|---|---|---|
| `flybody_fluidcoef_blunt_drag`, `_slender_drag`, `_angular_drag`, `_kutta_lift`, `_magnus_lift` | 1.0, 0.5, 1.5, 1.7, 1.0 | `flybody_code`, `flybody/tasks/base.py`; confirm the order against MuJoCo's documentation of `fluidcoef` |
| `flybody_wingbeat_frequency` | 218 Hz | `vaxenburg_2025_paper`, and the constant in `flybody_code` |
| `flybody_physics_timestep` | 0.05 ms | paper Methods, and the code |
| `flybody_control_timestep` | 0.2 ms | paper Methods, and the code |
| `flybody_flight_clips_total`, `_train`, `_test` | 272, 216, 56 | paper Methods; compare with the count in the `flybody_2025_figshare` inventory |
| `flybody_flight_median_position_error` | 0.25 mm | paper Results or figure |
| `flybody_flight_median_orientation_error` | under 5° | paper Results or figure; if printed as a bound, enter the bound and say so in the note |
| `flybody_body_mass` | 0.983 mg | paper Methods or supplement |
| `muijres_2014_frame_rate` | 7,500 fps | `muijres_2014_paper` |
| `muijres_2014_robot_wing_length`, `_robot_frequency`, `_robot_fluid_viscosity` | not in the design | `muijres_2014_paper` supplement |
| `melis_wingbeat_count` | 72,219 | `melis_2024_paper` |
| `melis_legendre_coefficients_per_wingbeat` | 80 | paper Methods; compare with the inventory's array shape |
| `melis_robot_run_count` | 84 | compare paper with the member count in the inventory |
| `melis_robot_wing_length_supplement`, `_code` | 310 mm, 250.0 | supplement; `melis_2024_code` |
| `melis_robot_reference_frequency_supplement`, `_code` | 200 Hz, 180.0 | supplement; code |
| `melis_robot_oil_viscosity_supplement`, `_code` | 15.7 cSt, 15.5 | supplement; code |
| `vnl_fly_timestep`, `_gravity`, `_air_density`, `_air_viscosity`, `_wing_inertial_mass` | 0.0001, −981, 0.00128, 0.000185, 8e-06 | `vnl_playground_model`, `vnl_playground/tasks/fruitfly/xmls/fruitfly_fast.xml`, by line |
| `vnl_fly_imitation_sim_dt` | 0.0002 | `vnl_playground/tasks/fruitfly/imitation.py`, by line |
| `drosophila_body_inertia_xx`, `_yy`, `_zz` | not in the design | whichever primary source `vaxenburg_2025_paper` cites; `kind="secondary"` until that source is read |

Entries from code use `species="model"` (or `"robot"`), `condition="simulation setting"` (or
`"robot experiment"`), a locator of the form `path:line` at the manifest's commit, and the line
itself as the quote. The paired `_supplement` and `_code` entries are the design's rule that
disagreeing sources are both entered.

- [ ] **Step 1: First read.** For each row, open the source, find the value, and write the entry
  with its locator and verbatim quote. Leave `second_read` out, so the entry cannot be
  constructed yet; keep the drafts in a scratch file.
- [ ] **Step 2: Second read.** Dispatch one fresh subagent per source with only: the path to the
  source file under `FLY_DATA_ROOT` (or the repository path and commit), and a list of
  `(name, locator)` pairs. It is not given the values or the quotes. Its instruction: "For each
  locator, report the number printed there with its unit, exactly as printed, or say that no
  number is printed there." Record each answer as that entry's `second_read`.
- [ ] **Step 3:** Where a second read disagrees with the first, open the source again at the
  locator. Do not pick one. Either the locator was imprecise (fix it and repeat the second read
  for that entry) or the first read was wrong (correct the value and repeat the second read).
- [ ] **Step 4:** Add the entries to `SOURCED`. Run `uv run pytest tests/test_fly_registry.py -v`.
  Expected: PASS.
- [ ] **Step 5:** `uv run python tests/_fly_blocks.py`; `uv run pytest -q -m "not gpu"`.
  Expected: PASS. `test_no_other_doc_restates_a_registry_value_with_its_unit` passes only
  because the design doc is still on its allowlist; Task 11 removes it.
- [ ] **Step 6: Commit** (`data(fly): enter sourced fly values with locators and second reads`).

---

### Task 11: Findings, design corrections and handover

**Files:**
- Modify: `examples/fly_data/findings.json`, `docs/fly/data-inventory.md` (generated block),
  the design doc, `tests/_fly_blocks.py` (empty `ALLOWED_RESTATEMENT`),
  `openspec/changes/add-fly-data-inventory/tasks.md`
- Test: `tests/test_fly_findings.py`

**Interfaces:**
- Consumes: `inventory.load_inventory`, `inventory.has_field`, `registry.SOURCED`.
- Produces: the findings file, one object per id:

```json
{"id": "muijres_s1_force_sets", "question": "…", "status": "confirmed",
 "answer": "…", "note": "",
 "evidence": [
   {"inventory": {"source_id": "muijres_2014_s1", "file": "1248955s1.zip",
                  "member": "…", "path": "/…"}},
   {"registry": "muijres_2014_frame_rate"}]}
```

`status` is `confirmed`, `refuted` or `unresolved`.

Required ids, each answering one item under the design's "Not yet confirmed" or "Gates":

| Id | Question |
|---|---|
| `flybody_clips_have_wing_angles` | Do the flybody flight clips hold wing angles, or body pose only? |
| `flybody_wingbeat_pattern_source` | Where does flybody's baseline wingbeat pattern come from, and is that data in hand? |
| `muijres_s1_body_and_wing_kinematics` | Does Database S1 hold body and both-wing kinematics for free flight, and for how many sequences? |
| `muijres_s1_force_sets` | How many wingbeat sets in Database S1 have robot forces and torques, and in what frame and unit? |
| `muijres_robot_wing_outline` | Is the robot wing outline in Database S1? |
| `melis_robot_scaling_disagreement` | Do the supplement and the code disagree on wing length, frequency and viscosity, and which do the data files carry? |
| `melis_robot_commanded_camber` | Do the robot runs record commanded camber per run, so the least-cambered runs can be picked? |
| `paired_wing_body_free_flight` | Does any source in hand pair wing and body kinematics for the same free-flight sequences? |
| `van_veen_2019_available` | Did the van Veen 2019 files download, and do they hold force traces? |
| `drosophila_body_inertia_source` | Is there a primary source for body inertia? |

- [ ] **Step 1: Write the failing tests.**

```python
REQUIRED = {...the ten ids above...}

def test_findings_cover_exactly_the_required_ids():
    assert {f["id"] for f in findings} == REQUIRED

def test_status_is_one_of_three(): ...
def test_resolved_findings_have_evidence():
    for f in findings:
        if f["status"] != "unresolved": assert f["evidence"], f["id"]
def test_unresolved_findings_say_why():
    for f in findings:
        if f["status"] == "unresolved": assert f["note"], f["id"]

def test_inventory_evidence_points_at_a_real_field():
    for f in findings:
        for e in f["evidence"]:
            if "inventory" in e:
                i = e["inventory"]
                assert has_field(load_inventory(i["source_id"]), i["file"], i["path"], i.get("member")), (f["id"], i)

def test_registry_evidence_points_at_a_real_entry():
    ...  assert e["registry"] in SOURCED

def test_evidence_has_exactly_one_kind(): ...     # "inventory" xor "registry"; unknown keys refused
```

- [ ] **Step 2:** Run `uv run pytest tests/test_fly_findings.py -v`. Expected: FAIL (ids
  missing).
- [ ] **Step 3:** Answer each question from the committed inventories and the registry, citing
  the fields. An answer that needs array contents the inventory does not show (for example "in
  what frame") is `unresolved`, with a note saying which loader in stage 0b will settle it. Do
  not open the data by hand to answer.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5: Mutation.** Change one evidence `path` by a character; confirm
  `test_inventory_evidence_points_at_a_real_field` fails; restore.
- [ ] **Step 6: Correct the design doc.**
  - Replace each paper value it quotes with a pointer to `docs/fly/sourced-values.md` by entry
    name, and delete the paragraph "This document's own numbers are not yet verified".
  - List, under a new heading "Corrections from stage 0", every value that differed from what
    the design said.
  - Move each resolved item out of "Not yet confirmed", pointing at its finding id.
  - Record the two differences named at the top of this plan (`FlyValue`; units as printed), and
    the split of stage 0 into 0a and 0b.
  - Empty `ALLOWED_RESTATEMENT` in `tests/_fly_blocks.py`.
- [ ] **Step 7:** `uv run python tests/_fly_blocks.py`; `uv run pytest -q -m "not gpu"`;
  `uv run ruff check .`; `uv run ruff format --check .`;
  `openspec validate add-fly-data-inventory --strict`. Expected: all pass.
- [ ] **Step 8:** Tick the change's `tasks.md`. Commit
  (`docs(fly): record stage 0a findings and correct the design from verified values`).
- [ ] **Step 9: Handover to the user.** Report, in this order:
  1. The stage 0 gate: does Database S1 hold usable robot forces (`muijres_s1_force_sets`), and
     does anything pair wing and body motion (`paired_wing_body_free_flight`)? If either is
     refuted, name the fallback the design gives and ask whether to take it.
  2. Every value that differed from the design.
  3. Every `unresolved` finding and every source that could not be downloaded.
  4. A proposed list of loaders for stage 0b, each naming the inventory fields it reads and the
     published figure or quantity that would confirm its conventions.

  Then ask whether to push and open the pull request, and run `/review-pr` once it is open.
  Update the memory file `fly-surrogate-in-the-loop.md` with the change id and its state.
