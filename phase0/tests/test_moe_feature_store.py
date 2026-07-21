"""Regression tests for MoEFeatures pooling-view lookup."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.moe_feature_store import MoEFeatures  # noqa: E402


def test_matrix_finds_pooling_views_case_insensitive(tmp_path: Path) -> None:
    n, d = 5, 96 + 716
    f2 = np.ones((n, 96), dtype=np.float32)
    for name in ("F7_max", "F7_meanmax", "F7_tertile", "F7_slide_max", "F7_entropy_weighted"):
        np.save(tmp_path / f"{name}.npy", np.ones((n, d), dtype=np.float32))
    np.save(tmp_path / "F2.npy", f2)
    np.save(tmp_path / "F7.npy", np.ones((n, d), dtype=np.float32))

    moe = MoEFeatures.load(tmp_path, n_rows=n)
    for name in ("F7_max", "F7_meanmax", "F7_tertile", "F7_slide_max", "F7_entropy_weighted"):
        assert name in moe.available_moe_views()
        mat = moe.matrix(name)
        assert mat.shape == (n, d)
        # Uppercase lookup must also work (historical bug: F7_TERTILE missed).
        assert moe.matrix(name.upper()).shape == (n, d)


def test_matrix_missing_pooling_raises() -> None:
    moe = MoEFeatures(f2=np.ones((3, 96), dtype=np.float32))
    try:
        moe.matrix("F7_tertile")
        assert False, "expected ValueError"
    except ValueError:
        pass
