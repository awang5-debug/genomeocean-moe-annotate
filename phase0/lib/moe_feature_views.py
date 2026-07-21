"""MoE routing feature views F1–F5 from per-token router probabilities.

Aligned to phase0/schemas/feature_manifest.md §12.

F1: router softmax per layer aggregated over tokens (12×8 = 96 for mean/max)
F3: top-1 expert histogram per layer
F4: top-2 expert-pair histogram per layer
F5: layer-to-layer top-1 transition counts + per-layer top-1 entropy

Phase 1 pooling modes (parameter to views_from_token_block):
  mean, max, meanmax, tertile, slide_max, entropy_weighted
"""

from __future__ import annotations

from typing import Literal

import numpy as np

N_LAYERS = 12
N_EXPERTS = 8
F1_DIM = N_LAYERS * N_EXPERTS
F3_DIM = N_LAYERS * N_EXPERTS
F4_DIM = N_LAYERS * (N_EXPERTS * (N_EXPERTS - 1) // 2)  # 336
F5_TRANSITION_DIM = (N_LAYERS - 1) * N_EXPERTS * N_EXPERTS  # 704
F5_DISAGREE_DIM = N_LAYERS
F5_DIM = F5_TRANSITION_DIM + F5_DISAGREE_DIM  # 716
F9_WINDOW_BP = (300, 600, 900)
F9_WINDOW_DIM = F1_DIM
F9_DIM = len(F9_WINDOW_BP) * F9_WINDOW_DIM  # 288
SLIDE_WINDOW_BP = 300

PoolingMode = Literal["mean", "max", "meanmax", "tertile", "slide_max", "entropy_weighted"]
POOLING_MODES: tuple[str, ...] = (
    "mean", "max", "meanmax", "tertile", "slide_max", "entropy_weighted",
)
POOLING_MODES_NON_MEAN: tuple[str, ...] = tuple(p for p in POOLING_MODES if p != "mean")
# NPZ / feature-matrix keys written by GPU extract and read by merge/align (f1_max, …).
POOLING_F1_NPZ_KEYS: tuple[str, ...] = tuple(f"f1_{p}" for p in POOLING_MODES_NON_MEAN)

# F1 output dimension per pooling mode (before F2 CLR expansion for meanmax/tertile)
F1_DIM_BY_POOLING: dict[str, int] = {
    "mean": F1_DIM,
    "max": F1_DIM,
    "meanmax": F1_DIM * 2,
    "tertile": F1_DIM * 3,
    "slide_max": F1_DIM,
    "entropy_weighted": F1_DIM,
}


def pair_index(a: int, b: int, n_experts: int = N_EXPERTS) -> int:
    """Index of unordered pair (a, b) with a < b in lexicographic pair order."""
    if a > b:
        a, b = b, a
    if a == b:
        raise ValueError(f"pair_index requires distinct experts, got {a},{b}")
    return a * (2 * n_experts - a - 1) // 2 + (b - a - 1)


def f1_dim_for_pooling(pooling: str) -> int:
    if pooling not in F1_DIM_BY_POOLING:
        raise ValueError(f"unknown pooling {pooling!r}; expected one of {POOLING_MODES}")
    return F1_DIM_BY_POOLING[pooling]


def f7_dim_for_pooling(pooling: str) -> int:
    return f1_dim_for_pooling(pooling) + F5_DIM


def _layer_marginals(probs: np.ndarray, pooling: str) -> np.ndarray:
    """Aggregate (T, E) router probs to (E,) or (2E,) per layer."""
    if pooling == "mean":
        return probs.mean(axis=0)
    if pooling == "max":
        return probs.max(axis=0)
    if pooling == "meanmax":
        return np.concatenate([probs.mean(axis=0), probs.max(axis=0)])
    raise ValueError(f"_layer_marginals does not support pooling={pooling!r}")


def _tertile_slices(n_tokens: int) -> list[slice]:
    if n_tokens <= 0:
        return [slice(0, 0)] * 3
    bounds = [0]
    for k in (1, 2, 3):
        bounds.append(int(round(k * n_tokens / 3)))
    return [slice(bounds[i], bounds[i + 1]) for i in range(3)]


def _token_entropy_weights(probs_layer: np.ndarray, eps: float = 1e-12) -> np.ndarray:
    """Soft weights ∝ exp(-H) for each token from one layer's (T, E) router probs."""
    p = np.clip(probs_layer.astype(np.float64), eps, None)
    p = p / p.sum(axis=1, keepdims=True)
    h = -np.sum(p * np.log(p), axis=1)
    w = np.exp(-h)
    s = w.sum()
    if s <= 0:
        return np.full(probs_layer.shape[0], 1.0 / max(probs_layer.shape[0], 1), dtype=np.float64)
    return w / s


def f1_from_token_block(
    token_probs: np.ndarray,
    n_layers: int = N_LAYERS,
    n_experts: int = N_EXPERTS,
    *,
    pooling: PoolingMode = "mean",
    tok_starts: np.ndarray | None = None,
    tok_ends: np.ndarray | None = None,
    gene_start: int | None = None,
    gene_end: int | None = None,
) -> np.ndarray:
    """Compute F1 vector from one gene token routing block."""
    if token_probs.ndim != 3:
        raise ValueError(f"expected 3-D token_probs, got shape {token_probs.shape}")
    L, T, E = token_probs.shape
    if L != n_layers or E != n_experts:
        raise ValueError(
            f"shape mismatch: got ({L},{T},{E}), expected layers={n_layers} experts={n_experts}",
        )
    out_dim = f1_dim_for_pooling(pooling)
    if T == 0:
        return np.zeros(out_dim, dtype=np.float32)

    probs64 = token_probs.astype(np.float64)

    if pooling == "entropy_weighted":
        # Per-layer: weight tokens by routing sharpness (low entropy → higher weight).
        parts: list[np.ndarray] = []
        for layer in range(L):
            w = _token_entropy_weights(probs64[layer])
            parts.append((probs64[layer] * w[:, None]).sum(axis=0))
        return np.concatenate(parts).astype(np.float32)

    if pooling == "tertile":
        parts = []
        for sl in _tertile_slices(T):
            block = probs64[:, sl, :]
            if block.shape[1] == 0:
                parts.append(np.zeros(E, dtype=np.float64))
            else:
                parts.append(block.mean(axis=1).reshape(-1))
        return np.concatenate(parts).astype(np.float32)

    if pooling == "slide_max":
        if (
            tok_starts is None or tok_ends is None
            or gene_start is None or gene_end is None
        ):
            return probs64.mean(axis=1).reshape(-1).astype(np.float32)
        window_means: list[np.ndarray] = []
        step = max(1, SLIDE_WINDOW_BP // 2)
        for w_start in range(gene_start, gene_end + 1, step):
            w_end = min(gene_end, w_start + SLIDE_WINDOW_BP - 1)
            sel = np.where((tok_starts <= w_end) & (tok_ends >= w_start))[0]
            if len(sel) == 0:
                continue
            window_means.append(probs64[:, sel, :].mean(axis=1).reshape(-1))
        if not window_means:
            return probs64.mean(axis=1).reshape(-1).astype(np.float32)
        stacked = np.stack(window_means, axis=0)
        return stacked.max(axis=0).astype(np.float32)

    parts = [_layer_marginals(probs64[layer], pooling) for layer in range(L)]
    return np.concatenate(parts).astype(np.float32)


def views_from_token_block(
    token_probs: np.ndarray,
    n_layers: int = N_LAYERS,
    n_experts: int = N_EXPERTS,
    *,
    pooling: PoolingMode = "mean",
    tok_starts: np.ndarray | None = None,
    tok_ends: np.ndarray | None = None,
    gene_start: int | None = None,
    gene_end: int | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute F1, F3, F4, F5 for one gene from token routing block."""
    if token_probs.ndim != 3:
        raise ValueError(f"expected 3-D token_probs, got shape {token_probs.shape}")
    L, T, E = token_probs.shape
    if L != n_layers or E != n_experts:
        raise ValueError(f"shape mismatch: got ({L},{T},{E}), expected layers={n_layers} experts={n_experts}")

    f1_dim = f1_dim_for_pooling(pooling)
    if T == 0:
        z1 = np.zeros(f1_dim, dtype=np.float32)
        z3 = np.zeros(n_layers * n_experts, dtype=np.float32)
        z4 = np.zeros(n_layers * (n_experts * (n_experts - 1) // 2), dtype=np.float32)
        z5 = np.zeros(F5_DIM, dtype=np.float32)
        return z1, z3, z4, z5

    f1 = f1_from_token_block(
        token_probs, n_layers, n_experts,
        pooling=pooling,
        tok_starts=tok_starts,
        tok_ends=tok_ends,
        gene_start=gene_start,
        gene_end=gene_end,
    )

    f3_parts: list[np.ndarray] = []
    f4_parts: list[np.ndarray] = []
    top1_seq = np.zeros((T, L), dtype=np.int32)
    n_pairs = n_experts * (n_experts - 1) // 2

    for layer in range(L):
        probs = token_probs[layer].astype(np.float64)
        top1 = probs.argmax(axis=1)
        top1_seq[:, layer] = top1
        hist = np.bincount(top1, minlength=n_experts).astype(np.float64) / T
        f3_parts.append(hist)
        pair_hist = np.zeros(n_pairs, dtype=np.float64)
        top2 = np.argsort(probs, axis=1)[:, -2:]
        for t in range(T):
            a, b = int(top2[t, 0]), int(top2[t, 1])
            if a > b:
                a, b = b, a
            pair_hist[pair_index(a, b, n_experts)] += 1.0
        pair_hist /= T
        f4_parts.append(pair_hist)

    trans = np.zeros((L - 1) * n_experts * n_experts, dtype=np.float64)
    for t in range(T):
        for layer in range(L - 1):
            a = int(top1_seq[t, layer])
            b = int(top1_seq[t, layer + 1])
            trans[layer * n_experts * n_experts + a * n_experts + b] += 1.0
    trans /= T

    disagree = np.zeros(L, dtype=np.float64)
    for layer in range(L):
        h = f3_parts[layer] + 1e-12
        disagree[layer] = -float(np.sum(h * np.log(h)))

    f3 = np.concatenate(f3_parts).astype(np.float32)
    f4 = np.concatenate(f4_parts).astype(np.float32)
    f5 = np.concatenate([trans, disagree]).astype(np.float32)
    return f1, f3, f4, f5


def standardize_fit_transform_rows(
    mat: np.ndarray,
    atlas_row_indices: np.ndarray | list[int],
) -> np.ndarray:
    """Per-dimension standardize using atlas rows only; NaN rows stay NaN."""
    out = mat.astype(np.float64, copy=True)
    atlas = mat[np.asarray(atlas_row_indices, dtype=int)]
    valid = np.isfinite(atlas).all(axis=1)
    if not valid.any():
        return mat.astype(np.float32)
    ref = atlas[valid]
    mean = ref.mean(axis=0)
    std = ref.std(axis=0)
    std = np.where(std < 1e-8, 1.0, std)
    row_valid = np.isfinite(out).all(axis=1)
    out[row_valid] = (out[row_valid] - mean) / std
    return out.astype(np.float32)


def compute_f7(
    f2: np.ndarray,
    f5: np.ndarray,
    atlas_row_indices: np.ndarray | list[int] | None = None,
) -> np.ndarray:
    """F7 = standardized concat(F2, F5) per feature_manifest.md."""
    if f2.shape[0] != f5.shape[0]:
        raise ValueError(f"F2 rows {f2.shape[0]} != F5 rows {f5.shape[0]}")
    if f5.shape[1] != F5_DIM:
        raise ValueError(f"F5 dim {f5.shape[1]} != expected {F5_DIM}")
    if atlas_row_indices is not None:
        f2s = standardize_fit_transform_rows(f2, atlas_row_indices)
        f5s = standardize_fit_transform_rows(f5, atlas_row_indices)
    else:
        f2s = f2.astype(np.float32)
        f5s = f5.astype(np.float32)
    out = np.full((f2.shape[0], f2.shape[1] + f5.shape[1]), np.nan, dtype=np.float32)
    ok = np.isfinite(f2s).all(axis=1) & np.isfinite(f5s).all(axis=1)
    out[ok] = np.concatenate([f2s[ok], f5s[ok]], axis=1)
    return out


def compute_f9_concat(
    f9_300: np.ndarray,
    f9_600: np.ndarray,
    f9_900: np.ndarray,
    atlas_row_indices: np.ndarray | list[int] | None = None,
) -> np.ndarray:
    """F9 = standardized concat(F9_300, F9_600, F9_900)."""
    for name, arr in (("F9_300", f9_300), ("F9_600", f9_600), ("F9_900", f9_900)):
        if arr.ndim != 2 or arr.shape[1] != F9_WINDOW_DIM:
            raise ValueError(f"{name} shape {arr.shape} != (n_rows, {F9_WINDOW_DIM})")
    n_rows = f9_300.shape[0]
    if f9_600.shape[0] != n_rows or f9_900.shape[0] != n_rows:
        raise ValueError("F9_* row counts mismatch")

    mats = [f9_300.astype(np.float32), f9_600.astype(np.float32), f9_900.astype(np.float32)]
    if atlas_row_indices is not None:
        mats = [standardize_fit_transform_rows(m, atlas_row_indices) for m in mats]

    out = np.full((n_rows, F9_DIM), np.nan, dtype=np.float32)
    ok = (
        np.isfinite(mats[0]).all(axis=1)
        & np.isfinite(mats[1]).all(axis=1)
        & np.isfinite(mats[2]).all(axis=1)
    )
    out[ok] = np.concatenate([mats[0][ok], mats[1][ok], mats[2][ok]], axis=1)
    return out


def f2_from_f1(
    f1: np.ndarray,
    n_layers: int = N_LAYERS,
    n_experts: int = N_EXPERTS,
    eps: float = 1e-6,
) -> np.ndarray:
    """CLR per layer on each contiguous (n_layers * n_experts) block in F1."""
    block_dim = n_layers * n_experts
    if f1.shape[1] % block_dim != 0:
        raise ValueError(f"F1 dim {f1.shape[1]} not divisible by block {block_dim}")
    n_blocks = f1.shape[1] // block_dim
    if n_blocks == 1:
        return _clr_transform_block(f1, n_layers, n_experts, eps)
    parts = [
        _clr_transform_block(f1[:, b * block_dim:(b + 1) * block_dim], n_layers, n_experts, eps)
        for b in range(n_blocks)
    ]
    return np.concatenate(parts, axis=1)


def _clr_transform_block(
    f1: np.ndarray,
    n_layers: int,
    n_experts: int,
    eps: float,
) -> np.ndarray:
    n = f1.shape[0]
    out = np.full_like(f1, np.nan, dtype=np.float32)
    for layer in range(n_layers):
        sl = slice(layer * n_experts, (layer + 1) * n_experts)
        block = f1[:, sl].astype(np.float64)
        valid = np.isfinite(block).all(axis=1)
        if not valid.any():
            continue
        smoothed = np.clip(block[valid], 0.0, None) + eps
        logp = np.log(smoothed)
        geom = logp.mean(axis=1, keepdims=True)
        out[valid, sl] = (logp - geom).astype(np.float32)
    return out


def view_id_for_pooling(pooling: str) -> str:
    """MoE feature view name for F7 variant (mean → F7)."""
    if pooling == "mean":
        return "F7"
    return f"F7_{pooling}"
