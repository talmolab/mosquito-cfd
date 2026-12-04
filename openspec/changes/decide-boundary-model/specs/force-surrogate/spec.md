## ADDED Requirements

### Requirement: Single-configuration pod run accepts optional solver arguments

`force_surrogate/run_one_config.py` SHALL accept an optional `--solver-args` string, empty by
default. It SHALL be split with `shlex.split`, and the tokens SHALL be appended to the `mpirun`
argv after the deck path and to the `run_metadata.json` `command` list. The Argo template
`force-surrogate-single-config` SHALL expose it as a `solver-args` input parameter of its
`run-config` template, with an empty default, so that workflows that omit it are unaffected.

With the default, the argv and the recorded metadata SHALL be identical to the runner's behaviour
before this change, so every existing corpus workflow behaves exactly as before.

#### Scenario: Default is unchanged

- **Given** the injected runner seam and no `--solver-args`
- **When** a config runs
- **Then** the argv is exactly `mpirun --allow-run-as-root -np 1 <binary> <deck>`, and the recorded
  `command` equals the pre-change value

#### Scenario: Overrides are passed and recorded

- **Given** `--solver-args "max_step=400 amrex.the_arena_init_size=34359738368"`
- **When** a config runs
- **Then** the argv ends with those two tokens after the deck path, and `command` records them

#### Scenario: The template passes the parameter

- **Given** the committed `force-surrogate-single-config` WorkflowTemplate
- **When** it is parsed
- **Then** the `run-config` template's `inputs.parameters` declare `solver-args` with an empty
  default, and pass it to `run_one_config`
