#!/usr/bin/env python3
"""Align merged routing fingerprints to cds_metadata.tsv row order (F1).

Produces phase0/features/F1.npy with shape (n_metadata_rows, 96). Rows without
a matching routing fingerprint (ineligible or extraction miss) are NaN.

Matching uses coordinate overlap (same logic as 07_package_f1_smoke.py) because
GFF CDS segments use per-exon coords while metadata stores merged spans.

Requires numpy.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
from pathlib import Path

import numpy as np

LOG = logging.getLogger("align_f1")


def _feature_type_match(a: str, b: str) -> bool:
    return a.upper() == "CDS" and b.upper() == "CDS"


def _intervals_overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    return a_start <= b_end and b_start <= a_end


def match_indices(row: dict, metadata: list[dict]) -> list[int]:
    hits: list[int] = []
    s_start, s_end = int(row["start"]), int(row["end"])
    genome = row["genome_id"]
    for i, m in enumerate(metadata):
        if m.get("genome", "") != genome:
            continue
        if m["contig"] != row["contig_id"] or m["strand"] != row["strand"]:
            continue
        if not _feature_type_match("CDS", m.get("feature_type", "CDS")):
            continue
        g_start = int(m["start"]) + 1
        g_end = int(m["end"])
        if _intervals_overlap(g_start, g_end, s_start, s_end):
            hits.append(i)
    return hits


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

    n_hit = 0
    align_rows: list[dict] = []
    for i, row in enumerate(cds_rows):
        indices = match_indices({
            "genome_id": row["genome_id"],
            "contig_id": row["contig_id"],
            "start": row["start"],
            "end": row["end"],
            "strand": row["strand"],
        }, route_meta)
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
