#!/usr/bin/env python3
"""Compute F9 = standardized concat(F9_300, F9_600, F9_900)."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.moe_feature_views import compute_f9_concat


def _atlas_rows(metadata_tsv: Path) -> np.ndarray:
    idx: list[int] = []
    with open(metadata_tsv) as f:
        for i, row in enumerate(csv.DictReader(f, delimiter="\t")):
            if row.get("split_random") == "atlas" and row.get("eligible") == "True":
                idx.append(i)
    return np.asarray(idx, dtype=int)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--f9-300", type=Path, default=Path("phase0/features/F9_300.npy"))
    p.add_argument("--f9-600", type=Path, default=Path("phase0/features/F9_600.npy"))
    p.add_argument("--f9-900", type=Path, default=Path("phase0/features/F9_900.npy"))
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--output", type=Path, default=Path("phase0/features/F9.npy"))
    args = p.parse_args(argv)

    f9_300 = np.load(args.f9_300)
    f9_600 = np.load(args.f9_600)
    f9_900 = np.load(args.f9_900)
    atlas_idx = _atlas_rows(args.metadata)
    f9 = compute_f9_concat(f9_300, f9_600, f9_900, atlas_idx)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    np.save(args.output, f9)
    finite = int(np.isfinite(f9).all(axis=1).sum())
    print(f"F9: {finite}/{f9.shape[0]} finite rows, shape {f9.shape} -> {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
