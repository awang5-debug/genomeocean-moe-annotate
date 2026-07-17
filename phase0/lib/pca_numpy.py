"""Atlas-only PCA (numpy SVD) — no sklearn dependency."""

from __future__ import annotations

import numpy as np


def pca_fit_atlas(
    mat: np.ndarray,
    atlas_idx: np.ndarray | list[int],
    n_components: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Fit PCA on finite atlas rows; return (mean, components, evr, transformed_all).

    ``components`` has shape (n_components, n_features) — rows are principal axes.
    Transform uses the same mean/axes on all rows; non-finite input rows → NaN out.
    """
    mean, components, evr, out, _ = pca_fit_atlas_with_spectrum(
        mat, atlas_idx, n_components,
    )
    return mean, components, evr, out


def pca_fit_atlas_with_spectrum(
    mat: np.ndarray,
    atlas_idx: np.ndarray | list[int],
    n_components: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Fit PCA and additionally return the complete atlas EVR spectrum."""
    idx = np.asarray(atlas_idx, dtype=int)
    if idx.size == 0:
        raise ValueError("empty atlas_idx for PCA fit")
    atlas = np.asarray(mat[idx], dtype=np.float64)
    ok = np.isfinite(atlas).all(axis=1)
    if not ok.any():
        raise ValueError("no finite atlas rows for PCA fit")
    ref = atlas[ok]
    mean = ref.mean(axis=0)
    x = ref - mean
    # economy SVD
    _, s, vt = np.linalg.svd(x, full_matrices=False)
    k = int(min(n_components, vt.shape[0], ref.shape[0]))
    if k < 1:
        raise ValueError(f"n_components resolved to {k}")
    components = vt[:k]
    total = float((s ** 2).sum()) + 1e-12
    full_evr = (s ** 2) / total
    evr = full_evr[:k]

    out = np.full((mat.shape[0], k), np.nan, dtype=np.float32)
    row_ok = np.isfinite(mat).all(axis=1)
    centered = mat[row_ok].astype(np.float64) - mean
    out[row_ok] = (centered @ components.T).astype(np.float32)
    return (
        mean.astype(np.float64),
        components.astype(np.float64),
        evr.astype(np.float64),
        out,
        full_evr.astype(np.float64),
    )
