"""Tests for F10 routing-confidence features."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.f10_features import f10_from_f1_f3  # noqa: E402


def test_f10_shape_and_finite_entropy():
    n = 5
    f1 = np.random.rand(n, 96).astype(np.float32)
    f3 = np.zeros((n, 96), dtype=np.float32)
    for i in range(n):
        h = np.ones(8) / 8
        f3[i, :8] = h
    f10 = f10_from_f1_f3(f1, f3)
    assert f10.shape == (n, 5)
    assert np.isfinite(f10[:, 1]).all()
