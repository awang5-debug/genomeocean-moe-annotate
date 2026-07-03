#!/usr/bin/env python3
"""Compute F2 (CLR router) from F1 per feature_manifest.md.

F2 applies centered log-ratio transform per layer (8-expert simplex) with
epsilon smoothing, then concatenates layers → same shape as F1.

Requires numpy.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import numpy as np

LOG = logging.getLogger("compute_f2")

EPS = 1e-6


def clr_transform(f1: np.ndarray, n_layers: int = 12, n_experts: int = 8) -> np.ndarray:
    """CLR per layer on (N, n_layers * n_experts) router means."""
    n = f1.shape[0]
    out = np.full_like(f1, np.nan, dtype=np.float32)
    for layer in range(n_layers):
        sl = slice(layer * n_experts, (layer + 1) * n_experts)
        block = f1[:, sl].astype(np.float64)
        valid = np.isfinite(block).all(axis=1)
        if not valid.any():
            continue
        smoothed = np.clip(block[valid], 0.0, None) + EPS
        logp = np.log(smoothed)
        geom = logp.mean(axis=1, keepdims=True)
        out[valid, sl] = (logp - geom).astype(np.float32)
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--f1", type=Path, default=Path("phase0/features/F1.npy"))
    p.add_argument("--output", type=Path, default=Path("phase0/features/F2.npy"))
    p.add_argument("--n_layers", type=int, default=12)
    p.add_argument("--n_experts", type=int, default=8)
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    f1 = np.load(args.f1)
    f2 = clr_transform(f1, args.n_layers, args.n_experts)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    np.save(args.output, f2)
    n_ok = int(np.isfinite(f2).all(axis=1).sum())
    LOG.info("F2: %d/%d finite rows, shape %s → %s", n_ok, f2.shape[0], f2.shape, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
