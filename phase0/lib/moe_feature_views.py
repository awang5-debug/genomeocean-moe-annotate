"""MoE routing feature views F1–F5 from per-token router probabilities.

Aligned to phase0/schemas/feature_manifest.md §12.

F1: mean router softmax per layer (12×8 = 96)
F3: top-1 expert histogram per layer (mean over tokens)
F4: top-2 expert-pair histogram per layer (28 pairs × 12 = 336)
F5: layer-to-layer top-1 transition counts (11×64) + per-layer top-1 entropy (12)
"""

from __future__ import annotations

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


def pair_index(a: int, b: int, n_experts: int = N_EXPERTS) -> int:
    """Index of unordered pair (a, b) with a < b in lexicographic pair order."""
    if a > b:
        a, b = b, a
    if a == b:
        raise ValueError(f"pair_index requires distinct experts, got {a},{b}")
    return a * (2 * n_experts - a - 1) // 2 + (b - a - 1)


def views_from_token_block(
    token_probs: np.ndarray,
    n_layers: int = N_LAYERS,
    n_experts: int = N_EXPERTS,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute F1, F3, F4, F5 for one gene from token routing block.

    Args:
        token_probs: (n_layers, n_tokens, n_experts) router softmax probs.

    Returns:
        f1 (96,), f3 (96,), f4 (336,), f5 (716,) float32 vectors.
    """
    if token_probs.ndim != 3:
        raise ValueError(f"expected 3-D token_probs, got shape {token_probs.shape}")
    L, T, E = token_probs.shape
    if L != n_layers or E != n_experts:
        raise ValueError(f"shape mismatch: got ({L},{T},{E}), expected layers={n_layers} experts={n_experts}")
    if T == 0:
        z1 = np.zeros(n_layers * n_experts, dtype=np.float32)
        z3 = np.zeros(n_layers * n_experts, dtype=np.float32)
        z4 = np.zeros(n_layers * (n_experts * (n_experts - 1) // 2), dtype=np.float32)
        z5 = np.zeros(F5_DIM, dtype=np.float32)
        return z1, z3, z4, z5

    f1_parts: list[np.ndarray] = []
    f3_parts: list[np.ndarray] = []
    f4_parts: list[np.ndarray] = []
    top1_seq = np.zeros((T, L), dtype=np.int32)

    n_pairs = n_experts * (n_experts - 1) // 2

    for layer in range(L):
        probs = token_probs[layer].astype(np.float64)  # (T, E)
        f1_parts.append(probs.mean(axis=0))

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

    f1 = np.concatenate(f1_parts).astype(np.float32)
    f3 = np.concatenate(f3_parts).astype(np.float32)
    f4 = np.concatenate(f4_parts).astype(np.float32)
    f5 = np.concatenate([trans, disagree]).astype(np.float32)
    return f1, f3, f4, f5


def f1_from_token_block(
    token_probs: np.ndarray,
    n_layers: int = N_LAYERS,
    n_experts: int = N_EXPERTS,
) -> np.ndarray:
    """Compute F1-only vector from one gene token routing block."""
    if token_probs.ndim != 3:
        raise ValueError(f"expected 3-D token_probs, got shape {token_probs.shape}")
    L, T, E = token_probs.shape
    if L != n_layers or E != n_experts:
        raise ValueError(
            f"shape mismatch: got ({L},{T},{E}), expected layers={n_layers} experts={n_experts}",
        )
    if T == 0:
        return np.zeros(n_layers * n_experts, dtype=np.float32)
    return token_probs.astype(np.float64).mean(axis=1).reshape(-1).astype(np.float32)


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
    if f2.shape[1] != N_LAYERS * N_EXPERTS:
        raise ValueError(f"F2 dim {f2.shape[1]} != expected {N_LAYERS * N_EXPERTS}")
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
