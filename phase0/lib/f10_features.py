"""F10 likelihood / routing confidence features from F1/F3 (CPU proxy).

Full per-token NLL requires GPU forward pass; routing entropy and Gini
are computed from layer-mean router probabilities (F1) and top-1 histograms (F3).
"""

from __future__ import annotations

import numpy as np

N_LAYERS = 12
N_EXPERTS = 8
F10_COLUMNS = (
    "mean_nll_per_token",
    "routing_entropy_mean",
    "routing_entropy_std",
    "expert_gini_mean",
    "expert_max_frac_mean",
)


def _entropy(p: np.ndarray) -> float:
    p = np.clip(p.astype(np.float64), 1e-12, None)
    p = p / p.sum()
    return float(-np.sum(p * np.log(p)))


def _gini(p: np.ndarray) -> float:
    x = np.sort(np.clip(p.astype(np.float64), 0.0, None))
    if x.sum() <= 0:
        return 0.0
    n = len(x)
    idx = np.arange(1, n + 1)
    return float((2 * np.sum(idx * x) / (n * x.sum())) - (n + 1) / n)


def f10_from_f1_f3(f1: np.ndarray, f3: np.ndarray) -> np.ndarray:
    """Return (n_rows, 5) F10 matrix aligned to feature_manifest.md."""
    n = f1.shape[0]
    out = np.full((n, len(F10_COLUMNS)), np.nan, dtype=np.float32)
    block = N_LAYERS * N_EXPERTS
    if f1.shape[1] < block or f3.shape[1] < block:
        raise ValueError(f"F1/F3 need dim>={block}, got F1={f1.shape} F3={f3.shape}")

    for i in range(n):
        if not (np.isfinite(f1[i, :block]).all() and np.isfinite(f3[i, :block]).all()):
            continue
        f1_layers = f1[i, :block].reshape(N_LAYERS, N_EXPERTS)
        f3_layers = f3[i, :block].reshape(N_LAYERS, N_EXPERTS)
        ent = np.array([_entropy(f1_layers[L]) for L in range(N_LAYERS)])
        gini = np.array([_gini(f3_layers[L]) for L in range(N_LAYERS)])
        max_frac = np.array([float(f3_layers[L].max()) for L in range(N_LAYERS)])
        out[i, 0] = np.nan  # mean_nll_per_token — GPU extraction hook
        out[i, 1] = float(ent.mean())
        out[i, 2] = float(ent.std())
        out[i, 3] = float(gini.mean())
        out[i, 4] = float(max_frac.mean())
    return out
