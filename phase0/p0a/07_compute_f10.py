#!/usr/bin/env python3
"""Compute F10 routing-confidence features from F1 and F3 (CPU).

Columns: mean_nll_per_token (NaN until GPU hook), routing entropy, Gini, max frac.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.f10_features import F10_COLUMNS, f10_from_f1_f3  # noqa: E402

LOG = logging.getLogger("compute_f10")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--f1", type=Path, default=Path("phase0/features/F1.npy"))
    p.add_argument("--f3", type=Path, default=Path("phase0/features/F3.npy"))
    p.add_argument("--output", type=Path, default=Path("phase0/features/F10.npy"))
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    f1 = np.load(args.f1)
    f3 = np.load(args.f3)
    if f1.shape[0] != f3.shape[0]:
        LOG.error("row mismatch F1 %d vs F3 %d", f1.shape[0], f3.shape[0])
        return 1
    f10 = f10_from_f1_f3(f1, f3)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    np.save(args.output, f10)
    n_ok = int(np.isfinite(f10[:, 1]).sum())
    LOG.info("F10: %d/%d rows with routing entropy, shape %s → %s",
             n_ok, f10.shape[0], f10.shape, args.output)
    LOG.info("columns: %s", ", ".join(F10_COLUMNS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
