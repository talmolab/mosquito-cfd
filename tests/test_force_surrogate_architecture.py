"""The force MLP's architecture is pinned explicitly (change pin-force-mlp-architecture, #199).

Scenarios of the force-surrogate requirement "PhysicsNeMo force-coefficient regressor":

- CPU tier (runs in CI): ``build_model`` passes every constructor argument; the literal
  known-answer value of ``model_architecture``; the locked PhysicsNeMo version.
- Torch tier (``pytest.importorskip("physicsnemo")``, CPU device, skipped where PhysicsNeMo is
  absent): the pinned arguments equal the installed defaults; pinning is bit-identical to the
  pre-change construction; committed checkpoints load into the pinned model.

The new symbols are read with ``getattr`` inside the tests so a missing symbol is an assertion
failure rather than a collection error.
"""

from __future__ import annotations

import inspect
import json
import re
import subprocess
import sys
import textwrap
import tomllib
import types
from pathlib import Path

import pytest
from _mlp_architecture import COMMITTED_HIDDEN, COMMITTED_NUM_LAYERS, N_OUT

from mosquito_cfd.force_surrogate import train
from mosquito_cfd.surrogate_bench.runner import MLP_ENTRIES

REPO = Path(__file__).resolve().parents[1]
LOCK = REPO / "uv.lock"
# The version the lock must pin: the one whose defaults were checked against MLP_ARCHITECTURE on
# the torch tier. A deliberate bump re-runs that check and then changes this constant (and only
# this one: tests/_mlp_architecture.DEFAULTS_VERSION is about the old records and stays 2.1.1).
CHECKED_PHYSICSNEMO = "2.1.1"
SHAPE_ARGS = ("in_features", "out_features", "num_layers", "layer_size")
PINNED_KEYS = (
    "activation_fn",
    "skip_connections",
    "adaptive_activations",
    "weight_norm",
    "weight_fact",
)
COMMITTED_CHECKPOINTS = (
    REPO / "examples" / "prelim_sweep" / "surrogate" / "surrogate.pt",
    REPO / "examples" / "prelim_sweep_fine" / "surrogate" / "surrogate.pt",
    REPO / "examples" / "prelim_sweep_fine" / "surrogate_h3" / "surrogate.pt",
)

LITERAL_H1 = {
    "class": "physicsnemo.models.mlp.FullyConnected",
    "in_features": 5,
    "out_features": 6,
    "num_layers": 3,
    "layer_size": 64,
    "activation_fn": "silu",
    "skip_connections": False,
    "adaptive_activations": False,
    "weight_norm": False,
    "weight_fact": False,
}
LITERAL_H1_JSON = (
    '{"activation_fn": "silu", "adaptive_activations": false, '
    '"class": "physicsnemo.models.mlp.FullyConnected", "in_features": 5, "layer_size": 64, '
    '"num_layers": 3, "out_features": 6, "skip_connections": false, "weight_fact": false, '
    '"weight_norm": false}'
)


def _entry_shapes():
    """(entry, n_in, hidden, num_layers) for every comparison-bench MLP entry."""
    return [
        (name, 3 + 2 * e["phase_harmonics"], e["hidden"], e["num_layers"])
        for name, e in MLP_ENTRIES.items()
    ]


ENTRY_SHAPES = _entry_shapes()
ENTRY_IDS = [s[0] for s in ENTRY_SHAPES]


# --- CPU tier ------------------------------------------------------------------------------------


class _RecordingFullyConnected:
    calls: list = []

    def __init__(self, *args, **kwargs):
        type(self).calls.append((args, kwargs))


@pytest.fixture
def stand_in_physicsnemo(monkeypatch):
    """A stand-in ``physicsnemo.models.mlp`` whose FullyConnected records its arguments."""
    _RecordingFullyConnected.calls = []
    module = types.ModuleType("physicsnemo.models.mlp")
    module.FullyConnected = _RecordingFullyConnected
    monkeypatch.setitem(sys.modules, "physicsnemo.models.mlp", module)
    monkeypatch.setattr(train, "set_seeds", lambda seed: None)
    return _RecordingFullyConnected


@pytest.mark.parametrize(
    ("entry", "n_in", "hidden", "num_layers"), ENTRY_SHAPES, ids=ENTRY_IDS
)
def test_build_model_passes_every_constructor_argument(
    stand_in_physicsnemo, entry, n_in, hidden, num_layers
):
    model_architecture = getattr(train, "model_architecture", None)
    assert model_architecture is not None, "train.model_architecture is missing"
    train.build_model(n_in, N_OUT, seed=0, hidden=hidden, num_layers=num_layers)
    [(args, kwargs)] = stand_in_physicsnemo.calls
    assert args == ()
    expected = model_architecture(n_in, N_OUT, hidden=hidden, num_layers=num_layers)
    expected.pop("class")
    assert kwargs == expected


def test_model_architecture_literal_known_answer():
    model_architecture = getattr(train, "model_architecture", None)
    assert model_architecture is not None, "train.model_architecture is missing"
    got = model_architecture(5, 6, hidden=64, num_layers=3)
    assert got == LITERAL_H1
    # 0 == False in Python, so compare the serialised text, and check identity with False.
    assert json.dumps(got, sort_keys=True) == LITERAL_H1_JSON
    for key in PINNED_KEYS[1:]:
        assert got[key] is False, key
    assert type(got) is dict
    assert model_architecture(5, 6, hidden=64, num_layers=3) is not got


def test_mlp_architecture_is_read_only_and_matches_the_function():
    pinned = getattr(train, "MLP_ARCHITECTURE", None)
    assert pinned is not None, "train.MLP_ARCHITECTURE is missing"
    assert tuple(pinned) == PINNED_KEYS
    arch = train.model_architecture(5, 6, hidden=64, num_layers=3)
    assert {k: arch[k] for k in PINNED_KEYS} == dict(pinned)
    with pytest.raises(TypeError):
        pinned["activation_fn"] = "gelu"  # type: ignore[index]
    assert getattr(train, "MLP_CLASS", None) == LITERAL_H1["class"]


def test_architecture_helpers_need_no_torch():
    script = textwrap.dedent(
        """
        import sys
        sys.modules["torch"] = None
        sys.modules["physicsnemo"] = None
        from mosquito_cfd.force_surrogate import train
        arch = train.model_architecture(9, 6, hidden=256, num_layers=5)
        assert arch["in_features"] == 9 and arch["layer_size"] == 256, arch
        assert dict(train.MLP_ARCHITECTURE)["activation_fn"] == "silu"
        print("OK")
        """
    )
    result = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, cwd=REPO
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == "OK"


def test_new_names_are_exported():
    from mosquito_cfd import force_surrogate

    for name in ("MLP_ARCHITECTURE", "MLP_CLASS", "model_architecture"):
        assert name in force_surrogate.__all__, name


def locked_version(lock_text: str, package: str) -> str:
    """The version ``uv.lock`` pins for ``package``; raises if absent or duplicated."""
    versions = [
        p["version"]
        for p in tomllib.loads(lock_text)["package"]
        if p["name"] == package
    ]
    assert len(versions) == 1, f"{package}: {versions}"
    return versions[0]


def test_locked_physicsnemo_is_the_checked_version():
    text = LOCK.read_text(encoding="utf-8")
    assert locked_version(text, "nvidia-physicsnemo") == CHECKED_PHYSICSNEMO
    # The parser is load-bearing: a bumped lock fails.
    bumped = re.sub(
        r'(name = "nvidia-physicsnemo"\nversion = )"2\.1\.1"', r'\1"2.2.0"', text
    )
    assert bumped != text
    assert locked_version(bumped, "nvidia-physicsnemo") != CHECKED_PHYSICSNEMO


# --- Torch tier (CPU device) ---------------------------------------------------------------------


def _fully_connected():
    pytest.importorskip("physicsnemo")
    from physicsnemo.models.mlp import FullyConnected

    return FullyConnected


@pytest.fixture
def restore_torch_state():
    """Undo set_seeds' global effects (deterministic mode, RNG states) after the test.

    These torch-tier tests are not ``gpu``-marked, so without this a ``-m "not gpu"`` run in
    the train environment would leave later tests in deterministic mode with seeded RNGs.
    """
    pytest.importorskip("physicsnemo")
    import random

    import numpy as np
    import torch

    saved = (
        torch.are_deterministic_algorithms_enabled(),
        torch.is_deterministic_algorithms_warn_only_enabled(),
        torch.get_rng_state(),
        np.random.get_state(),
        random.getstate(),
    )
    yield
    enabled, warn_only, torch_rng, np_rng, py_rng = saved
    torch.use_deterministic_algorithms(enabled, warn_only=warn_only)
    torch.set_rng_state(torch_rng)
    np.random.set_state(np_rng)
    random.setstate(py_rng)


def test_pinned_arguments_equal_installed_defaults():
    fully_connected = _fully_connected()
    import importlib.metadata

    installed = importlib.metadata.version("nvidia-physicsnemo")
    assert installed == locked_version(
        LOCK.read_text(encoding="utf-8"), "nvidia-physicsnemo"
    )
    params = inspect.signature(fully_connected.__init__).parameters
    assert set(params) == {"self", *SHAPE_ARGS, *PINNED_KEYS}
    for key, value in train.MLP_ARCHITECTURE.items():
        assert params[key].default == value, key
        assert type(params[key].default) is type(value), key


def _pre_change_model(n_in, seed, hidden, num_layers):
    """Frozen copy of build_model before #199: only the four shape keywords."""
    fully_connected = _fully_connected()
    train.set_seeds(seed)
    return fully_connected(
        in_features=n_in, out_features=N_OUT, num_layers=num_layers, layer_size=hidden
    )


@pytest.mark.parametrize("seed", [1234, 0])
@pytest.mark.parametrize(
    ("entry", "n_in", "hidden", "num_layers"), ENTRY_SHAPES, ids=ENTRY_IDS
)
def test_pinning_is_bit_identical_to_implicit_defaults(
    restore_torch_state, entry, n_in, hidden, num_layers, seed
):
    _fully_connected()
    import torch

    old = _pre_change_model(n_in, seed, hidden, num_layers)
    new = train.build_model(
        n_in, N_OUT, seed=seed, hidden=hidden, num_layers=num_layers
    )
    old_sd, new_sd = old.state_dict(), new.state_dict()
    assert list(old_sd) == list(new_sd)
    for key in old_sd:
        assert torch.equal(old_sd[key], new_sd[key]), key
    x = torch.randn(
        32, n_in, generator=torch.Generator().manual_seed(7), dtype=torch.float32
    )
    old.eval()
    new.eval()
    with torch.no_grad():
        # Required: a changed activation or skip setting alters no state_dict entry.
        assert torch.equal(old(x), new(x))
        probe = torch.linspace(-3.0, 3.0, 13)
        assert torch.equal(new.final_layer.activation_fn(probe), probe)
        # SiLU after every hidden layer, as the fine README states.
        assert len(new.layers) == num_layers
        for layer in new.layers:
            silu = torch.nn.functional.silu(probe)
            assert torch.equal(layer.activation_fn(probe), silu)


@pytest.mark.parametrize("path", COMMITTED_CHECKPOINTS, ids=lambda p: p.parent.name)
def test_committed_checkpoints_load_into_pinned_model(restore_torch_state, path):
    _fully_connected()
    import torch

    # Trusted repository files holding numpy standardiser arrays, so weights_only=False.
    ckpt = torch.load(path, map_location="cpu", weights_only=False)
    model = train.build_model(
        len(ckpt["feature_names"]),
        N_OUT,
        seed=0,
        hidden=COMMITTED_HIDDEN,
        num_layers=COMMITTED_NUM_LAYERS,
    )
    model.load_state_dict(ckpt["state_dict"], strict=True)


# --- Trainer metadata records the architecture (requirement "Training reproducibility and
# provenance") ------------------------------------------------------------------------------------

DIGEST = "ghcr.io/talmolab/mosquito-cfd@sha256:" + "c" * 64
TIMESTAMP = "2026-11-30T12:00:00Z"
FINE_DATASET = REPO / "examples" / "prelim_sweep_fine" / "dataset.parquet"


class _StopAtMetadata(Exception):
    """Raised by the build_training_metadata recorder: run_training stops before torch."""


def _metadata_kwargs(**extra):
    return {
        "docker_image_digest": DIGEST,
        "timestamp": TIMESTAMP,
        "seeds": {"global": 1234, "sweep": []},
        "feature_names": ["stroke_amp_deg"],
        **extra,
    }


def test_build_training_metadata_records_the_architecture(tmp_path):
    m = train.model_architecture(5, 6, hidden=64, num_layers=3)
    meta = train.build_training_metadata(**_metadata_kwargs(model_architecture=m))
    path = tmp_path / "run_metadata.json"
    train.write_json(path, meta)
    assert json.loads(path.read_text(encoding="utf-8"))["model_architecture"] == m
    m["activation_fn"] = "gelu"
    assert meta["model_architecture"]["activation_fn"] == "silu"


def test_build_training_metadata_requires_the_architecture():
    with pytest.raises(TypeError, match="model_architecture"):
        train.build_training_metadata(**_metadata_kwargs())


@pytest.mark.parametrize(
    ("kwargs", "n_in", "hidden", "num_layers"),
    [
        ({"phase_harmonics": 1}, 5, 64, 3),
        ({"phase_harmonics": 3, "hidden": 32, "num_layers": 2}, 9, 32, 2),
    ],
    ids=["h1-defaults", "h3-32x2"],
)
def test_run_training_records_the_architecture_it_built(
    tmp_path, monkeypatch, kwargs, n_in, hidden, num_layers
):
    import numpy as np

    built, captured = [], {}

    def build_model(n_in, n_out, **kw):
        built.append((n_in, n_out, kw["hidden"], kw["num_layers"]))
        return "model"

    def predict(model, x, **_):
        return np.zeros((len(x), N_OUT))

    def capture(**kw):
        captured.update(kw)
        raise _StopAtMetadata

    # None (not a deletion): an import of torch then fails cleanly instead of re-running a
    # half-loaded torch on a host where it is already imported.
    monkeypatch.setitem(sys.modules, "torch", None)
    monkeypatch.setattr(train, "build_model", build_model)
    monkeypatch.setattr(train, "train_model", lambda *a, **k: [])
    monkeypatch.setattr(train, "predict", predict)
    monkeypatch.setattr(
        train, "_measure_inference", lambda model, x, *, device: {"basis": "stub"}
    )
    monkeypatch.setattr(train, "build_training_metadata", capture)
    with pytest.raises(_StopAtMetadata):
        train.run_training(
            FINE_DATASET,
            tmp_path / "out",
            docker_image_digest=DIGEST,
            timestamp=TIMESTAMP,
            seed=1234,
            sweep_seeds=(1235, 1236),
            epochs=1,
            **kwargs,
        )
    assert built == [(n_in, N_OUT, hidden, num_layers)] * 3
    assert captured["model_architecture"] == train.model_architecture(
        n_in, N_OUT, hidden=hidden, num_layers=num_layers
    )
    assert sys.modules["torch"] is None  # never replaced by a real import


# --- The fine README states the architecture from the code ---------------------------------------

FINE_README = REPO / "examples" / "prelim_sweep_fine" / "README.md"
ARGUMENT_HEADER = "| Argument | Value |"
ENTRY_HEADER = "| Entry | Inputs | Hidden width | Hidden layers | Outputs |"


def _table(text: str, header: str) -> list[list[str]]:
    """Body rows of the one markdown table whose header line is ``header``."""
    lines = [line.strip() for line in text.splitlines()]
    assert lines.count(header) == 1, (
        f"{lines.count(header)} tables with header {header!r}"
    )
    rows = []
    for line in lines[lines.index(header) + 1 :]:
        if not line.startswith("|"):
            break
        cells = [c.strip() for c in line.strip("|").split("|")]
        if set("".join(cells)) <= {"-", ":"}:
            continue
        rows.append(cells)
    return rows


def _value_cell(value) -> str:
    """How the README writes an argument's value: JSON for strings, Python for booleans."""
    text = json.dumps(value) if isinstance(value, str) else repr(value)
    return f"`{text}`"


def test_fine_readme_states_the_architecture_from_the_code():
    from _readme_guards import _section

    readme = FINE_README.read_text(encoding="utf-8")
    section, _ = _section(readme, "Model architecture")
    assert "FullyConnected" in section
    assert "linear output" in section
    arguments = _table(section, ARGUMENT_HEADER)
    assert [len(r) for r in arguments] == [2] * len(arguments)
    assert {r[0]: r[1] for r in arguments} == {
        f"`{k}`": _value_cell(v) for k, v in train.MLP_ARCHITECTURE.items()
    }
    assert len(arguments) == len(train.MLP_ARCHITECTURE)
    entries = _table(section, ENTRY_HEADER)
    assert [r[0] for r in entries] == [f"`{name}`" for name in MLP_ENTRIES]
    for row, (name, n_in, hidden, num_layers) in zip(
        entries, ENTRY_SHAPES, strict=True
    ):
        assert row[1:] == [str(n_in), str(hidden), str(num_layers), str(N_OUT)], name
    collapsed = " ".join(readme.split())
    assert "is not set by the trainer" not in collapsed
    assert "pinning it is #199" not in collapsed
