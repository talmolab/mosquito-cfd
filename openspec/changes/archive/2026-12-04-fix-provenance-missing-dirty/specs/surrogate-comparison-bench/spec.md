## ADDED Requirements

### Requirement: The bench's dirty rule stays stricter than the field corpus's

`surrogate_bench.runner._is_dirty` SHALL keep treating every `git` state other than an explicit
`dirty: False` as dirty, as "Bench artifacts, provenance and claim scope" already requires ("A tree
whose git state carries no dirty flag SHALL count as dirty"). That includes the baked-commit shape
`{commit, source: "docker-image-build-arg"}`, which the field corpus's `run_provenance` accepts (see
the `field-surrogate` capability). The bench judges its own checkout at launch, where git is
expected to work, so an unknown state is a failure to measure and `--allow-dirty` is the way
through. The field corpus judges a pod's finished record, where the image digest pins the code.
No artifact is judged by both rules.

#### Scenario: One baked-shape block, two verdicts

- **Given** `git = {"commit": <40 hex>, "source": "docker-image-build-arg"}`
- **When** `_is_dirty(git)` is called, and `run_provenance` is called on an otherwise valid record
  carrying that block
- **Then** `_is_dirty` returns `True` and `run_provenance` returns that commit

#### Scenario: The bench refuses a baked-shape state without --allow-dirty

- **Given** the bench's existing refusal test that runs the real bench entry point and asserts that
  nothing is written, with the git state replaced by that baked-shape block, and `allow_dirty`
  false
- **When** the bench is run
- **Then** it raises its existing "the working tree is dirty or its state is unknown" error and
  writes nothing to `--out-dir`
- **And** the same call with exactly `{"commit": <40 hex>, "dirty": False}` does not raise that
  error
