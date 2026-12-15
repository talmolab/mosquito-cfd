"""Text-assertion tests for the Argo sweep manifests (add-force-surrogate-argo-sweep).

These guard the *presence and co-location* of the load-bearing contract fields in the operator-
authored YAML, cluster-free and with no new dependency (no ``pyyaml`` → no ``uv.lock``/``uv sync
--frozen`` image-build coupling). Structural validity — indentation, schema, reparented keys — is
delegated to operator-side ``argo lint`` + a 1-config smoke submit (see ``cluster/argo/README.md``);
the GPU/root asserts here are **block-anchored** (the gpu line in the indented block immediately
following ``limits:``; ``runAsUser: 0`` under ``securityContext``) so a ``requests:``-vs-``limits:``
swap cannot pass, and the ``.venv`` interpreter is asserted as a **contiguous** command vector so
``uv run`` cannot sneak in.
"""

import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ARGO = REPO / "cluster" / "argo"
TEMPLATE = ARGO / "workflow-templates" / "force-surrogate-single-config.yaml"
WORKFLOW = ARGO / "workflows" / "force-surrogate-sweep.yaml"
SMOKE = ARGO / "workflows" / "force-surrogate-smoke.yaml"


def _read(path: Path) -> str:
    assert path.exists(), f"missing Argo manifest: {path.relative_to(REPO)}"
    return path.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Single-config WorkflowTemplate
# ---------------------------------------------------------------------------


def test_single_config_template_scheduling_identity():
    """Scenario: each config runs as root, preemptible, in the lab namespace, as default SA."""
    text = _read(TEMPLATE)
    assert "serviceAccountName: default" in text  # mandatory for workflowtaskresults
    assert "namespace: runai-talmo-lab" in text
    # Preemptibility (D2) is driven by priorityClassName, NOT the annotation: the Run:ai scheduler
    # treats priorityClass < 100 as preemptible. `interactive-preemptible` (75) is the lab's
    # established preemptible GPU class — the cluster smoke proved the annotation alone leaves the
    # pod non-preemptible (blocked at the non-preemptible quota).
    assert "priorityClassName: interactive-preemptible" in text
    assert (
        "runai/preemptible" not in text
    )  # the gapit/CPU prefixed key is not the mechanism


def test_single_config_template_retry_strategy():
    """Scenario: a dropped/preempted run is retried on a fresh pod."""
    text = _read(TEMPLATE)
    assert "retryStrategy:" in text
    assert re.search(r"retryStrategy:\s*\n(?:\s+\S.*\n)*?\s+limit:\s*5", text), (
        "retryStrategy must set limit: 5"
    )
    assert 'retryPolicy: "Always"' in text or "retryPolicy: Always" in text, (
        '"OnFailure" cannot retry a pod deleted by preemption (retryOnError=false); "Always" '
        "is the only value covering both application failure and pod deletion (issue #90)"
    )
    assert re.search(r"backoff:\s*\n(?:\s+\S.*\n)*?\s+maxDuration:\s*\"20h\"", text), (
        "backoff.maxDuration must accommodate limit+1=6 attempts at the measured worst-case "
        "per-attempt cost (2.86h) plus the cumulative backoff sequence (62m) -- ~18.2h, not "
        '"4h" (which permits only ~1.5 attempts at that cost; see issue #64)'
    )


def test_single_config_template_runs_venv_python_not_uv_run():
    """Scenario: the pod runs the synced venv interpreter directly (not `uv run`)."""
    text = _read(TEMPLATE)
    # contiguous command vector — a comment mentioning .venv can't satisfy this, and uv run can't sneak in
    assert re.search(
        r'"/opt/cfd/mosquito-cfd/\.venv/bin/python"\s*,\s*"-m"\s*,\s*'
        r'"mosquito_cfd\.force_surrogate\.run_one_config"',
        text,
    ), "command must be the contiguous .venv python -m run_one_config vector"
    assert "uv run" not in text


def test_single_config_template_gpu_is_a_limit():
    """Scenario: each config gets a dedicated full A40 (gpu under limits:, not requests:)."""
    text = _read(TEMPLATE)
    # block-anchored: the gpu line sits in the indented block immediately following `limits:`
    assert re.search(r"limits:\s*\n(?:\s+\S.*\n)*?\s+nvidia\.com/gpu:\s*1", text), (
        "nvidia.com/gpu: 1 must appear under a limits: block"
    )


def test_single_config_template_runs_as_root_not_privileged():
    """Scenario: runs as root for mpirun (runAsUser: 0 under securityContext), NOT privileged."""
    text = _read(TEMPLATE)
    assert re.search(r"securityContext:\s*\n(?:\s+\S.*\n)*?\s+runAsUser:\s*0", text), (
        "runAsUser: 0 must appear under securityContext"
    )
    assert "privileged: true" not in text  # least-privilege (D1)


def test_single_config_template_records_provenance():
    """The template threads orchestrator provenance (workflow uid / pod / node / retry) as CLI args."""
    text = _read(TEMPLATE)
    assert "--workflow-uid" in text and "{{workflow.uid}}" in text
    assert "--pod" in text and "{{pod.name}}" in text
    assert "--retry" in text and "{{retries}}" in text
    # node name is downward-API only → passed via k8s env substitution $(NODE_NAME), declared as env
    assert "--node" in text and "$(NODE_NAME)" in text
    assert (
        "fieldPath: spec.nodeName" in text
    )  # the NODE_NAME env is the node, not the pod


def test_single_config_template_threads_csv_name():
    """The force-CSV name escape hatch is a template parameter passed to the entrypoint."""
    text = _read(TEMPLATE)
    assert "--csv-name" in text and "{{inputs.parameters.csv-name}}" in text


def test_single_config_template_inputs_default_optional_params():
    """A templateRef caller may omit threshold/csv-name, so the template's INPUTS must default them.

    A WorkflowTemplate's ``arguments.parameters`` defaults do NOT apply to ``templateRef`` calls —
    only ``inputs.parameters`` defaults do. Omitting these defaults makes the smoke/sweep workflows
    fail ``argo lint`` ("inputs.parameters.threshold was not supplied"). This guards that regression
    cheaply; ``argo lint`` is the authoritative check (CI gap tracked in #17).
    """
    text = _read(TEMPLATE)
    # scope to the template's inputs block (between `- name: run-config` and `metadata:`), so the
    # top-level arguments.parameters defaults don't satisfy this by accident
    inputs_block = text.split("- name: run-config", 1)[1].split("metadata:", 1)[0]
    assert re.search(r"-\s*name:\s*threshold\s*\n\s*value:", inputs_block), (
        "threshold needs an inputs.parameters default (templateRef callers omit it)"
    )
    assert re.search(r"-\s*name:\s*csv-name\s*\n\s*value:", inputs_block), (
        "csv-name needs an inputs.parameters default (templateRef callers omit it)"
    )


def test_single_config_template_passes_solver_args():
    """Scenario: The template passes the parameter (decide-boundary-model, force-surrogate).

    ``solver-args`` is a ``run-config`` input with an empty default, so a caller that omits it
    (every corpus workflow) runs exactly as before. It reaches ``run_one_config`` through the
    ``MOSQUITO_CFD_SOLVER_ARGS`` environment variable, not the argv: an image built before
    ``--solver-args`` existed would reject an unknown flag, but ignores the variable.
    """
    text = _read(TEMPLATE)
    inputs_block = text.split("- name: run-config", 1)[1].split("metadata:", 1)[0]
    assert re.search(r'-\s*name:\s*solver-args\s*\n\s*value:\s*""', inputs_block), (
        "solver-args needs an empty inputs.parameters default"
    )
    top = text.split("templates:", 1)[0]
    assert re.search(r'-\s*name:\s*solver-args\b[^\n]*\n\s*value:\s*""', top), (
        "solver-args belongs in spec.arguments like the other optional inputs"
    )
    args_block = text.split("args:", 1)[1].split("volumeMounts:", 1)[0]
    assert "--solver-args" not in args_block, "old images reject an unknown flag"
    env_block = text.split("env:", 1)[1]
    assert re.search(
        r'-\s*name:\s*MOSQUITO_CFD_SOLVER_ARGS\s*\n\s*value:\s*"\{\{inputs\.parameters\.solver-args\}\}"',
        env_block,
    ), "solver-args must reach run_one_config through MOSQUITO_CFD_SOLVER_ARGS"


# ---------------------------------------------------------------------------
# Fan-out Workflow
# ---------------------------------------------------------------------------


def test_workflow_has_image_and_parallelism_and_deadline():
    """Scenario: concurrency and total runtime are bounded; image pinned at submit."""
    text = _read(WORKFLOW)
    assert re.search(r"-\s*name:\s*image", text), (
        "an `image` workflow parameter (pinned @sha256 at submit)"
    )
    assert re.search(r"\n\s*parallelism:\s*\d+", text), (
        "a spec-level parallelism cap (bounded concurrency)"
    )
    assert "activeDeadlineSeconds: 98280" in text  # 27.3h bound (issue #95)


def test_workflow_deadline_covers_autoscale_formula_and_two_retries():
    """The committed deadline is not below the submission script's own auto-scale formula, and
    additionally accommodates two preemption retries of the longest configuration -- both, not
    just the first: fixing #90 (retryPolicy: "Always") makes retries actually fire, and a
    deadline sized only for the auto-scale formula would re-trigger the original #95 kill the
    moment a retry happens."""
    import math

    text = _read(WORKFLOW)
    match = re.search(r"activeDeadlineSeconds:\s*(\d+)", text)
    assert match, "no activeDeadlineSeconds found"
    committed = int(match.group(1))

    n_configs, parallelism = 27, 3
    per_config_hours, retry_margin_hours = (
        2.4,
        4,
    )  # submit_workflow.sh's current constants
    autoscale_seconds = (
        math.ceil(n_configs * per_config_hours / parallelism + retry_margin_hours)
        * 3600
    )
    assert committed >= autoscale_seconds

    lpt_makespan_hours, longest_config_hours = 21.54, 2.86  # measured, design.md D8
    two_retry_seconds = (lpt_makespan_hours + 2 * longest_config_hours) * 3600
    assert committed >= two_retry_seconds


def test_smoke_workflow_deadline_matches_sweep_workflow():
    """Nothing previously asserted the smoke workflow's deadline at all -- its committed value
    cannot be patched by any submit_workflow.sh flag, so it must match the sweep workflow's
    committed default directly."""
    text = _read(SMOKE)
    assert "activeDeadlineSeconds: 98280" in text


def test_workflow_fans_out_over_manifest_configs():
    """Scenario: per-config tasks are derived from sweep_manifest.json, not a hardcoded list."""
    text = _read(WORKFLOW)
    assert "withParam:" in text  # fan-out, not withSequence/hardcoded
    assert "load_manifest_configs" in text
    assert "sweep_manifest.json" in text
    # no hardcoded s<NN>_f<NNN>_p<NN> config names anywhere
    assert not re.search(r"s\d+_f\d+_p\d+", text), (
        "configs must be derived, not hardcoded"
    )


def test_workflow_validate_and_verify_steps_present():
    """Scenarios: stale image caught before any GPU pod; completion gated by check_completion."""
    text = _read(WORKFLOW)
    assert "validate" in text
    # the validate step imports the module on the pinned image before the fan-out
    assert "import mosquito_cfd.force_surrogate.run_one_config" in text
    # a distinct verify-complete step gates on check_completion over every config
    assert "verify-complete" in text
    assert "check_completion" in text


def test_workflow_validate_hardens_digest_and_preflights_inputs():
    """The validate step fails fast (before any GPU pod) on a mutable/mismatched digest or missing inputs."""
    text = _read(WORKFLOW)
    assert "validate_image_digest" in text  # rejects a mutable docker-digest in seconds
    assert "image == digest" in text  # the pinned image and recorded digest must match
    assert (
        "wing.vertex" in text
    )  # geometry preflight (decks resolve geometry_file relative to run dir)
    # the per-config keys load_manifest_configs does NOT require are checked before fan-out —
    # anchored to the validate-step preflight loop (a bare "input_file"/"max_step" token also appears
    # in the fan-out args, so a loose substring would survive deleting this guard)
    assert re.search(r'for k in \("input_file", "max_step"\)', text)


def test_smoke_workflow_defines_the_nfs_volume():
    """The smoke wrapper defines the nfs-workspace volume the template mounts (the --from bug)."""
    text = _read(SMOKE)
    assert (
        "force-surrogate-single-config" in text
    )  # templateRefs the single-config template
    # block-anchored: a `volumes:` block declaring `- name: nfs-workspace` with a hostPath
    assert re.search(
        r"volumes:\s*\n(?:\s+\S.*\n)*?\s+-\s*name:\s*nfs-workspace", text
    ), "smoke workflow must DEFINE the nfs-workspace volume (not just mount it)"
    assert "hostPath:" in text
    assert "serviceAccountName: default" in text


def test_workflow_threads_csv_name_to_pods_and_verify():
    """The csv-name escape hatch is a workflow parameter threaded to pods and verify-complete."""
    text = _read(WORKFLOW)
    assert re.search(r"-\s*name:\s*csv-name", text)  # declared workflow parameter
    assert "{{workflow.parameters.csv-name}}" in text  # used (pods + verify-complete)
    # verify-complete builds the per-config CSV path from the param variable, not a hardcoded name
    assert "{c['name']}/{csv_name}" in text
    assert "{c['name']}/IB_Particle_1.csv" not in text  # the old hardcoded form is gone


def test_workflow_is_force_only():
    """Scenario: dataset extraction is not in scope of the workflow."""
    text = _read(WORKFLOW) + _read(TEMPLATE)
    for forbidden in ("extract_forces", "dataset.parquet", "plt", "plot_int"):
        assert forbidden not in text, (
            f"force-only: the workflow must not reference {forbidden!r}"
        )


def test_workflow_serviceaccount_and_namespace():
    """The fan-out workflow sets the mandatory serviceAccountName + lab namespace."""
    text = _read(WORKFLOW)
    assert "serviceAccountName: default" in text
    assert "namespace: runai-talmo-lab" in text
