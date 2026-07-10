#!/usr/bin/env python3
"""Compute F7 pooling variants from aligned F1_* arrays and shared F5.

Writes F2_* and F7_* for max, meanmax, tertile, slide_max pooling modes.
Baseline mean pooling remains F1/F2/F7 (unchanged).

Requires numpy.
"""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.moe_feature_views import (  # noqa: E402
    POOLING_MODES,
    compute_f7,
    f2_from_f1,
    view_id_for_pooling,
)

LOG = logging.getLogger("pooling_f7")


def atlas_row_indices(metadata: Path) -> list[int]:
    with open(metadata) as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    return [
        i for i, r in enumerate(rows)
        if r.get("eligible") == "True" and r.get("split_random") == "atlas"
    ]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--features-dir", type=Path, default=Path("phase0/features"))
    p.add_argument("--f5", type=Path, default=None)
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--pooling", action="append", default=[],
                   help=f"Pooling mode(s) to compute (default: all non-mean). Choices: {POOLING_MODES}")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    modes = args.pooling or [m for m in POOLING_MODES if m != "mean"]
    f5_path = args.f5 or (args.features_dir / "F5.npy")
    if not f5_path.is_file():
        LOG.error("F5 not found: %s", f5_path)
        return 1
    f5 = np.load(f5_path)
    atlas_idx = atlas_row_indices(args.metadata)

    for mode in modes:
        if mode == "mean":
            continue
        f1_name = "F1" if mode == "mean" else f"F1_{mode}"
        f1_path = args.features_dir / f"{f1_name}.npy"
        if not f1_path.is_file():
            LOG.warning("skip %s — missing %s", view_id_for_pooling(mode), f1_path)
            continue
        f1 = np.load(f1_path)
        if f1.shape[0] != f5.shape[0]:
            LOG.error("row mismatch %s vs F5", f1_path)
            return 1
        f2 = f2_from_f1(f1)
        f2_path = args.features_dir / f"F2_{mode}.npy"
        np.save(f2_path, f2)
        view = view_id_for_pooling(mode)
        f7_path = args.features_dir / f"{view}.npy"
        f7 = compute_f7(f2, f5, atlas_row_indices=atlas_idx or None)
        np.save(f7_path, f7)
        n_ok = int(np.isfinite(f7).all(axis=1).sum())
        LOG.info("%s: %d/%d finite → %s", view, n_ok, f7.shape[0], f7_path)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
