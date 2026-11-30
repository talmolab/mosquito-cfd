"""Kinematics(+phase) -> force-coefficient surrogate trainer (Track B, PR5).

Trains a small **PhysicsNeMo** regressor mapping a wing-kinematics vector plus the within-beat
phase to the six normalized force/moment coefficients of a committed corpus's
``dataset.parquet`` (``examples/prelim_sweep/`` or ``examples/prelim_sweep_fine/``), evaluates it on **held-out configurations** (CC-4),
and emits ``metrics.json`` + a holdout-predictions table + ``run_metadata.json`` (CC-1). This is
the deliberately small, **force-only** surrogate (roadmap CC-6): no field/plotfile reading, no
DoMINO/latent-dynamics, no RL.

**Two import tiers (design D2).** The pure data/feature/split/standardizer/metrics helpers below
import **no** torch, so this module imports cleanly on the CPU-only CI runner without the optional
``train`` dependency-group; they gate CI. The model + training functions (:func:`build_model`,
:func:`train_model`, :func:`predict`) import ``torch``/``physicsnemo`` **lazily inside themselves**
and are exercised only by the torch test tier on the local RTX A5000 (``@pytest.mark.gpu``, or
``pytest.importorskip("physicsnemo")`` for CPU-device checks). The model's pinned architecture (:data:`MLP_CLASS`, :data:`MLP_ARCHITECTURE`,
:func:`model_architecture`) is plain module-level data and is torch-free.

**Reproducibility (design D6).** Seeds are explicit; the torch-free CPU helper chain is
bitwise-reproducible (CI-tested). The seeded ``train_model`` step is determinism-tested on the CPU
torch device; the CUDA/GPU run is seeded but not asserted bitwise (cuDNN/TF32). ``metrics.json``
records ``reproducibility.bitwise == "cpu_only"`` to scope the claim honestly.

Decisions D1-D8 are documented in the OpenSpec change ``add-force-surrogate-train`` (``design.md``).
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import platform
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray

if TYPE_CHECKING:  # pragma: no cover - typing only, never imported at runtime in CI
    import torch

logger = logging.getLogger(__name__)

# Input features: the three swept kinematic knobs + the cyclic phase encoding (design D3).
# Reynolds is deliberately excluded — under the nu*-fixed policy it is a deterministic function
# of (stroke, frequency) and carries no independent information.
FEATURE_COLUMNS = [
    "stroke_amp_deg",
    "frequency_fstar",
    "pitch_amp_deg",
    "phase_sin",
    "phase_cos",
]

# Targets: all six normalized coefficients (design D4). These are read straight from the
# dataset's already-normalized columns — coefficient math is never re-derived here (CC-3).
TARGET_COLUMNS = ["CF_x", "CF_y", "CF_z", "CF_mx", "CF_my", "CF_mz"]

# Holdout identifier columns carried into the predictions table.
PREDICTION_ID_COLUMNS = ["config_name", "time", "phase", "wingbeat"]

# Dataset columns the trainer requires: the prediction ids, the split label, the three swept
# kinematic knobs (build_features derives phase_sin/phase_cos from `phase`), and the six targets.
REQUIRED_COLUMNS = [
    *PREDICTION_ID_COLUMNS,
    "split",
    "stroke_amp_deg",
    "frequency_fstar",
    "pitch_amp_deg",
    *TARGET_COLUMNS,
]

# Converged-beat threshold: the first whole beat (wingbeat 0) is the startup transient.
CONVERGED_MIN_WINGBEAT = 1

# Relative tolerance below which a column is treated as constant (zero-variance). The R² guards
# (:func:`_r2`) and the within-config fraction compare ``SS_tot`` to the target's own
# ``sum(t**2)`` scale, so the sentinel fires on genuine constancy at any magnitude — including
# the small unnormalized SS of a few cycle-means — without nulling a tiny-but-real spread.
# ``Standardizer`` uses it as a near-zero floor on the per-column std (design D4/D13).
_VARIANCE_EPS = 1e-12


# --- Feature / target construction -------------------------------------------------------


def _validate_phase_harmonics(phase_harmonics: object) -> int:
    """Return ``phase_harmonics`` as an ``int`` or raise.

    Raises:
        TypeError: if it is not an integer (``bool`` and ``numpy.timedelta64``, which are
            integer subclasses, are rejected too).
        ValueError: if it is below 1.
    """
    if isinstance(phase_harmonics, bool | np.bool_ | np.timedelta64) or not isinstance(
        phase_harmonics, int | np.integer
    ):
        raise TypeError(
            f"phase_harmonics must be an integer, got {phase_harmonics!r} "
            f"({type(phase_harmonics).__name__})"
        )
    if phase_harmonics < 1:
        raise ValueError(f"phase_harmonics must be at least 1, got {phase_harmonics}")
    return int(phase_harmonics)


def _harmonic_feature_names(phase_harmonics: int) -> list[str]:
    """Feature names for ``phase_harmonics`` harmonics: the base five, then h = 2..H pairs."""
    names = list(FEATURE_COLUMNS)
    for h in range(2, phase_harmonics + 1):
        names += [f"phase_sin_h{h}", f"phase_cos_h{h}"]
    return names


def build_features(
    df: pd.DataFrame, phase_harmonics: int = 1
) -> tuple[NDArray[np.floating], list[str]]:
    """Build the standardizable input feature matrix from a dataset slice.

    Inputs are ``[stroke_amp_deg, frequency_fstar, pitch_amp_deg, sin(2*pi*phase),
    cos(2*pi*phase)]`` (cyclic phase respects the 0/1 wrap; Reynolds is excluded, design D3).
    With ``phase_harmonics = H > 1``, ``sin(2*pi*h*phase)`` and ``cos(2*pi*h*phase)`` for
    ``h = 2..H`` are appended in that order as ``phase_sin_h{h}`` / ``phase_cos_h{h}``. At the
    default the matrix is bitwise the pre-option construction.

    Args:
        df: A dataset frame carrying at least ``stroke_amp_deg``, ``frequency_fstar``,
            ``pitch_amp_deg``, and ``phase``.
        phase_harmonics: Number of phase harmonics ``H >= 1`` (default 1).

    Returns:
        ``(X, feature_names)`` where ``X`` is a ``(n_rows, 3 + 2H)`` float array; at the default
        its columns are :data:`FEATURE_COLUMNS`.

    Raises:
        TypeError: if ``phase_harmonics`` is not an integer.
        ValueError: if ``phase_harmonics`` is below 1.
    """
    n_harmonics = _validate_phase_harmonics(phase_harmonics)
    phase = df["phase"].to_numpy(dtype=float)
    columns = [
        df["stroke_amp_deg"].to_numpy(dtype=float),
        df["frequency_fstar"].to_numpy(dtype=float),
        df["pitch_amp_deg"].to_numpy(dtype=float),
        np.sin(2.0 * np.pi * phase),
        np.cos(2.0 * np.pi * phase),
    ]
    for h in range(2, n_harmonics + 1):
        columns += [np.sin(2.0 * np.pi * h * phase), np.cos(2.0 * np.pi * h * phase)]
    return np.column_stack(columns), _harmonic_feature_names(n_harmonics)


def phase_harmonics_from_features(feature_names: Sequence[str]) -> int:
    """Recover the harmonic count ``H`` from a feature-name list (e.g. a checkpoint's).

    Args:
        feature_names: The names :func:`build_features` returned.

    Returns:
        ``H >= 1``.

    Raises:
        ValueError: if the list is not exactly :data:`FEATURE_COLUMNS` followed by consecutive
            ``phase_sin_h{h}`` / ``phase_cos_h{h}`` pairs for ``h = 2..H`` (a gap, a duplicate, a
            wrong order or an unknown name), naming the first offending entry.
    """
    names = list(feature_names)
    base = list(FEATURE_COLUMNS)
    for i, expected in enumerate(base):
        if i >= len(names) or names[i] != expected:
            found = names[i] if i < len(names) else "<missing>"
            raise ValueError(
                f"feature name {i} must be {expected!r}, found {found!r}; "
                f"names: {names}"
            )
    extra = names[len(base) :]
    n_harmonics = 1 + (len(extra) + 1) // 2
    expected_all = _harmonic_feature_names(n_harmonics)
    for i, name in enumerate(names):
        if i >= len(expected_all) or name != expected_all[i]:
            raise ValueError(
                f"unexpected phase feature {name!r} at position {i}; harmonics must be "
                f"consecutive phase_sin_h{{h}}, phase_cos_h{{h}} pairs from h=2; names: {names}"
            )
    if len(names) != len(expected_all):
        missing = expected_all[len(names)]
        raise ValueError(
            f"unpaired phase feature {names[-1]!r}: {missing!r} is missing; names: {names}"
        )
    return n_harmonics


def filter_converged_beat(
    df: pd.DataFrame, min_wingbeat: int = CONVERGED_MIN_WINGBEAT
) -> pd.DataFrame:
    """Keep only the converged-beat rows (``wingbeat >= min_wingbeat``).

    The startup transient (``wingbeat == 0``) is dropped here **explicitly** — the dataset
    extractor deliberately carried every beat tagged with ``wingbeat`` so the consumer filters
    visibly, not via a silent mask (PR4 D3).

    Args:
        df: The dataset frame (must carry ``wingbeat``).
        min_wingbeat: Lowest wingbeat index to keep (default the converged beat, 1).

    Returns:
        A copy of ``df`` restricted to ``wingbeat >= min_wingbeat``.
    """
    return df[df["wingbeat"] >= min_wingbeat].copy()


def filter_converged_beat_report_holdout(
    df: pd.DataFrame, min_wingbeat: int = CONVERGED_MIN_WINGBEAT
) -> tuple[pd.DataFrame, list[str]]:
    """Filter to the converged beat and report any **holdout** configs that lost all rows.

    A holdout config whose rows are all startup-transient (``wingbeat == 0``) silently vanishes
    from the evaluation after :func:`filter_converged_beat`. This wraps the filter and returns the
    names of any such dropped holdout configs so the caller can warn (a degraded corpus) or fail
    with a clear, correctly-attributed error rather than a misleading "no holdout label" message.

    Args:
        df: The dataset frame (must carry ``wingbeat``, ``split``, ``config_name``).
        min_wingbeat: Lowest wingbeat index to keep (default the converged beat, 1).

    Returns:
        ``(filtered_df, dropped_holdout_names)`` — the converged-beat frame and the sorted names
        of holdout configs that had no converged-beat rows (``[]`` when none were dropped).
    """
    before = set(df.loc[df["split"] == "holdout", "config_name"].unique())
    filtered = filter_converged_beat(df, min_wingbeat)
    after = set(filtered.loc[filtered["split"] == "holdout", "config_name"].unique())
    return filtered, sorted(before - after)


class Standardizer:
    """Per-column mean/std standardizer fit on training rows only (no leakage, design D3/D4).

    A zero-variance column (e.g. ``CF_y`` ~ 0 by symmetry) is floored to scale 1.0 so it
    standardizes to 0 rather than producing NaN.
    """

    def __init__(self) -> None:
        """Initialize an unfitted standardizer (``mean_``/``scale_`` set by :meth:`fit`)."""
        self.mean_: NDArray[np.floating] | None = None
        self.scale_: NDArray[np.floating] | None = None

    def fit(self, x: NDArray[np.floating]) -> Standardizer:
        """Fit mean and (zero-floored) std from ``x``; returns self."""
        x = np.asarray(x, dtype=float)
        self.mean_ = x.mean(axis=0)
        std = x.std(axis=0, ddof=0)
        # Floor a (near-)zero-variance column's scale to 1.0 so it standardizes to 0 rather
        # than NaN/inf; the tolerance catches genuinely-constant columns without amplifying a
        # tiny-but-nonzero std into an astronomically-scaled feature (design D4).
        self.scale_ = np.where(std <= _VARIANCE_EPS, 1.0, std)
        return self

    def transform(self, x: NDArray[np.floating]) -> NDArray[np.floating]:
        """Standardize ``x`` with the fitted mean/scale."""
        if self.mean_ is None or self.scale_ is None:
            raise ValueError("Standardizer must be fit before transform")
        return (np.asarray(x, dtype=float) - self.mean_) / self.scale_

    def inverse_transform(self, z: NDArray[np.floating]) -> NDArray[np.floating]:
        """Invert :meth:`transform`."""
        if self.mean_ is None or self.scale_ is None:
            raise ValueError("Standardizer must be fit before inverse_transform")
        return np.asarray(z, dtype=float) * self.scale_ + self.mean_


# --- Held-out-configuration split (CC-4) -------------------------------------------------


@dataclass(frozen=True)
class SplitAssignment:
    """Config-level train/validation/test assignment (sorted, disjoint name lists).

    Attributes:
        train_configs: Training configuration names.
        val_configs: Validation configuration names (seeded carve from the train pool).
        test_configs: The held-out configuration names (the dataset ``holdout`` label).
    """

    train_configs: list[str]
    val_configs: list[str]
    test_configs: list[str]


def carve_validation(
    train_pool: Sequence[str], *, seed: int, n_val_configs: int
) -> tuple[list[str], list[str]]:
    """Carve ``n_val_configs`` whole configurations from a training pool for validation.

    The algorithm :func:`make_config_splits` uses, shared so the comparison bench can carve any
    split's training list the same way: a seeded ``numpy.random.default_rng(seed).choice``
    without replacement over the **sorted** pool.

    Args:
        train_pool: Training configuration names (any order; sorted here, as given, so the
            carve over any name type is the one :func:`make_config_splits` always made).
        seed: Seed for the carve.
        n_val_configs: Number of configurations to hold for validation.

    Returns:
        ``(train_configs, val_configs)``, each sorted.

    Raises:
        ValueError: If a name repeats, or ``n_val_configs`` would leave an empty validation or
            training set.
    """
    try:
        pool = sorted(train_pool)
    except TypeError as exc:
        raise ValueError(f"training pool names must all be of one type: {exc}") from exc
    counts = Counter(pool)
    repeated = sorted(c for c, n in counts.items() if n > 1)
    if repeated:
        raise ValueError(f"the training pool repeats configuration(s) {repeated}")
    if not (1 <= n_val_configs < len(pool)):
        raise ValueError(
            f"n_val_configs must be a valid carve in 1..{len(pool) - 1} (got "
            f"{n_val_configs}); it must leave both a non-empty validation and a non-empty "
            "training set"
        )
    rng = np.random.default_rng(seed)
    val_idx = rng.choice(len(pool), size=n_val_configs, replace=False)
    val_configs = sorted(pool[i] for i in val_idx)
    train_configs = sorted(set(pool) - set(val_configs))
    return train_configs, val_configs


def make_config_splits(
    df: pd.DataFrame, *, seed: int, n_val_configs: int = 3
) -> SplitAssignment:
    """Assign whole configurations to train / validation / test (CC-4).

    The configurations labelled ``split == "holdout"`` are the **test** set (taken verbatim
    from the dataset, never re-derived). A seeded selection of ``n_val_configs`` whole
    configurations is carved from the ``split == "train"`` pool for validation; the remaining
    train configurations are the training set. Selection draws from the **sorted** unique
    config-name list so it is reproducible across pandas versions.

    Args:
        df: Dataset frame carrying ``config_name`` and ``split``.
        seed: Seed for the validation carve.
        n_val_configs: Number of whole training configurations to hold for validation.

    Returns:
        A :class:`SplitAssignment` with sorted, mutually disjoint config-name lists.

    Raises:
        ValueError: If ``df`` has no ``split`` column, no ``holdout`` configurations, or
            ``n_val_configs`` would leave an empty validation or training set.
    """
    if "split" not in df.columns:
        raise ValueError(
            "dataset frame has no 'split' column; the held-out-config split (CC-4) is taken "
            "from the manifest-derived 'split' label, never re-derived"
        )
    test_configs = sorted(df.loc[df["split"] == "holdout", "config_name"].unique())
    if not test_configs:
        raise ValueError(
            "no configurations are labelled split == 'holdout'; cannot form the held-out "
            "test set (CC-4)"
        )
    train_pool = df.loc[df["split"] == "train", "config_name"].unique()
    train_configs, val_configs = carve_validation(
        train_pool, seed=seed, n_val_configs=n_val_configs
    )
    return SplitAssignment(
        train_configs=train_configs,
        val_configs=val_configs,
        test_configs=test_configs,
    )


# --- Metrics -----------------------------------------------------------------------------


def _r2(t: NDArray[np.floating], p: NDArray[np.floating]) -> float:
    """R² = 1 - SS_res/SS_tot, with a **scale-relative** zero-variance sentinel.

    Single source of the R² + sentinel idiom shared by :func:`compute_metrics` (pointwise) and
    :func:`compute_config_resolved` (per-config cycle-means). The denominator ``SS_tot`` is the
    total sum of squares of ``t`` about its mean; when ``t`` is (near-)constant this is ~0 and R²
    is the NaN sentinel rather than an explosive ``0/0``. The floor is **relative to the target's
    own scale** (``SS_tot <= _VARIANCE_EPS * sum(t**2)``), so it fires on genuine constancy at any
    magnitude — including the small unnormalized SS of a handful of cycle-means — but never nulls a
    tiny-but-real spread (e.g. CF_y's near-zero-by-symmetry cycle-means keep their honest, possibly
    negative, R²).

    Args:
        t: True values (1-D).
        p: Predicted values (1-D), same shape as ``t``.

    Returns:
        The R², or ``nan`` when ``t`` is (near-)constant.
    """
    t = np.asarray(t, dtype=float)
    p = np.asarray(p, dtype=float)
    ss_res = float(np.sum((t - p) ** 2))
    ss_tot = float(np.sum((t - t.mean()) ** 2))
    scale = float(np.sum(t**2))
    if ss_tot <= _VARIANCE_EPS * scale:  # (near-)constant target -> R² undefined
        return float("nan")
    return 1.0 - ss_res / ss_tot


def compute_metrics(
    y_true: NDArray[np.floating],
    y_pred: NDArray[np.floating],
    target_names: list[str],
) -> dict[str, Any]:
    """Per-target RMSE/MAE/R² + a NaN-aware aggregate (pure numpy; no scipy/sklearn).

    R² comes from :func:`_r2` (``1 - SS_res/SS_tot`` with a scale-relative zero-variance
    sentinel → ``nan``, serialized as ``null`` downstream, rather than an unhandled ``0/0``). All
    three ``aggregate`` values are NaN-skipping means, so a constant/NaN target does not poison
    them.

    Args:
        y_true: ``(n, n_targets)`` true coefficients (physical units, inverse-transformed).
        y_pred: ``(n, n_targets)`` predicted coefficients.
        target_names: The ``n_targets`` column names (e.g. :data:`TARGET_COLUMNS`).

    Returns:
        ``{"per_target": {name: {rmse, mae, r2}}, "aggregate": {rmse, mae, r2}}``.
    """
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    if y_true.shape != y_pred.shape:
        raise ValueError(
            f"y_true and y_pred must share shape; got {y_true.shape} vs {y_pred.shape}"
        )
    if y_true.shape[1] != len(target_names):
        raise ValueError(
            f"target_names has {len(target_names)} names but arrays have "
            f"{y_true.shape[1]} columns"
        )
    if y_true.shape[0] == 0:
        raise ValueError("cannot compute metrics on a zero-row array")
    per_target: dict[str, dict[str, float]] = {}
    for i, name in enumerate(target_names):
        t = y_true[:, i]
        p = y_pred[:, i]
        resid = t - p
        rmse = float(np.sqrt(np.mean(resid**2)))
        mae = float(np.mean(np.abs(resid)))
        # R² (with the scale-relative zero-variance sentinel) via the single-source helper.
        per_target[name] = {"rmse": rmse, "mae": mae, "r2": _r2(t, p)}
    rmses = np.array([per_target[n]["rmse"] for n in target_names])
    maes = np.array([per_target[n]["mae"] for n in target_names])
    r2s = np.array([per_target[n]["r2"] for n in target_names])
    # All three aggregates are NaN-aware and consistent: a target whose metric is NaN (a
    # constant-target R² sentinel, or a target with a NaN datum) is skipped, not propagated —
    # so a single bad column never silently nulls the headline RMSE/MAE while R² survives.
    aggregate = {
        "rmse": float(np.nanmean(rmses))
        if np.any(np.isfinite(rmses))
        else float("nan"),
        "mae": float(np.nanmean(maes)) if np.any(np.isfinite(maes)) else float("nan"),
        "r2": float(np.nanmean(r2s)) if np.any(np.isfinite(r2s)) else float("nan"),
    }
    return {"per_target": per_target, "aggregate": aggregate}


# --- PhysicsNeMo model + training (torch tier; lazy import, design D1/D2) ----------------
#
# Everything below imports ``torch``/``physicsnemo`` *inside* the function so this module stays
# importable on the CPU-only CI runner without the optional ``train`` group. Only the
# PhysicsNeMo model ships — there is no PyTorch fallback (design D1). These are exercised by the
# GPU/torch test tier (``@pytest.mark.gpu``) and the operator's A5000 run.

# Trainer defaults for this small kinematics->coefficients regression. These are this repo's
# choices, not PhysicsNeMo's own defaults; the arguments that are PhysicsNeMo defaults are
# pinned in MLP_ARCHITECTURE below.
DEFAULT_HIDDEN = 64
DEFAULT_NUM_LAYERS = 3
DEFAULT_LR = 1e-3
DEFAULT_EPOCHS = 2000
DEFAULT_N_VAL_CONFIGS = 3

# The model class, and every FullyConnected argument other than the four shape arguments, pinned
# explicitly so no part of the architecture rests on an upstream default (#199). The values are
# nvidia-physicsnemo 2.1.1's defaults, so models trained before the pin have this architecture.
# Torch-free: importable and recordable without the ``train`` group.
MLP_CLASS = "physicsnemo.models.mlp.FullyConnected"
MLP_ARCHITECTURE: Mapping[str, Any] = MappingProxyType(
    {
        "activation_fn": "silu",
        "skip_connections": False,
        "adaptive_activations": False,
        "weight_norm": False,
        "weight_fact": False,
    }
)


def model_architecture(
    n_in: int, n_out: int, *, hidden: int, num_layers: int
) -> dict[str, Any]:
    """Return the force MLP's full constructor call, as recorded in ``run_metadata.json``.

    :func:`build_model` constructs the model from exactly these arguments (minus ``class``), so
    the record and the construction cannot differ. The keys are ``FullyConnected``'s own
    parameter names (``layer_size`` is the hidden width). Torch-free.

    Args:
        n_in: Number of input features.
        n_out: Number of outputs.
        hidden: Hidden layer width.
        num_layers: Number of hidden layers.

    Returns:
        A new plain dict: ``class`` (the dotted class path), the four shape arguments and the
        :data:`MLP_ARCHITECTURE` items.
    """
    return {
        "class": MLP_CLASS,
        "in_features": n_in,
        "out_features": n_out,
        "num_layers": num_layers,
        "layer_size": hidden,
        **MLP_ARCHITECTURE,
    }


def set_seeds(seed: int) -> None:
    """Seed python/numpy/torch and enable deterministic algorithms (design D6, lazy torch)."""
    import random

    import torch

    random.seed(seed)
    # Seed the legacy global numpy RNG (not just a local Generator) because torch/physicsnemo
    # init paths may reach for np.random.* — required for the GPU-tier determinism guarantee.
    np.random.seed(seed)
    torch.manual_seed(seed)
    # warn_only: some CUDA kernels lack a deterministic impl; we scope the bitwise claim to CPU.
    torch.use_deterministic_algorithms(True, warn_only=True)


def build_model(
    n_in: int,
    n_out: int,
    *,
    seed: int,
    hidden: int = DEFAULT_HIDDEN,
    num_layers: int = DEFAULT_NUM_LAYERS,
) -> torch.nn.Module:
    """Construct the seeded PhysicsNeMo fully-connected regressor (``n_in`` -> ``n_out``).

    PhysicsNeMo-only — no PyTorch fallback model (design D1). The model is :data:`MLP_CLASS`,
    built with every argument from :func:`model_architecture` (the shape plus the pinned
    :data:`MLP_ARCHITECTURE`), so nothing depends on an upstream default (#199).

    Args:
        n_in: Number of input features: ``3 + 2H`` for ``H`` phase harmonics (5, i.e.
            :data:`FEATURE_COLUMNS`, for the shipped ``H = 1``).
        n_out: Number of targets (6: :data:`TARGET_COLUMNS`).
        seed: Seed applied before weight initialization.
        hidden: Hidden layer width.
        num_layers: Number of hidden layers.

    Returns:
        A PhysicsNeMo ``torch.nn.Module`` mapping ``(batch, n_in)`` -> ``(batch, n_out)``.
    """
    set_seeds(seed)
    from physicsnemo.models.mlp import FullyConnected

    kwargs = model_architecture(n_in, n_out, hidden=hidden, num_layers=num_layers)
    del kwargs["class"]
    return FullyConnected(**kwargs)


def train_model(
    model: torch.nn.Module,
    x: NDArray[np.floating],
    y: NDArray[np.floating],
    *,
    epochs: int,
    seed: int,
    lr: float = 1e-3,
    device: str = "cpu",
    x_val: NDArray[np.floating] | None = None,
    y_val: NDArray[np.floating] | None = None,
) -> list[float]:
    """Seeded MSE training loop; returns the per-epoch training-loss history.

    If a validation set (``x_val``/``y_val``) is supplied, the per-epoch validation loss is
    tracked and the **best-validation** weights are restored into ``model`` at the end (model
    selection / early-stopping-equivalent, CC-4). Without it, the final-epoch weights are kept.

    Determinism: on ``device="cpu"`` the loss trajectory is reproducible for a fixed seed
    (asserted by the torch tier); the CUDA run is seeded but not asserted bitwise (design D6).

    Args:
        model: A model from :func:`build_model`.
        x: ``(n, n_in)`` standardized training features.
        y: ``(n, n_out)`` standardized training targets.
        epochs: Number of full-batch gradient steps.
        seed: Seed applied before training.
        lr: Adam learning rate.
        device: ``"cpu"`` or ``"cuda"``.
        x_val: Optional ``(m, n_in)`` standardized validation features for model selection.
        y_val: Optional ``(m, n_out)`` standardized validation targets.

    Returns:
        The list of per-epoch **training** losses (length ``epochs``).
    """
    import torch

    set_seeds(seed)
    dev = torch.device(device)
    model = model.to(dev)
    xt = torch.as_tensor(np.asarray(x, dtype=np.float32), device=dev)
    yt = torch.as_tensor(np.asarray(y, dtype=np.float32), device=dev)
    # Require a non-empty val set for selection; an empty one would make MSELoss NaN and
    # silently keep the final-epoch weights (best_state never set). Fall back to final weights.
    has_val = x_val is not None and y_val is not None and len(x_val) > 0
    if has_val:
        xv = torch.as_tensor(np.asarray(x_val, dtype=np.float32), device=dev)
        yv = torch.as_tensor(np.asarray(y_val, dtype=np.float32), device=dev)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = torch.nn.MSELoss()
    history: list[float] = []
    best_val = float("inf")
    best_state: dict[str, torch.Tensor] | None = None
    model.train()
    for _ in range(epochs):
        opt.zero_grad()
        loss = loss_fn(model(xt), yt)
        loss.backward()
        opt.step()
        history.append(float(loss.detach().cpu()))
        if has_val:
            model.eval()
            with torch.no_grad():
                v = float(loss_fn(model(xv), yv).cpu())
            model.train()
            if v < best_val:
                best_val = v
                best_state = {
                    k: t.detach().cpu().clone() for k, t in model.state_dict().items()
                }
    if has_val and best_state is not None:
        model.load_state_dict(
            best_state
        )  # restore best-validation weights (model selection)
    return history


def predict(
    model: torch.nn.Module,
    x: NDArray[np.floating],
    *,
    device: str = "cpu",
) -> NDArray[np.floating]:
    """Run a forward pass and return predictions as a numpy array.

    Args:
        model: A trained model.
        x: ``(n, n_in)`` standardized features.
        device: ``"cpu"`` or ``"cuda"``.

    Returns:
        ``(n, n_out)`` standardized predictions (inverse-transform before metrics).
    """
    import torch

    dev = torch.device(device)
    model = model.to(dev)
    model.eval()
    with torch.no_grad():
        xt = torch.as_tensor(np.asarray(x, dtype=np.float32), device=dev)
        return model(xt).cpu().numpy()


def compute_config_resolved(
    y_true: NDArray[np.floating],
    y_pred: NDArray[np.floating],
    config_names: NDArray[Any],
    target_names: list[str],
) -> dict[str, dict[str, float]]:
    """Phase-honest, config-resolved metrics that the waveform-dominated aggregate R² hides.

    The pointwise aggregate R² is mostly the within-beat **waveform** (a smooth periodic shape
    shared by every config), so it overstates the kinematics→force-map skill (CC-4, design D13).
    For each target this reports, grouped by ``config_name`` (pure numpy):

    - ``config_mean_r2`` — R² on the per-configuration **cycle-mean** coefficient (phase
      removed), the NaN sentinel when between-config variance is (near-)zero (``_VARIANCE_EPS``
      floor, consistent with :func:`compute_metrics`). A diagnostic, not the headline skill: it
      divides by the spread of a few held-out cycle means and is strongly seed-dependent; the
      headline is the skill over the phase-only baseline.
    - ``within_config_variance_fraction`` — the fraction of total holdout variance that is
      within-configuration (the waveform), exposing how waveform-driven the aggregate R² is.

    Args:
        y_true: ``(n, n_targets)`` true coefficients (physical units), aligned with ``config_names``.
        y_pred: ``(n, n_targets)`` predictions (physical units).
        config_names: ``(n,)`` configuration name per row.
        target_names: The ``n_targets`` column names.

    Returns:
        ``{name: {"config_mean_r2", "within_config_variance_fraction"}}``.
    """
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    config_names = np.asarray(config_names)
    if y_true.shape[0] == 0:  # parity with compute_metrics (no NaN-with-RuntimeWarning)
        raise ValueError("cannot compute config-resolved metrics on a zero-row array")
    uniq = np.unique(config_names)  # sorted
    row_group = np.searchsorted(uniq, config_names)
    out: dict[str, dict[str, float]] = {}
    for i, name in enumerate(target_names):
        t = y_true[:, i]
        p = y_pred[:, i]
        cm_t = np.array([t[config_names == c].mean() for c in uniq])
        cm_p = np.array([p[config_names == c].mean() for c in uniq])
        # config-to-config R² on the cycle-means (scale-relative sentinel via the shared helper).
        config_mean_r2 = _r2(cm_t, cm_p)
        within = float(np.sum((t - cm_t[row_group]) ** 2))
        total = float(np.sum((t - t.mean()) ** 2))
        # Scale-relative guard, consistent with _r2: a (near-)constant target has no fraction.
        frac = (
            float("nan")
            if total <= _VARIANCE_EPS * float(np.sum(t**2))
            else within / total
        )
        out[name] = {
            "config_mean_r2": config_mean_r2,
            "within_config_variance_fraction": frac,
        }
    return out


def _check_phase(phase: NDArray[np.floating], what: str) -> None:
    """Raise unless every phase is finite and in ``[0, 1)``."""
    if not np.all(np.isfinite(phase)) or np.any((phase < 0.0) | (phase >= 1.0)):
        raise ValueError(f"{what} phase must be finite and in [0, 1)")


def build_phase_only_baseline(
    df: pd.DataFrame,
    query_phase: NDArray[np.floating],
    target_names: list[str] | None = None,
    reference_configs: Sequence[str] | None = None,
) -> tuple[NDArray[np.floating], dict[str, Any]]:
    """Phase-only baseline: the mean training waveform, ignoring the kinematics (design D2).

    For each ``split == "train"`` configuration, each converged beat
    (``wingbeat >= CONVERGED_MIN_WINGBEAT``) is linearly interpolated in phase with period 1
    (a query past the last sample wraps to phase 0); a configuration's curve is the mean of its
    beat curves, and the baseline is the **equal-weight** mean over configurations, whatever
    their row or beat counts. Holdout rows are never used, and input row order does not matter.
    Pure numpy (no torch).

    Args:
        df: Dataset frame carrying ``config_name``, ``split``, ``wingbeat``, ``phase`` and the
            target columns.
        query_phase: ``(n,)`` phases in ``[0, 1)`` to evaluate the baseline at.
        target_names: Target columns (defaults to :data:`TARGET_COLUMNS`).
        reference_configs: An explicit list of reference configurations, used instead of the
            ``split == "train"`` set (the definition then records ``reference_split:
            "explicit"``). Every name must be in ``df`` and appear once. Without it the result
            is bitwise the pre-option baseline.

    Returns:
        ``(predictions, definition)``: an ``(n, n_targets)`` array, and the ``phase_baseline``
        definition block recorded in ``metrics.json``.

    Raises:
        ValueError: If an explicit list is empty, repeats a name or names a configuration
            absent from ``df``; if there is no reference configuration, a beat has fewer than 2 rows or a
            duplicate phase, a reference value is non-finite, or a reference or query phase is
            non-finite or outside ``[0, 1)``.
    """
    names = list(target_names) if target_names is not None else list(TARGET_COLUMNS)
    query = np.asarray(query_phase, dtype=float)
    _check_phase(query, "query")
    if reference_configs is None:
        reference_split = "train"
        chosen = df["split"] == "train"
    else:
        listed = [str(c) for c in reference_configs]
        if not listed:
            raise ValueError("reference_configs is empty")
        repeated = sorted({c for c in listed if listed.count(c) > 1})
        if repeated:
            raise ValueError(f"reference_configs repeats {repeated}")
        absent = sorted(set(listed) - set(df["config_name"].astype(str).unique()))
        if absent:
            raise ValueError(
                f"reference_configs names configuration(s) absent: {absent}"
            )
        reference_split = "explicit"
        chosen = df["config_name"].astype(str).isin(listed)
    ref = df[chosen & (df["wingbeat"] >= CONVERGED_MIN_WINGBEAT)]
    configs = sorted(ref["config_name"].unique())
    if not configs:
        raise ValueError(
            "no reference configuration: the phase-only baseline needs at least one "
            f"split == 'train' config with wingbeat >= {CONVERGED_MIN_WINGBEAT} rows"
        )
    total = np.zeros((query.shape[0], len(names)))
    for config in configs:
        rows = ref[ref["config_name"] == config]
        beats = sorted(rows["wingbeat"].unique())
        config_sum = np.zeros_like(total)
        for beat in beats:
            beat_rows = rows[rows["wingbeat"] == beat]
            label = f"config {config!r} wingbeat {beat}"
            phase = beat_rows["phase"].to_numpy(dtype=float)
            values = beat_rows[names].to_numpy(dtype=float)
            if phase.shape[0] < 2:
                raise ValueError(f"{label} has fewer than 2 rows; cannot interpolate")
            _check_phase(phase, f"{label}: reference")
            if not np.all(np.isfinite(values)):
                raise ValueError(f"{label} has a non-finite reference value")
            order = np.argsort(phase, kind="stable")
            phase = phase[order]
            values = values[order]
            if np.any(np.diff(phase) == 0.0):
                raise ValueError(f"{label} has a duplicate phase")
            for j in range(len(names)):
                config_sum[:, j] += np.interp(query, phase, values[:, j], period=1.0)
        total += config_sum / len(beats)
    definition = {
        "kind": "phase_only_periodic_interpolation",
        "reference_split": reference_split,
        "reference_configs": [str(c) for c in configs],
        "weighting": "equal_per_config_then_beat",
        "converged_min_wingbeat": CONVERGED_MIN_WINGBEAT,
    }
    return total / len(configs), definition


def compute_baseline_skill(
    y_true: NDArray[np.floating],
    y_pred: NDArray[np.floating],
    y_baseline: NDArray[np.floating],
    target_names: list[str],
) -> dict[str, dict[str, float]]:
    """Skill over the phase-only baseline, ``1 - SSE(surrogate)/SSE(baseline)`` (design D1).

    Pooled over rows per target, on the same rows as the pointwise ``per_target`` metrics, so it
    is the MSE ratio. Not clipped: a negative skill means worse than the phase-only baseline.
    When the baseline's SSE is at most ``_VARIANCE_EPS * sum(t**2)`` (it already matches the
    target), skill is the NaN sentinel, serialized ``null``.

    Args:
        y_true: ``(n, n_targets)`` true coefficients (physical units).
        y_pred: ``(n, n_targets)`` surrogate predictions, aligned with ``y_true``.
        y_baseline: ``(n, n_targets)`` phase-only baseline predictions, aligned with ``y_true``.
        target_names: The ``n_targets`` column names.

    Returns:
        ``{name: {"skill", "phase_baseline_rmse", "phase_baseline_r2"}}``.

    Raises:
        ValueError: On zero rows, mismatched shapes, or a ``target_names`` length mismatch.
    """
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    y_baseline = np.asarray(y_baseline, dtype=float)
    if y_pred.shape != y_true.shape or y_baseline.shape != y_true.shape:
        raise ValueError(
            "y_true, y_pred and y_baseline must share shape; got "
            f"{y_true.shape}, {y_pred.shape}, {y_baseline.shape}"
        )
    if y_true.shape[1] != len(target_names):
        raise ValueError(
            f"target_names has {len(target_names)} names but arrays have "
            f"{y_true.shape[1]} columns"
        )
    if y_true.shape[0] == 0:
        raise ValueError("cannot compute skill on a zero-row array")
    out: dict[str, dict[str, float]] = {}
    for i, name in enumerate(target_names):
        t = y_true[:, i]
        sse = float(np.sum((t - y_pred[:, i]) ** 2))
        sse_baseline = float(np.sum((t - y_baseline[:, i]) ** 2))
        skill = (
            float("nan")
            if sse_baseline <= _VARIANCE_EPS * float(np.sum(t**2))
            else 1.0 - sse / sse_baseline
        )
        out[name] = {
            "skill": skill,
            "phase_baseline_rmse": float(np.sqrt(sse_baseline / t.shape[0])),
            "phase_baseline_r2": _r2(t, y_baseline[:, i]),
        }
    return out


# Per-target statistics recorded for every seed of a sweep (design D4).
SEED_SWEEP_STATISTICS = ("skill", "r2", "rmse", "config_mean_r2")


def build_seed_run(
    seed: int,
    val_configs: list[str],
    y_true: NDArray[np.floating],
    y_pred: NDArray[np.floating],
    holdout_df: pd.DataFrame,
    y_baseline: NDArray[np.floating],
    target_names: list[str] | None = None,
) -> dict[str, Any]:
    """One seed's ``seed_sweep.runs`` entry (pure numpy, design D4).

    Uses the same helpers as :func:`build_metrics`, so the primary seed's entry equals the
    top-level ``per_target``, ``config_resolved`` and ``phase_baseline_skill`` values.

    Args:
        seed: The seed this run was trained with.
        val_configs: The validation configurations that seed carved.
        y_true: ``(n, n_targets)`` true holdout coefficients.
        y_pred: ``(n, n_targets)`` this seed's holdout predictions.
        holdout_df: The holdout rows (carries ``config_name``), aligned with ``y_true``.
        y_baseline: ``(n, n_targets)`` phase-only baseline predictions, aligned with ``y_true``.
        target_names: Target column names (defaults to :data:`TARGET_COLUMNS`).

    Returns:
        ``{"seed", "val_configs", "per_target": {name: {skill, r2, rmse, config_mean_r2}}}``.
    """
    names = list(target_names) if target_names is not None else list(TARGET_COLUMNS)
    pointwise = compute_metrics(y_true, y_pred, names)["per_target"]
    resolved = compute_config_resolved(
        y_true, y_pred, holdout_df["config_name"].to_numpy(), names
    )
    skill = compute_baseline_skill(y_true, y_pred, y_baseline, names)
    return {
        "seed": int(seed),
        "val_configs": list(val_configs),
        "per_target": {
            name: {
                "skill": skill[name]["skill"],
                "r2": pointwise[name]["r2"],
                "rmse": pointwise[name]["rmse"],
                "config_mean_r2": resolved[name]["config_mean_r2"],
            }
            for name in names
        },
    }


def summarize_seed_sweep(
    runs: list[dict[str, Any]], primary_seed: int
) -> dict[str, Any]:
    """Assemble the ``seed_sweep`` block: the runs, primary first, and per-target ranges.

    Each range is the NaN-aware min/max of a statistic over **all** seeds, the primary
    included; a statistic that is null (NaN or ``None``) for every seed has a ``None`` range.
    With n = 5 seeds, min/max is reported rather than a spread the sample cannot support.

    Args:
        runs: One :func:`build_seed_run` entry per seed.
        primary_seed: The committed seed; its run is listed first.

    Returns:
        ``{"primary_seed", "seeds", "runs", "range": {name: {stat: {"min", "max"} | None}}}``.

    Raises:
        ValueError: If a seed is repeated or the primary seed has no run.
    """
    seeds = [run["seed"] for run in runs]
    if len(set(seeds)) != len(seeds):
        raise ValueError(f"seed sweep has a repeated seed: {seeds}")
    if primary_seed not in seeds:
        raise ValueError(f"primary seed {primary_seed} has no run in {seeds}")
    ordered = [run for run in runs if run["seed"] == primary_seed]
    ordered += [run for run in runs if run["seed"] != primary_seed]
    value_range: dict[str, dict[str, Any]] = {}
    for name in ordered[0]["per_target"]:
        value_range[name] = {}
        for stat in SEED_SWEEP_STATISTICS:
            values = [run["per_target"][name][stat] for run in ordered]
            finite = [
                float(v) for v in values if v is not None and np.isfinite(float(v))
            ]
            value_range[name][stat] = (
                {"min": min(finite), "max": max(finite)} if finite else None
            )
    return {
        "primary_seed": int(primary_seed),
        "seeds": [run["seed"] for run in ordered],
        "runs": ordered,
        "range": value_range,
    }


def _json_safe(obj: Any) -> Any:
    """Recursively replace non-finite floats with ``None`` (NaN R² sentinel -> JSON null)."""
    if isinstance(obj, dict):
        return {k: _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, float) and not np.isfinite(obj):
        return None
    return obj


def write_json(path: Path | str, payload: dict[str, Any]) -> None:
    """Write a JSON file with NaN/inf coerced to ``null`` and LF newlines (reproducible)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        json.dump(_json_safe(payload), f, indent=2, ensure_ascii=False)


# --- Evaluation, artifacts, provenance, wandb (mostly torch-free) -------------------------


def build_predictions_frame(
    holdout_df: pd.DataFrame,
    y_true: NDArray[np.floating],
    y_pred: NDArray[np.floating],
) -> pd.DataFrame:
    """Assemble the versioned holdout-predictions table for the downstream figure (PR6).

    Args:
        holdout_df: The scored holdout rows (converged beat), carrying the
            :data:`PREDICTION_ID_COLUMNS`. Row order must align with ``y_true``/``y_pred``.
        y_true: ``(n, 6)`` true coefficients (physical units).
        y_pred: ``(n, 6)`` predicted coefficients (physical units, inverse-transformed).

    Returns:
        A frame with ``config_name, time, phase, wingbeat`` plus a ``CF_*_true`` and
        ``CF_*_pred`` column per target.
    """
    out = {col: holdout_df[col].to_numpy() for col in PREDICTION_ID_COLUMNS}
    for i, name in enumerate(TARGET_COLUMNS):
        out[f"{name}_true"] = np.asarray(y_true)[:, i]
        out[f"{name}_pred"] = np.asarray(y_pred)[:, i]
    return pd.DataFrame(out)


def build_metrics(
    y_true: NDArray[np.floating],
    y_pred: NDArray[np.floating],
    holdout_df: pd.DataFrame,
    *,
    target_names: list[str] | None = None,
    inference: dict[str, Any],
    reproducibility: dict[str, Any],
    phase_baseline: tuple[NDArray[np.floating], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Assemble the ``metrics.json`` payload (per-target / aggregate / per-config / + blocks).

    Args:
        y_true: ``(n, n_targets)`` true coefficients (physical units), aligned with ``holdout_df``.
        y_pred: ``(n, n_targets)`` predictions (physical units).
        holdout_df: The scored holdout rows (carries ``config_name`` for the per-config split).
        target_names: Target column names (defaults to :data:`TARGET_COLUMNS`).
        inference: The inference-timing block (``latency_ms``/``throughput_rows_per_s``/basis).
        reproducibility: The reproducibility block (seeds, features, ``bitwise`` scope).
        phase_baseline: ``(predictions, definition)`` from :func:`build_phase_only_baseline`,
            aligned with ``y_true``. When given, a ``phase_baseline_skill`` block is added.

    Returns:
        ``{"per_target", "aggregate", "per_config", "config_resolved", "inference",
        "reproducibility"}``, plus ``"phase_baseline_skill"`` when ``phase_baseline`` is given.
    """
    names = list(target_names) if target_names is not None else list(TARGET_COLUMNS)
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    overall = compute_metrics(y_true, y_pred, names)
    config_names = holdout_df["config_name"].to_numpy()
    per_config: dict[str, Any] = {}
    for cfg in sorted(pd.unique(config_names)):
        mask = config_names == cfg
        per_config[str(cfg)] = compute_metrics(y_true[mask], y_pred[mask], names)
    # Phase-honest config-resolved skill, reported alongside the waveform-dominated aggregate (D13).
    config_resolved = compute_config_resolved(y_true, y_pred, config_names, names)
    metrics: dict[str, Any] = {
        "per_target": overall["per_target"],
        "aggregate": overall["aggregate"],
        "per_config": per_config,
        "config_resolved": config_resolved,
        "inference": dict(inference),
        "reproducibility": dict(reproducibility),
    }
    if phase_baseline is not None:
        y_baseline, definition = phase_baseline
        metrics["phase_baseline_skill"] = {
            "phase_baseline": dict(definition),
            "per_target": compute_baseline_skill(y_true, y_pred, y_baseline, names),
        }
    return metrics


def _library_version(distribution: str) -> str | None:
    """Resolved version of an installed distribution, or ``None`` (no import, no GPU needed)."""
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version(distribution)
    except PackageNotFoundError:
        return None


def build_training_metadata(
    *,
    docker_image_digest: str,
    timestamp: str,
    seeds: dict[str, int | list[int]],
    feature_names: list[str],
    model_architecture: Mapping[str, Any],
    dataset_path: Path | str | None = None,
    dataset_sha256: str | None = None,
) -> dict[str, Any]:
    """Capture training-run provenance (CC-1): pinned digest, timestamp, seeds, lib versions.

    Wraps :func:`capture_surrogate_run_metadata` (which requires a pinned ``sha256:`` digest and
    accepts a caller-supplied timestamp). The seeds, feature list and model architecture are
    added via ``extra`` (top-level), and ``library_versions`` records the resolved ``torch``/``physicsnemo``,
    ``python`` (``platform.python_version()``), ``numpy``, ``pandas`` and ``pyarrow`` versions
    (pyarrow affects the parquet bytes, #130). Package versions are read from installed-package
    metadata (no import) and are ``None`` when not installed, so ``torch``/``physicsnemo`` are
    ``None`` on the CI tier where the ``train`` group is absent. Surrogate records committed
    before the Python data-stack keys existed are not rewritten.

    Args:
        docker_image_digest: Pinned ``sha256:`` image reference (a mutable tag is rejected).
        timestamp: Caller-supplied ISO-8601 timestamp.
        seeds: The run seeds (``{"global": <primary>, "sweep": [<sweep seeds>]}`` from
            :func:`run_training`).
        feature_names: The input feature list.
        model_architecture: The model's full constructor call, from :func:`model_architecture`
            for the input width, hidden width and depth the run's seeds were built with;
            recorded (as a copy) at top level. Required: an unrecorded architecture is #199.
            The parameter shares the module function's name so the keyword matches the JSON
            key; inside this function the name is the mapping, not the function.
        dataset_path: The dataset parquet the run consumed, recorded as ``inputs.file`` /
            ``inputs.hash`` (sha256) so a committed surrogate names the corpus it came from.
        dataset_sha256: The sha256 taken when the dataset was read. When given, the recorded
            ``inputs.hash`` must equal it, so a file rewritten during training is refused
            rather than recorded as the bytes the model trained on.

    Returns:
        The provenance dict with ``seeds``, ``features``, ``model_architecture`` and
        ``library_versions`` at top level, and ``inputs`` when ``dataset_path`` is given.

    Raises:
        FileNotFoundError: If ``dataset_path`` is given but is not a regular file (the base
            capture would otherwise silently record no ``inputs``).
        RuntimeError: If the dataset's sha256 no longer equals ``dataset_sha256``.
    """
    from mosquito_cfd.force_surrogate.sidecar import capture_surrogate_run_metadata

    if dataset_path is not None:
        dataset_path = Path(dataset_path)
        if not dataset_path.is_file():
            kind = "not a regular file" if dataset_path.exists() else "not found"
            raise FileNotFoundError(f"training dataset {kind}: {dataset_path}")
    library_versions = {
        "torch": _library_version("torch"),
        "physicsnemo": _library_version("nvidia-physicsnemo"),
        "python": platform.python_version(),
        "numpy": _library_version("numpy"),
        "pandas": _library_version("pandas"),
        "pyarrow": _library_version("pyarrow"),
    }
    metadata = capture_surrogate_run_metadata(
        docker_image_digest=docker_image_digest,
        inputs_file=dataset_path,
        timestamp=timestamp,
        extra={
            "seeds": dict(seeds),
            "features": list(feature_names),
            "model_architecture": dict(model_architecture),
            "library_versions": library_versions,
        },
    )
    recorded = metadata.get("inputs", {}).get("hash")
    if dataset_sha256 is not None and recorded != dataset_sha256:
        raise RuntimeError(
            f"training dataset {dataset_path} changed after it was loaded: sha256 "
            f"{dataset_sha256} at load, {recorded} at capture"
        )
    return metadata


def log_to_wandb(
    mode: str,
    *,
    project: str,
    run_config: dict[str, Any],
    metrics: dict[str, Any],
) -> None:
    """Log a run to Weights & Biases, gated so it never blocks the committed ``metrics.json``.

    ``mode == "disabled"`` (the CI/rerun default) is a no-op that does **not** import ``wandb``.
    ``mode == "online"`` wraps **both** ``import wandb`` and the init/log call in one
    ``try/except`` so a missing or unreachable wandb (e.g. no login on a CI runner) is logged and
    swallowed — the committed ``metrics.json`` is written from local state regardless (design D7).

    Args:
        mode: ``"disabled"`` or ``"online"``.
        project: wandb project name.
        run_config: Run configuration to attach.
        metrics: Metrics to log.
    """
    if mode == "disabled":
        return
    try:
        import wandb

        wandb.init(project=project, config=run_config, mode="online")
        wandb.log(_json_safe(metrics))
        wandb.finish()
    except Exception as exc:  # noqa: BLE001 - any wandb/import/network failure must not block
        logger.warning(
            "wandb '%s' logging failed (%s); metrics.json is unaffected", mode, exc
        )


def _measure_inference(
    model: torch.nn.Module,
    x: NDArray[np.floating],
    *,
    device: str,
    n_latency: int = 200,
    n_throughput: int = 20,
) -> dict[str, Any]:
    """Measure single-row latency (ms) and batched throughput (rows/s) for the speedup figure.

    On CUDA, kernel launches are asynchronous, so the timed regions are bracketed with
    ``torch.cuda.synchronize()`` (otherwise ``perf_counter`` captures only launch overhead).
    Both numbers are **averaged** (latency over ``n_latency`` single-row passes, throughput over
    ``n_throughput`` full-batch passes), after an un-timed warm-up, so neither is a one-shot
    measurement subject to scheduler jitter. Tensors are placed on-device once so host->device
    transfer and ``model.to`` are not counted in the inference time.
    """
    import time

    import torch

    dev = torch.device(device)
    model = model.to(dev).eval()
    xt = torch.as_tensor(np.asarray(x, dtype=np.float32), device=dev)
    one = xt[:1]
    n = xt.shape[0]

    def _sync() -> None:
        if dev.type == "cuda":
            torch.cuda.synchronize()

    with torch.no_grad():
        for _ in range(10):  # warm up
            model(one)
        _sync()
        t0 = time.perf_counter()
        for _ in range(n_latency):
            model(one)
        _sync()
        latency_ms = (time.perf_counter() - t0) / n_latency * 1.0e3
        _sync()
        t0 = time.perf_counter()
        for _ in range(n_throughput):
            model(xt)
        _sync()
        batch_s = (time.perf_counter() - t0) / n_throughput
    throughput = n / batch_s if batch_s > 0 else float("inf")
    return {
        "latency_ms": float(latency_ms),
        "throughput_rows_per_s": float(throughput),
        "basis": (
            f"mean single-row latency over {n_latency} iters; mean batched throughput over "
            f"{n_throughput} passes of {n} rows on {device}; cuda-synchronized"
        ),
    }


# Default training seed for the surrogate run (recorded in run_metadata; design D6).
DEFAULT_SEED = 1234


@dataclass
class SeedFit:
    """One seed's fitted model and its holdout predictions (the per-seed seam, design D4)."""

    split: SplitAssignment
    model: Any
    feature_std: Standardizer
    target_std: Standardizer
    feature_names: list[str]
    history: list[float]
    x_test: NDArray[np.floating]
    y_pred: NDArray[np.floating]
    val_aggregate: dict[str, Any]


def _fit_one_seed(
    df: pd.DataFrame,
    *,
    seed: int,
    n_val_configs: int,
    epochs: int,
    hidden: int,
    num_layers: int,
    lr: float,
    device: str,
    phase_harmonics: int = 1,
    split: SplitAssignment | None = None,
) -> SeedFit:
    """Carve, standardize, build, train and predict for one seed (torch tier, lazy imports).

    ``run_training`` calls this once per seed; it is module-level so the torch-free tests can
    replace it with a recorder (order and atomicity, design D4). With ``split=None`` the
    validation carve is :func:`make_config_splits`, exactly as before the bench existed; an
    explicit ``split`` (from :func:`fit_seed`) is used verbatim and nothing is re-carved.
    """
    if split is None:
        split = make_config_splits(df, seed=seed, n_val_configs=n_val_configs)

    cfg = df["config_name"].to_numpy()
    train_mask = np.isin(cfg, split.train_configs)
    val_mask = np.isin(cfg, split.val_configs)
    test_mask = np.isin(cfg, split.test_configs)

    x_all, feature_names = build_features(df, phase_harmonics=phase_harmonics)
    feature_std = Standardizer().fit(x_all[train_mask])
    xz = feature_std.transform(x_all)
    y_all = df[TARGET_COLUMNS].to_numpy(dtype=float)
    target_std = Standardizer().fit(y_all[train_mask])
    yz = target_std.transform(y_all)

    model = build_model(
        len(feature_names),
        len(TARGET_COLUMNS),
        seed=seed,
        hidden=hidden,
        num_layers=num_layers,
    )
    # Train with the val set driving best-checkpoint selection (CC-4: val is config-level).
    history = train_model(
        model,
        xz[train_mask],
        yz[train_mask],
        epochs=epochs,
        seed=seed,
        lr=lr,
        device=device,
        x_val=xz[val_mask],
        y_val=yz[val_mask],
    )

    yz_pred = predict(model, xz[test_mask], device=device)
    y_pred = target_std.inverse_transform(yz_pred)

    # Validation generalization of the selected model (the val set is held out of the fit and
    # of the holdout metrics; reported so the carved configs are used, not silently discarded).
    y_val_pred = target_std.inverse_transform(
        predict(model, xz[val_mask], device=device)
    )
    val_aggregate = compute_metrics(y_all[val_mask], y_val_pred, list(TARGET_COLUMNS))[
        "aggregate"
    ]
    return SeedFit(
        split=split,
        model=model,
        feature_std=feature_std,
        target_std=target_std,
        feature_names=list(feature_names),
        history=history,
        x_test=xz[test_mask],
        y_pred=y_pred,
        val_aggregate=val_aggregate,
    )


def _validate_split(df: pd.DataFrame, split: SplitAssignment) -> None:
    """Raise ``ValueError`` unless ``split`` is non-empty, disjoint and present in ``df``."""
    lists = {
        "train": list(split.train_configs),
        "validation": list(split.val_configs),
        "test": list(split.test_configs),
    }
    for label, names in lists.items():
        if not names:
            # An empty validation list would silently skip the best-validation restore.
            raise ValueError(f"split has an empty {label} list: {split}")
    seen: dict[str, str] = {}
    for label, names in lists.items():
        for name in names:
            if name in seen:
                raise ValueError(
                    f"split lists overlap: {name!r} is in both {seen[name]} and {label}"
                )
            seen[name] = label
    present = set(df["config_name"].unique())
    absent = sorted(set(seen) - present)
    if absent:
        raise ValueError(
            f"split names configuration(s) absent from the frame: {absent}"
        )


def fit_seed(
    df: pd.DataFrame,
    split: SplitAssignment,
    *,
    seed: int,
    phase_harmonics: int = 1,
    epochs: int = DEFAULT_EPOCHS,
    hidden: int = DEFAULT_HIDDEN,
    num_layers: int = DEFAULT_NUM_LAYERS,
    lr: float = DEFAULT_LR,
    device: str = "cpu",
) -> SeedFit:
    """Fit one seed of the shipped recipe on a caller-supplied split (the bench's seam).

    The split is validated (non-empty, disjoint, present in ``df``) before anything else, so an
    invalid split raises without importing torch. It is then used verbatim:
    :func:`make_config_splits` is not called. With the split ``make_config_splits`` would carve
    for ``seed``, the model sees exactly what ``run_training`` gives it.

    Args:
        df: The converged-beat frame, in dataset order.
        split: The train / validation / test configuration lists.
        seed: Model and training seed.
        phase_harmonics: Number of phase harmonics in the inputs.
        epochs: Training epochs (full-batch).
        hidden: MLP hidden width.
        num_layers: MLP hidden layers.
        lr: Adam learning rate.
        device: ``"cpu"`` or ``"cuda"``.

    Returns:
        The fitted seed (model, standardisers, feature names, test predictions).

    Raises:
        ValueError: If the split is invalid.
        TypeError: If ``phase_harmonics`` is not an integer.
    """
    _validate_split(df, split)
    phase_harmonics = _validate_phase_harmonics(phase_harmonics)
    return _fit_one_seed(
        df,
        seed=seed,
        n_val_configs=len(split.val_configs),
        epochs=epochs,
        hidden=hidden,
        num_layers=num_layers,
        lr=lr,
        device=device,
        phase_harmonics=phase_harmonics,
        split=split,
    )


def predict_frame(
    fit: SeedFit, frame: pd.DataFrame, *, device: str = "cpu"
) -> NDArray[np.floating]:
    """Predict the six coefficients for arbitrary rows with a fitted seed.

    Builds the features with the fit's own harmonic count (recovered from its
    ``feature_names``), standardises them with the fit's feature standardiser, runs the model
    and returns predictions in coefficient units.

    Args:
        fit: A fitted seed from :func:`fit_seed` (or the trainer's per-seed fit).
        frame: Rows carrying ``stroke_amp_deg``, ``frequency_fstar``, ``pitch_amp_deg`` and
            ``phase``.
        device: ``"cpu"`` or ``"cuda"``.

    Returns:
        ``(len(frame), 6)`` predictions in the order of :data:`TARGET_COLUMNS`.

    Raises:
        ValueError: If ``frame`` lacks a required column or the fit's feature names are
            malformed.
    """
    needed = ["stroke_amp_deg", "frequency_fstar", "pitch_amp_deg", "phase"]
    missing = [c for c in needed if c not in frame.columns]
    if missing:
        raise ValueError(f"frame is missing required column(s) {missing}")
    n_harmonics = phase_harmonics_from_features(fit.feature_names)
    x, _ = build_features(frame, phase_harmonics=n_harmonics)
    yz = predict(fit.model, fit.feature_std.transform(x), device=device)
    return fit.target_std.inverse_transform(yz)


def run_training(
    dataset_path: Path | str,
    out_dir: Path | str,
    *,
    docker_image_digest: str,
    timestamp: str,
    seed: int = DEFAULT_SEED,
    sweep_seeds: Sequence[int] = (),
    epochs: int = DEFAULT_EPOCHS,
    n_val_configs: int = DEFAULT_N_VAL_CONFIGS,
    hidden: int = DEFAULT_HIDDEN,
    num_layers: int = DEFAULT_NUM_LAYERS,
    lr: float = DEFAULT_LR,
    device: str = "cpu",
    wandb_mode: str = "disabled",
    wandb_project: str = "force-surrogate",
    checkpoint_name: str = "surrogate.pt",
    phase_harmonics: int = 1,
) -> dict[str, Any]:
    """Train the PhysicsNeMo surrogate end-to-end and emit the four committed artifacts.

    Consumes **only** the tidy ``dataset.parquet`` (kinematics + phase + coefficients) — no
    plotfiles, fields, DoMINO, or RL (CC-6). Filters to the converged beat, splits at the
    configuration level (CC-4), standardizes on train rows only, trains the PhysicsNeMo
    regressor, evaluates on the holdout configs, and writes ``metrics.json``, the
    holdout-predictions parquet, the model checkpoint, and ``run_metadata.json`` into ``out_dir``.

    Each ``sweep_seeds`` entry is trained after the primary ``seed`` in the same process and
    contributes metrics only (``metrics.json`` ``seed_sweep``); the checkpoint, predictions and
    inference timing are the primary seed's. All four artifacts are written after the last seed
    finishes, so a failure in any seed writes nothing (design D4).

    Torch tier: this drives ``build_model``/``train_model``/``predict`` and ``torch.save`` (lazy
    imports), so it runs on the A5000, not CI.

    Args:
        dataset_path: Path to a corpus's ``dataset.parquet`` (coarse or fine).
        out_dir: Directory to write the four artifacts into.
        docker_image_digest: Pinned ``sha256:`` digest (sourced from the dataset's
            ``run_metadata.json``).
        timestamp: Caller-supplied ISO-8601 timestamp.
        seed: The primary seed (the committed model).
        sweep_seeds: Further seeds trained for metrics only (default none).
        epochs: Training epochs (full-batch).
        n_val_configs: Validation configurations carved from the train pool.
        hidden: MLP hidden width.
        num_layers: MLP hidden layers.
        lr: Adam learning rate.
        device: ``"cpu"`` or ``"cuda"``.
        wandb_mode: ``"disabled"`` (default) or ``"online"``.
        wandb_project: wandb project name.
        checkpoint_name: Filename for the saved checkpoint under ``out_dir``.
        phase_harmonics: Number of phase harmonics in the inputs (default 1, the shipped
            recipe); passed explicitly to every seed's fit.

    Returns:
        A dict of the written artifact paths plus the in-memory ``metrics`` and ``split``.

    Raises:
        ValueError: If a sweep seed equals the primary seed or repeats, or
            ``phase_harmonics`` is below 1 (before anything is read or written).
        TypeError: If ``phase_harmonics`` is not an integer (before anything is read).
    """
    # NOTE: torch is imported lazily (by the per-seed fit and the checkpoint write) so all the
    # pure-pandas validation here — seeds, digest, schema, converged-beat/holdout checks — is
    # reachable and testable without the optional `train` group (design D2).
    from mosquito_cfd.force_surrogate.sidecar import validate_image_digest

    # The harmonic count and the seeds first: nothing is read or created for invalid input.
    phase_harmonics = _validate_phase_harmonics(phase_harmonics)
    sweep = [int(s) for s in sweep_seeds]
    all_seeds = [int(seed), *sweep]
    if any(s < 0 for s in all_seeds):
        raise ValueError(f"seeds must be non-negative (numpy RNG); got {all_seeds}")
    if len(set(all_seeds)) != len(all_seeds):
        raise ValueError(
            f"duplicate seed in primary {seed} + sweep {sweep}: each seed must be distinct"
        )
    dataset_path = Path(dataset_path)
    out_dir = Path(out_dir)
    # Fail fast on a missing/mutable digest *before* paying for the full A5000 training run
    # (a pure regex guard; the same digest is re-validated by build_training_metadata, CC-1).
    validate_image_digest(docker_image_digest)

    # Hash the exact bytes that are parsed, so the provenance names what was trained on.
    dataset_bytes = dataset_path.read_bytes()
    dataset_sha256 = hashlib.sha256(dataset_bytes).hexdigest()
    df = pd.read_parquet(io.BytesIO(dataset_bytes))
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"dataset is missing required column(s) {missing}")
    df, dropped = filter_converged_beat_report_holdout(df)
    holdout_after = set(df.loc[df["split"] == "holdout", "config_name"].unique())
    if dropped and not holdout_after:
        # Distinguish "all holdout configs lost their converged beats" from the genuine
        # "no holdout label" case make_config_splits would otherwise misreport.
        raise ValueError(
            f"all holdout config(s) {dropped} have no converged-beat "
            f"(wingbeat>={CONVERGED_MIN_WINGBEAT}) rows; cannot form the held-out test set "
            "(CC-4) — the configs were labelled holdout but every row is a startup transient"
        )
    if dropped:
        # A holdout config with no converged-beat rows silently vanishes from the eval.
        logger.warning(
            "holdout config(s) %s have no converged-beat (wingbeat>=%d) rows and are absent "
            "from the evaluation; metrics.json covers %d holdout configs",
            dropped,
            CONVERGED_MIN_WINGBEAT,
            len(holdout_after),
        )
    fit_kwargs = {
        "n_val_configs": n_val_configs,
        "epochs": epochs,
        "hidden": hidden,
        "num_layers": num_layers,
        "lr": lr,
        "device": device,
        "phase_harmonics": phase_harmonics,
    }
    # The holdout rows and the phase-only baseline depend on the dataset, not the seed (D2),
    # so a malformed baseline reference fails here, before any seed trains.
    test_configs = sorted(df.loc[df["split"] == "holdout", "config_name"].unique())
    test_mask = np.isin(df["config_name"].to_numpy(), test_configs)
    holdout_df = df[test_mask].reset_index(drop=True)
    y_true = df[TARGET_COLUMNS].to_numpy(dtype=float)[test_mask]
    phase_baseline = build_phase_only_baseline(
        df, holdout_df["phase"].to_numpy(dtype=float), list(TARGET_COLUMNS)
    )

    # The primary (committed) seed first, timed right after it is trained (design D4).
    primary = _fit_one_seed(df, seed=seed, **fit_kwargs)
    split = primary.split
    y_pred = primary.y_pred
    inference = _measure_inference(primary.model, primary.x_test, device=device)
    runs = [
        build_seed_run(
            seed, split.val_configs, y_true, y_pred, holdout_df, phase_baseline[0]
        )
    ]
    # Sweep seeds contribute metrics only; their models are discarded.
    for sweep_seed in sweep:
        fit = _fit_one_seed(df, seed=sweep_seed, **fit_kwargs)
        runs.append(
            build_seed_run(
                sweep_seed,
                fit.split.val_configs,
                y_true,
                fit.y_pred,
                holdout_df,
                phase_baseline[0],
            )
        )

    feature_names = primary.feature_names
    history = primary.history
    reproducibility = {
        "seeds": {"global": seed},
        "features": list(feature_names),
        "bitwise": "cpu_only",
        "deterministic_algorithms": True,
        "device": device,
        "epochs": epochs,
        "final_train_loss": history[-1] if history else None,
        "model_selection": "best_validation_checkpoint",
        "val_configs": list(split.val_configs),
        "val_aggregate": primary.val_aggregate,
    }
    metrics = build_metrics(
        y_true,
        y_pred,
        holdout_df,
        inference=inference,
        reproducibility=reproducibility,
        phase_baseline=phase_baseline,
    )
    metrics["seed_sweep"] = summarize_seed_sweep(runs, seed)
    predictions = build_predictions_frame(holdout_df, y_true, y_pred)
    metadata = build_training_metadata(
        docker_image_digest=docker_image_digest,
        timestamp=timestamp,
        seeds={"global": seed, "sweep": sweep},
        feature_names=list(feature_names),
        model_architecture=model_architecture(
            len(feature_names),
            len(TARGET_COLUMNS),
            hidden=hidden,
            num_layers=num_layers,
        ),
        dataset_path=dataset_path,
        dataset_sha256=dataset_sha256,
    )

    # Every seed has finished: only now is anything written (a failure above writes nothing).
    import torch  # lazy: only the checkpoint write needs it (design D2)

    out_dir.mkdir(parents=True, exist_ok=True)
    metrics_path = out_dir / "metrics.json"
    predictions_path = out_dir / "holdout_predictions.parquet"
    checkpoint_path = out_dir / checkpoint_name
    metadata_path = out_dir / "run_metadata.json"
    write_json(metrics_path, metrics)
    predictions.to_parquet(predictions_path, index=False)
    torch.save(
        {
            "state_dict": primary.model.state_dict(),
            "feature_mean": primary.feature_std.mean_,
            "feature_scale": primary.feature_std.scale_,
            "target_mean": primary.target_std.mean_,
            "target_scale": primary.target_std.scale_,
            "feature_names": list(feature_names),
            "target_names": list(TARGET_COLUMNS),
            "seed": seed,
        },
        checkpoint_path,
    )
    write_json(metadata_path, metadata)

    log_to_wandb(
        wandb_mode,
        project=wandb_project,
        run_config={"seed": seed, "epochs": epochs, "lr": lr, "device": device},
        metrics=metrics,
    )

    return {
        "metrics_path": str(metrics_path),
        "predictions_path": str(predictions_path),
        "checkpoint_path": str(checkpoint_path),
        "metadata_path": str(metadata_path),
        "metrics": metrics,
        "split": split,
    }
