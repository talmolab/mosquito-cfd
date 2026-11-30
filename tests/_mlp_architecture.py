"""Reading the recorded MLP architecture of committed records (change pin-force-mlp-architecture).

A record written after #199 carries the architecture (``model_architecture`` in a surrogate's
``run_metadata.json``, ``mlp_architecture`` in the bench's); it must equal what the code would
record. A record written before carries none; it is read as nvidia-physicsnemo 2.1.1's
``FullyConnected`` defaults, and only when it names that version (design D4). Shapes of the old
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

# The version whose defaults equal MLP_ARCHITECTURE (checked on the torch tier, and uv.lock
# pinned to it by tests/test_force_surrogate_architecture.py).
DEFAULTS_VERSION = "2.1.1"
N_OUT = 6
# Every committed surrogate was trained with these (the trainer CLI has no width/depth flag).
COMMITTED_HIDDEN = 64
COMMITTED_NUM_LAYERS = 3


def check_recorded_architecture(
    meta: Mapping[str, Any], key: str, expected: Mapping[str, Any]
) -> None:
    """Assert ``meta[key]`` equals ``expected``, or is absent from a 2.1.1 record.

    Equality is compared as sorted JSON text, so ``0``/``1`` cannot stand in for
    ``False``/``True`` and a ``null`` or partial record fails.

    Raises:
        AssertionError: Naming ``key``, on any mismatch.
    """
    if key in meta:
        got = json.dumps(meta[key], sort_keys=True)
        want = json.dumps(dict(expected), sort_keys=True)
        assert got == want, f"{key}: recorded {got}, expected {want}"
    else:
        version = (meta.get("library_versions") or {}).get("physicsnemo")
        assert version == DEFAULTS_VERSION, (
            f"{key} absent and physicsnemo={version!r}: only a {DEFAULTS_VERSION} record "
            "may omit it (its FullyConnected defaults are the pinned architecture)"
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


def _set_version(value: Any) -> Callable[[dict, str], None]:
    def apply(meta: dict, key: str) -> None:
        meta.pop(key, None)
        meta["library_versions"]["physicsnemo"] = value

    return apply


def _drop_version(meta: dict, key: str) -> None:
    meta.pop(key, None)
    meta["library_versions"].pop("physicsnemo")


def _drop_library_versions(meta: dict, key: str) -> None:
    meta.pop(key, None)
    meta.pop("library_versions")


def _field(change: Callable[[dict], Any]) -> Callable[..., Callable[[dict, str], None]]:
    def make(expected: Mapping[str, Any]) -> Callable[[dict, str], None]:
        def apply(meta: dict, key: str) -> None:
            meta[key] = change(copy.deepcopy(dict(expected)))

        return apply

    return make


def _changed_activation(arch: dict) -> dict:
    arch["activation_fn"] = "gelu"
    return arch


def _missing_weight_fact(arch: dict) -> dict:
    del arch["weight_fact"]
    return arch


# name -> (needs_expected, doctoring). Each must make check_recorded_architecture fail.
DOCTORINGS: dict[str, tuple[bool, Any]] = {
    "version-2.2.0": (False, _set_version("2.2.0")),
    "version-removed": (False, _drop_version),
    "library-versions-removed": (False, _drop_library_versions),
    "activation-changed": (True, _field(_changed_activation)),
    "weight-fact-missing": (True, _field(_missing_weight_fact)),
    "field-null": (True, _field(lambda arch: None)),
}


def doctored(
    meta: Mapping[str, Any], key: str, name: str, expected: Mapping[str, Any]
) -> dict:
    """A deep copy of ``meta`` with doctoring ``name`` applied."""
    out = copy.deepcopy(dict(meta))
    needs_expected, doctoring = DOCTORINGS[name]
    (doctoring(expected) if needs_expected else doctoring)(out, key)
    return out
