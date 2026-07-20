#!/usr/bin/env python3
"""Align merged routing fingerprints to cds_metadata.tsv row order (F1).

Produces phase0/features/F1.npy with shape (n_metadata_rows, 96). Rows without
a matching routing fingerprint (ineligible or extraction miss) are NaN.

Matching uses coordinate overlap (same logic as 07_package_f1_smoke.py) because
GFF CDS segments use per-exon coords while metadata stores merged spans.
Genome-indexed for Phase 2 scale.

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

from lib.routing_align import build_match_lists  # noqa: E402

LOG = logging.getLogger("align_f1")


def load_metadata_rows(path: Path) -> list[dict]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--routing_dir", type=Path, required=True)
    p.add_argument("--model_name", default="moe_f1_merged")
    p.add_argument("--output", type=Path, default=Path("phase0/features/F1.npy"))
    p.add_argument("--alignment_tsv", type=Path,
                   default=Path("phase0/features/f1_alignment.tsv"))
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    fp_path = args.routing_dir / f"{args.model_name}_fingerprints.npz"
    meta_path = args.routing_dir / f"{args.model_name}_metadata.json"
    if not fp_path.exists() or not meta_path.exists():
        LOG.error("missing merged routing output in %s", args.routing_dir)
        return 1

    fingerprints = np.load(fp_path)["fingerprints"]
    with open(meta_path) as f:
        route_meta = json.load(f)

    cds_rows = load_metadata_rows(args.metadata)
    n = len(cds_rows)
    dim = fingerprints.shape[1] if fingerprints.size else 96
    out = np.full((n, dim), np.nan, dtype=np.float32)

    LOG.info("indexing route meta (%d) by genome; aligning %d CDS rows",
             len(route_meta), n)
    match_lists = build_match_lists(cds_rows, route_meta, log=LOG)

    n_hit = 0
    align_rows: list[dict] = []
    for i, row in enumerate(cds_rows):
        indices = match_lists[i]
        if indices:
            out[i] = fingerprints[indices].mean(axis=0)
            n_hit += 1
            status = "matched"
        else:
            status = "missing"
        align_rows.append({
            "row_index": i,
            "cds_id": row["cds_id"],
            "eligible": row.get("eligible", ""),
            "match_status": status,
            "n_segments_merged": len(indices),
        })

    args.output.parent.mkdir(parents=True, exist_ok=True)
    np.save(args.output, out)

    with open(args.alignment_tsv, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(align_rows[0].keys()), delimiter="\t")
        writer.writeheader()
        writer.writerows(align_rows)

    eligible = sum(1 for r in cds_rows if r.get("eligible") == "True")
    LOG.info("F1 aligned: %d/%d metadata rows matched (%d eligible) → %s",
             n_hit, n, eligible, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
