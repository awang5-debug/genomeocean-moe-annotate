"""Tests for MoE feature view computation (F3/F4/F5)."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.moe_feature_views import (  # noqa: E402
    F4_DIM,
    F9_DIM,
    F5_DIM,
    F9_WINDOW_DIM,
    compute_f9_concat,
    compute_f7,
    f1_from_token_block,
    pair_index,
    views_from_token_block,
)


def test_pair_index_bijection():
    n = 8
    idx = 0
    for a in range(n):
        for b in range(a + 1, n):
            assert pair_index(a, b, n) == idx
            idx += 1
    assert idx == n * (n - 1) // 2


def test_views_from_uniform_routing():
    rng = np.random.default_rng(0)
    L, T, E = 12, 50, 8
    probs = rng.dirichlet(np.ones(E), size=(L, T)).astype(np.float32)
    f1, f3, f4, f5 = views_from_token_block(probs, L, E)
    assert f1.shape == (96,)
    assert f3.shape == (96,)
    assert f4.shape == (F4_DIM,)
    assert f5.shape == (F5_DIM,)
    assert np.isfinite(f1).all()
    assert np.abs(f3.reshape(L, E).sum(axis=1) - 1.0).max() < 1e-5


def test_f1_max_pooling_differs_from_mean():
    rng = np.random.default_rng(1)
    L, T, E = 12, 40, 8
    probs = rng.dirichlet(np.ones(E), size=(L, T)).astype(np.float32)
    f1_mean = f1_from_token_block(probs, L, E, pooling="mean")
    f1_max = f1_from_token_block(probs, L, E, pooling="max")
    assert f1_mean.shape == (96,)
    assert f1_max.shape == (96,)
    assert not np.allclose(f1_mean, f1_max)


def test_f7_concat():
    n = 10
    f2 = np.random.randn(n, 96).astype(np.float32)
    f5 = np.random.randn(n, F5_DIM).astype(np.float32)
    f7 = compute_f7(f2, f5, atlas_row_indices=[0, 1, 2])
    assert f7.shape == (n, 96 + F5_DIM)
    assert np.isfinite(f7).all()


def test_f9_concat():
    n = 12
    f9_300 = np.random.randn(n, F9_WINDOW_DIM).astype(np.float32)
    f9_600 = np.random.randn(n, F9_WINDOW_DIM).astype(np.float32)
    f9_900 = np.random.randn(n, F9_WINDOW_DIM).astype(np.float32)
    f9 = compute_f9_concat(f9_300, f9_600, f9_900, atlas_row_indices=[0, 1, 2, 3])
    assert f9.shape == (n, F9_DIM)
    assert np.isfinite(f9).all()
