#!/usr/bin/env python3
"""Build pre-registered MoE ablation views from F2/F5/F7.

Locked blocks (Phase 1C prereg):

  F7_no_F5       — F2 only (96-d)
  F7_no_F2       — F5 only (716-d)
  F7_drop_F2_L0toL3 — zero F2 layer dims 0–3 (indices 0:32), keep F5
  F7_drop_F2_L8toL11 — zero F2 layer dims 8–11 (indices 64:96), keep F5

Exploratory (``--exploratory-noise``): ``F7_noise_L{k}`` Gaussian noise on one
F2 layer block (σ default 0.1).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.moe_feature_views import (  # noqa: E402
    F5_DIM, N_EXPERTS, N_LAYERS, compute_f7,
)
from lib.provenance import git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("build_ablated_views")

F2_DIM = N_LAYERS * N_EXPERTS  # 96


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _save(
    path: Path, arr: np.ndarray, meta: dict, source_hashes: dict[str, str],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.save(path, arr.astype(np.float32))
    meta = {
        **meta,
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]) or "",
        "output": str(path),
        "shape": list(arr.shape),
        **source_hashes,
    }
    path.with_suffix(".provenance.json").write_text(json.dumps(meta, indent=2) + "\n")
    LOG.info("wrote %s shape=%s", path, arr.shape)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--features-dir", type=Path, default=Path("phase0/features"))
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--exploratory-noise", action="store_true",
                   help="Also write F7_noise_L{0..11} (not confirmatory).")
    p.add_argument("--noise-sigma", type=float, default=0.1)
    p.add_argument("--seed", type=int, default=7)
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    f2_path = args.features_dir / "F2.npy"
    f5_path = args.features_dir / "F5.npy"
    f7_path = args.features_dir / "F7.npy"
    for req in (f2_path, f5_path, f7_path):
        if not req.is_file():
            LOG.error("missing %s", req)
            return 1

    f2 = np.load(f2_path)
    f5 = np.load(f5_path)
    f7 = np.load(f7_path)
    if f2.ndim != 2 or f2.shape[1] != F2_DIM:
        LOG.error("F2 shape %s must be (n, %d)", f2.shape, F2_DIM)
        return 1
    if f5.ndim != 2 or f5.shape[1] != F5_DIM:
        LOG.error("F5 shape %s must be (n, %d)", f5.shape, F5_DIM)
        return 1
    if f2.shape[0] != f5.shape[0]:
        LOG.error("F2/F5 row mismatch: %d != %d", f2.shape[0], f5.shape[0])
        return 1
    if (
        f7.ndim != 2
        or f7.shape != (f2.shape[0], F2_DIM + F5_DIM)
    ):
        LOG.error("F7 shape %s incompatible with F2/F5", f7.shape)
        return 1

    rows = list(csv.DictReader(open(args.metadata), delimiter="\t"))
    if len(rows) != f7.shape[0]:
        LOG.error("metadata rows %d != F7 rows %d", len(rows), f7.shape[0])
        return 1
    # Existing F7.npy is constructed by 07_compute_f7.py with split_random
    # atlas scaling. Validate against that actual contract. Retrieval later
    # re-standardizes each ablation on its evaluation atlas.
    f7_build_atlas_idx = [
        i for i, r in enumerate(rows)
        if r.get("eligible") == "True" and r.get("split_random") == "atlas"
    ]
    if len(f7_build_atlas_idx) < 10:
        LOG.error(
            "too few eligible split_random atlas rows: %d",
            len(f7_build_atlas_idx),
        )
        return 1
    expected_f7 = compute_f7(f2, f5, f7_build_atlas_idx)
    expected_finite = np.isfinite(expected_f7).all(axis=1)
    observed_finite = np.isfinite(f7).all(axis=1)
    finite = expected_finite & observed_finite
    if (
        not np.array_equal(expected_finite, observed_finite)
        or not finite.any()
        or not np.allclose(
        expected_f7[finite], f7[finite], rtol=2e-5, atol=2e-5,
        )
    ):
        max_abs = (
            float(np.max(np.abs(expected_f7[finite] - f7[finite])))
            if finite.any() else float("nan")
        )
        LOG.error(
            "F7 content does not match split_random-atlas standardized "
            "concat(F2,F5); max_abs=%s",
            max_abs,
        )
        return 1
    del expected_f7
    source_hashes = {
        "source_f2_sha256": _file_sha256(f2_path),
        "source_f5_sha256": _file_sha256(f5_path),
        "source_f7_sha256": _file_sha256(f7_path),
        "metadata_sha256": _file_sha256(args.metadata),
        "source_f7_fit_policy": "eligible split_random atlas",
    }

    # Atlas-standardized F7 pieces: rebuild from F2/F5 for no_F5 / no_F2 consistency
    # Using existing F7's leading/trailing splits keeps numerics aligned with mean F7.
    f7_f2 = f7[:, :F2_DIM].copy()
    f7_f5 = f7[:, F2_DIM:].copy()

    _save(args.features_dir / "F7_no_F5.npy", f7_f2, {
        "block_id": "F7_no_F5",
        "definition": "F2 portion of F7 only (drop F5)",
    }, source_hashes)
    _save(args.features_dir / "F7_no_F2.npy", f7_f5, {
        "block_id": "F7_no_F2",
        "definition": "F5 portion of F7 only (drop F2)",
    }, source_hashes)

    drop_early = f7.copy()
    drop_early[:, 0:4 * N_EXPERTS] = 0.0
    _save(args.features_dir / "F7_drop_F2_L0toL3.npy", drop_early, {
        "block_id": "F7_drop_F2_L0toL3",
        "definition": "zero F2 dims layers 0-3 (indices 0:32); F5 unchanged",
        "zero_index_range": [0, 4 * N_EXPERTS],
    }, source_hashes)

    drop_late = f7.copy()
    drop_late[:, 8 * N_EXPERTS:12 * N_EXPERTS] = 0.0
    _save(args.features_dir / "F7_drop_F2_L8toL11.npy", drop_late, {
        "block_id": "F7_drop_F2_L8toL11",
        "definition": "zero F2 dims layers 8-11 (indices 64:96); F5 unchanged",
        "zero_index_range": [8 * N_EXPERTS, 12 * N_EXPERTS],
    }, source_hashes)

    if args.exploratory_noise:
        rng = np.random.default_rng(args.seed)
        for layer in range(N_LAYERS):
            noisy = f7.copy()
            lo = layer * N_EXPERTS
            hi = lo + N_EXPERTS
            mask = np.isfinite(noisy[:, lo:hi]).all(axis=1)
            noise = rng.normal(0.0, args.noise_sigma, size=(int(mask.sum()), N_EXPERTS))
            noisy[mask, lo:hi] = noisy[mask, lo:hi] + noise.astype(np.float32)
            _save(args.features_dir / f"F7_noise_L{layer}.npy", noisy, {
                "block_id": f"F7_noise_L{layer}",
                "definition": f"Gaussian noise σ={args.noise_sigma} on F2 layer {layer}",
                "exploratory": True,
                "seed": args.seed,
            }, source_hashes)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
