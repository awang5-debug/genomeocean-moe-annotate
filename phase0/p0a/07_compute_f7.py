#!/usr/bin/env python3
"""Compute F7 = standardized concat(F2, F5) per feature_manifest.md.

Scalers fit on atlas-split rows only (split_random=atlas, eligible=True).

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

from lib.moe_feature_views import compute_f7  # noqa: E402

LOG = logging.getLogger("compute_f7")


def atlas_row_indices(metadata: Path) -> list[int]:
    with open(metadata) as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    return [
        i for i, r in enumerate(rows)
        if r.get("eligible") == "True" and r.get("split_random") == "atlas"
    ]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--f2", type=Path, default=Path("phase0/features/F2.npy"))
    p.add_argument("--f5", type=Path, default=Path("phase0/features/F5.npy"))
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--output", type=Path, default=Path("phase0/features/F7.npy"))
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if not args.f5.is_file():
        LOG.error("F5 not found: %s (run GPU re-extraction + align first)", args.f5)
        return 1

    f2 = np.load(args.f2)
    f5 = np.load(args.f5)
    if f2.shape[0] != f5.shape[0]:
        LOG.error("F2/F5 row mismatch: %d vs %d", f2.shape[0], f5.shape[0])
        return 1

    atlas_idx = atlas_row_indices(args.metadata)
    if not atlas_idx:
        LOG.warning("no atlas rows — F7 without atlas-fit standardization")
        f7 = compute_f7(f2, f5, atlas_row_indices=None)
    else:
        f7 = compute_f7(f2, f5, atlas_row_indices=atlas_idx)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    np.save(args.output, f7)
    n_ok = int(np.isfinite(f7).all(axis=1).sum())
    LOG.info("F7: %d/%d finite rows, shape %s → %s", n_ok, f7.shape[0], f7.shape, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
