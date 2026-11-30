"""Reading the recorded MLP architecture of committed records (change pin-force-mlp-architecture).

A record written after #199 carries the architecture (``model_architecture`` in a surrogate's
``run_metadata.json``, ``mlp_architecture`` in the bench's); it must equal what the code would
record. A record written before carries none; it is read as nvidia-physicsnemo 2.1.1's
``FullyConnected`` defaults, and only when it names that version and was trained at a known clean
pre-pin commit (design D4). Shapes of the old
records are checked from their own data elsewhere (checkpoint loads, bench ``n_params``).
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable, Mapping
from typing import Any

from mosquito_cfd.force_surrogate.train import (
    MLP_ARCHITECTURE,
    MLP_CLASS,
    model_architecture,
)

# The version the committed pre-pin records were trained under, whose FullyConnected defaults
# equal MLP_ARCHITECTURE. This is a fact about those old records: it stays 2.1.1 even after a
# deliberate lock bump (tests/test_force_surrogate_architecture.py pins the *current* lock).
DEFAULTS_VERSION = "2.1.1"
# The clean commits that trained the committed records lacking the field. build_model passed
# only the four shape keywords there. A record trained anywhere else must carry the field, so a
# regenerated record that loses it fails instead of passing as an old one.
PRE_PIN_TRAINING_COMMITS = frozenset(
    {
        "5aeff36d8545d7ba005f7c2c749f28cc003635fa",  # coarse and fine surrogate/
        "d57785106ac7bcc29dbd195f2fdbecdb72280eef",  # fine surrogate_h3/ and bench/
    }
)
N_OUT = 6
# Every committed surrogate was trained with these (the trainer CLI has no width/depth flag).
COMMITTED_HIDDEN = 64
COMMITTED_NUM_LAYERS = 3


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def check_recorded_architecture(
    meta: Mapping[str, Any], key: str, expected: Mapping[str, Any]
) -> None:
    """Assert ``meta[key]`` equals ``expected``, or is absent from a known pre-pin record.

    Equality is compared as sorted JSON text, so ``0``/``1`` cannot stand in for
    ``False``/``True`` and a ``null`` or partial record fails. Absence is accepted only from a
    record that names physicsnemo :data:`DEFAULTS_VERSION` and was trained at a clean
    :data:`PRE_PIN_TRAINING_COMMITS` commit.

    Raises:
        AssertionError: Naming ``key``, on any mismatch (also for malformed blocks).
    """
    if key in meta:
        got = json.dumps(meta[key], sort_keys=True)
        want = json.dumps(dict(expected), sort_keys=True)
        assert got == want, f"{key}: recorded {got}, expected {want}"
        return
    version = _mapping(meta.get("library_versions")).get("physicsnemo")
    assert version == DEFAULTS_VERSION, (
        f"{key} absent and physicsnemo={version!r}: only a {DEFAULTS_VERSION} record "
        "may omit it (its FullyConnected defaults are the pinned architecture)"
    )
    git = _mapping(meta.get("git"))
    commit, dirty = git.get("commit"), git.get("dirty")
    known = isinstance(commit, str) and commit in PRE_PIN_TRAINING_COMMITS
    assert known and dirty is False, (
        f"{key} absent from a record trained at commit={commit!r} (dirty={dirty!r}): only "
        "the known clean pre-pin training commits may omit it"
    )


def expected_surrogate_architecture(meta: Mapping[str, Any]) -> dict[str, Any]:
    """What a committed surrogate's ``model_architecture`` must be."""
    return model_architecture(
        len(meta["features"]),
        N_OUT,
        hidden=COMMITTED_HIDDEN,
        num_layers=COMMITTED_NUM_LAYERS,
    )


def expected_bench_architecture() -> dict[str, Any]:
    """What the bench's ``mlp_architecture`` must be."""
    return {"class": MLP_CLASS, **MLP_ARCHITECTURE}


def fully_connected_param_count(n_in: int, hidden: int, num_layers: int) -> int:
    """Closed-form parameter count of ``FullyConnected`` with the pinned arguments.

    ``num_layers`` hidden linear layers of width ``hidden`` and a linear ``N_OUT`` output; with
    weight norm, weight factorisation and adaptive activations off, a layer has only a weight and
    a bias.
    """
    return (
        (n_in * hidden + hidden)
        + (num_layers - 1) * (hidden * hidden + hidden)
        + (N_OUT * hidden + N_OUT)
    )


def _absent(meta: dict, key: str) -> dict:
    meta.pop(key, None)
    return meta


def _set_version(meta: dict, key: str, expected: Mapping[str, Any]) -> None:
    _absent(meta, key)["library_versions"]["physicsnemo"] = "2.2.0"


def _drop_version(meta: dict, key: str, expected: Mapping[str, Any]) -> None:
    _absent(meta, key)["library_versions"].pop("physicsnemo")


def _drop_library_versions(meta: dict, key: str, expected: Mapping[str, Any]) -> None:
    _absent(meta, key).pop("library_versions")


def _library_versions_list(meta: dict, key: str, expected: Mapping[str, Any]) -> None:
    _absent(meta, key)["library_versions"] = ["physicsnemo", DEFAULTS_VERSION]


def _post_pin_commit(meta: dict, key: str, expected: Mapping[str, Any]) -> None:
    # A regenerated record that lost the field, trained after the pin under the same version.
    _absent(meta, key)["git"]["commit"] = "f" * 40


def _dirty_tree(meta: dict, key: str, expected: Mapping[str, Any]) -> None:
    _absent(meta, key)["git"]["dirty"] = True


def _dirty_unknown(meta: dict, key: str, expected: Mapping[str, Any]) -> None:
    _absent(meta, key)["git"].pop("dirty")


def _changed_activation(meta: dict, key: str, expected: Mapping[str, Any]) -> None:
    meta[key] = {**expected, "activation_fn": "gelu"}


def _missing_weight_fact(meta: dict, key: str, expected: Mapping[str, Any]) -> None:
    meta[key] = {k: v for k, v in expected.items() if k != "weight_fact"}


def _field_null(meta: dict, key: str, expected: Mapping[str, Any]) -> None:
    meta[key] = None


# Each must make check_recorded_architecture fail on a committed record.
DOCTORINGS: dict[str, Callable[[dict, str, Mapping[str, Any]], None]] = {
    "version-2.2.0": _set_version,
    "version-removed": _drop_version,
    "library-versions-removed": _drop_library_versions,
    "library-versions-list": _library_versions_list,
    "post-pin-commit": _post_pin_commit,
    "dirty-tree": _dirty_tree,
    "dirty-unknown": _dirty_unknown,
    "activation-changed": _changed_activation,
    "weight-fact-missing": _missing_weight_fact,
    "field-null": _field_null,
}


def doctored(
    meta: Mapping[str, Any], key: str, name: str, expected: Mapping[str, Any]
) -> dict:
    """A deep copy of ``meta`` with doctoring ``name`` applied."""
    out = copy.deepcopy(dict(meta))
    DOCTORINGS[name](out, key, dict(expected))
    return out
