#!/usr/bin/env python3
"""Align merged routing shards to cds_metadata.tsv for F1/F3/F4/F5/F9_*.

Reuses genome-indexed coordinate overlap matching (lib.routing_align).
Writes phase0/features/{F1,F3,F4,F5}.npy (F1 only if --write-f1).
Match lists are computed once and reused across views.

Requires numpy.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.moe_feature_views import POOLING_F1_NPZ_KEYS  # noqa: E402
from lib.routing_align import build_match_lists  # noqa: E402

LOG = logging.getLogger("align_moe")

VIEW_KEYS = ("fingerprints", "f3", "f4", "f5", "f9_300", "f9_600", "f9_900")
OUT_NAMES = ("F1", "F3", "F4", "F5", "F9_300", "F9_600", "F9_900")
POOLING_VIEW_KEYS = POOLING_F1_NPZ_KEYS
POOLING_OUT_NAMES = tuple(k.replace("f1_", "F1_", 1) for k in POOLING_F1_NPZ_KEYS)


def align_view_with_matches(
    match_lists: list[list[int]],
    route_arr: np.ndarray,
) -> np.ndarray:
    n = len(match_lists)
    dim = route_arr.shape[1] if route_arr.size else 0
    out = np.full((n, dim), np.nan, dtype=np.float32)
    n_hit = 0
    for i, indices in enumerate(match_lists):
        if indices:
            out[i] = route_arr[indices].mean(axis=0)
            n_hit += 1
    LOG.info("  aligned %d/%d rows, dim=%d", n_hit, n, dim)
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--routing_dir", type=Path, required=True)
    p.add_argument("--model_name", default="moe_f1_merged")
    p.add_argument("--output-dir", type=Path, default=Path("phase0/features"))
    p.add_argument("--write-f1", action="store_true",
                   help="Write F1.npy (skip if F1 already aligned separately).")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    fp_path = args.routing_dir / f"{args.model_name}_fingerprints.npz"
    meta_path = args.routing_dir / f"{args.model_name}_metadata.json"
    if not fp_path.exists() or not meta_path.exists():
        LOG.error("missing merged routing output in %s", args.routing_dir)
        return 1

    with np.load(fp_path) as z:
        arrays = {k: z[k] for k in VIEW_KEYS if k in z.files}
        for pk in POOLING_VIEW_KEYS:
            if pk in z.files:
                arrays[pk] = z[pk]
    if "fingerprints" not in arrays:
        LOG.error("NPZ missing fingerprints key: %s", fp_path)
        return 1

    with open(meta_path) as f:
        route_meta = json.load(f)

    with open(args.metadata) as f:
        cds_rows = list(csv.DictReader(f, delimiter="\t"))

    LOG.info(
        "indexing route meta (%d) by genome; matching %d CDS rows once",
        len(route_meta), len(cds_rows),
    )
    match_lists = build_match_lists(cds_rows, route_meta, log=LOG)

    args.output_dir.mkdir(parents=True, exist_ok=True)

    for key, out_name in zip(VIEW_KEYS, OUT_NAMES):
        if key not in arrays:
            LOG.warning("skip %s — not in shard NPZ (re-run GPU extraction)", out_name)
            continue
        if out_name == "F1" and not args.write_f1:
            LOG.info("skip F1 (use --write-f1 to overwrite)")
            continue
        LOG.info("align %s", out_name)
        aligned = align_view_with_matches(match_lists, arrays[key])
        out_path = args.output_dir / f"{out_name}.npy"
        np.save(out_path, aligned)

    for key, out_name in zip(POOLING_VIEW_KEYS, POOLING_OUT_NAMES):
        if key not in arrays:
            continue
        LOG.info("align %s", out_name)
        aligned = align_view_with_matches(match_lists, arrays[key])
        np.save(args.output_dir / f"{out_name}.npy", aligned)

    if "f3" not in arrays:
        LOG.warning(
            "Shards lack f3/f4/f5 — run GPU re-extraction with updated "
            "eval_routing_fingerprint.py, then re-merge."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
