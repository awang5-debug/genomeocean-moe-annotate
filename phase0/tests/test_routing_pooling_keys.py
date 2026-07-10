"""Regression tests for routing fingerprint pooling key contract."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "phase0"))
sys.path.insert(0, str(ROOT))

from lib.moe_feature_views import POOLING_F1_NPZ_KEYS, POOLING_MODES_NON_MEAN  # noqa: E402

# Import after path setup
from eval.eval_routing_fingerprint import (  # noqa: E402
    POOLING_SAVE_KEYS,
    _aggregate_gene_views_from_probs,
    aggregate_gene_fingerprints,
)


def test_pooling_npz_keys_central_definition():
    assert POOLING_F1_NPZ_KEYS == (
        "f1_max", "f1_meanmax", "f1_tertile", "f1_slide_max",
    )
    assert len(POOLING_F1_NPZ_KEYS) == len(POOLING_MODES_NON_MEAN)
    assert POOLING_SAVE_KEYS == POOLING_MODES_NON_MEAN


def test_aggregate_gene_views_extras_keys_match_npz_contract():
    rng = np.random.default_rng(0)
    L, T, E = 12, 20, 8
    probs = rng.dirichlet(np.ones(E), size=(L, T)).astype(np.float32)
    _f1, _f3, _f4, _f5, extras = _aggregate_gene_views_from_probs(probs, L, E)
    assert set(extras.keys()) == set(POOLING_F1_NPZ_KEYS)
    for key in POOLING_F1_NPZ_KEYS:
        assert extras[key].shape[0] > 0


def test_aggregate_gene_fingerprints_pooling_out_keys():
    rng = np.random.default_rng(1)
    L, T, E = 12, 30, 8
    full_probs = rng.dirichlet(np.ones(E), size=(L, T)).astype(np.float32)
    coords = [(i * 10, i * 10 + 9) for i in range(T)]
    genes = [{
        "contig": "c1",
        "start": 0,
        "end": 300,
        "strand": "+",
        "feature_type": "CDS",
    }]
    _f1, _f3, _f4, _f5, _f9, pool_out, kept = aggregate_gene_fingerprints(
        coords, full_probs, genes, "c1", min_tokens=3,
    )
    assert len(kept) == 1
    assert set(pool_out.keys()) == set(POOLING_F1_NPZ_KEYS)


def test_dense_aggregate_returns_two_tuple():
    from eval.dense_gene_aggregate import aggregate_gene_dense_embeddings

    emb = np.random.randn(1, 10, 64).astype(np.float32)
    coords = [(i * 10, i * 10 + 9) for i in range(10)]
    genes = [{"contig": "c1", "start": 0, "end": 100, "strand": "+", "feature_type": "CDS"}]
    fps, kept = aggregate_gene_dense_embeddings(coords, emb, genes, "c1", min_tokens=3)
    assert fps.shape == (1, 64)
    assert len(kept) == 1
