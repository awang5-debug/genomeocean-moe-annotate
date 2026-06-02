#!/usr/bin/env python3
"""
Merge forward-strand and reverse-complement routing fingerprints into a
strand-corrected dataset.

Takes:
  - Forward extraction (all genes, forward-strand routing)
  - RC extraction (minus-strand genes only, RC routing)

Produces:
  - Merged: plus-strand genes use forward routing, minus-strand genes use RC routing

Usage:
    python scripts/merge_strand_corrected.py \
        --fwd-fingerprints experiments/results/lr_match/routing_fingerprints/moe_upcycled_fingerprints.npz \
        --fwd-metadata experiments/results/lr_match/routing_fingerprints/moe_upcycled_metadata.json \
        --rc-fingerprints experiments/results/lr_match/routing_fingerprints_rc/moe_upcycled_fingerprints.npz \
        --rc-metadata experiments/results/lr_match/routing_fingerprints_rc/moe_upcycled_metadata.json \
        --output-dir experiments/results/lr_match/routing_fingerprints_strand_corrected
"""

import argparse
import json
import logging
import os

import numpy as np

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fwd-fingerprints", required=True)
    parser.add_argument("--fwd-metadata", required=True)
    parser.add_argument("--rc-fingerprints", required=True)
    parser.add_argument("--rc-metadata", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    # Load forward (all genes)
    fwd_fp = np.load(args.fwd_fingerprints)["fingerprints"]
    with open(args.fwd_metadata) as f:
        fwd_meta = json.load(f)
    logging.info("Forward: %d genes, dim=%d", len(fwd_meta), fwd_fp.shape[1])

    # Load RC (minus-strand genes only)
    rc_fp = np.load(args.rc_fingerprints)["fingerprints"]
    with open(args.rc_metadata) as f:
        rc_meta = json.load(f)
    logging.info("RC: %d minus-strand genes, dim=%d", len(rc_meta), rc_fp.shape[1])

    # Build RC lookup: (genome, contig, start, end) -> index
    rc_lookup = {}
    for i, m in enumerate(rc_meta):
        key = (m["genome"], m["contig"], m["start"], m["end"])
        rc_lookup[key] = i

    # Merge: for each forward gene, use RC fingerprint if minus-strand
    merged_fp = fwd_fp.copy()
    replaced = 0
    missing = 0

    for i, m in enumerate(fwd_meta):
        if m.get("strand") == "-":
            key = (m["genome"], m["contig"], m["start"], m["end"])
            if key in rc_lookup:
                merged_fp[i] = rc_fp[rc_lookup[key]]
                replaced += 1
            else:
                missing += 1

    plus_count = sum(1 for m in fwd_meta if m.get("strand") == "+")
    minus_count = sum(1 for m in fwd_meta if m.get("strand") == "-")

    logging.info("Plus-strand genes (kept forward): %d", plus_count)
    logging.info("Minus-strand genes replaced with RC: %d", replaced)
    if missing:
        logging.warning("Minus-strand genes without RC match: %d", missing)

    # Save
    out_fp = os.path.join(args.output_dir, "moe_upcycled_fingerprints.npz")
    np.savez_compressed(out_fp, fingerprints=merged_fp)
    logging.info("Saved %s", out_fp)

    out_meta = os.path.join(args.output_dir, "moe_upcycled_metadata.json")
    with open(out_meta, "w") as f:
        json.dump(fwd_meta, f, indent=2)
    logging.info("Saved %s (%d entries)", out_meta, len(fwd_meta))


if __name__ == "__main__":
    main()
