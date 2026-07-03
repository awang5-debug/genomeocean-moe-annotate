#!/usr/bin/env python3
"""Package MoE routing fingerprint output as schema F1 for the smoke subset.

Reads:
- `phase0/data/smoke_subset.tsv` — 120 entity coordinate keys
- `<routing_dir>/<model_name>_fingerprints.npz` — from eval_routing_fingerprint.py
- `<routing_dir>/<model_name>_metadata.json` — per-gene metadata from same run

Writes:
- `phase0/features/smoke/F1.npy` — shape (N_subset, 96), row order = smoke_subset.tsv
- `phase0/features/smoke/feature_manifest.json` — minimal manifest for F1 smoke
- `phase0/features/smoke/f1_alignment.tsv` — maps entity_id → row index + match status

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

from lib.provenance import utc_now, git_head_sha  # noqa: E402


LOG = logging.getLogger("package_f1")


def _feature_type_match(subset_ft: str, gene_ft: str) -> bool:
    a = subset_ft.upper()
    b = gene_ft.upper()
    if a == "CDS":
        return b == "CDS"
    return a == b


def _intervals_overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    return a_start <= b_end and b_start <= a_end


def match_fingerprint_indices(
    subset_row: dict, metadata: list[dict],
) -> list[int]:
    """Return metadata indices whose coordinates overlap a subset entity."""
    hits: list[int] = []
    s_start = int(subset_row["start"])
    s_end = int(subset_row["end"])
    genome = subset_row["genome_id"]
    for i, m in enumerate(metadata):
        if m.get("genome", "") != genome:
            continue
        if m["contig"] != subset_row["contig_id"]:
            continue
        if m["strand"] != subset_row["strand"]:
            continue
        if not _feature_type_match(
            subset_row.get("gff_feature_type", "CDS"), m.get("feature_type", "CDS"),
        ):
            continue
        g_start = int(m["start"]) + 1
        g_end = int(m["end"])
        if _intervals_overlap(g_start, g_end, s_start, s_end):
            hits.append(i)
    return hits


def load_subset(path: Path) -> list[dict]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--subset", type=Path, default=Path("phase0/data/smoke_subset.tsv"))
    p.add_argument("--routing_dir", type=Path, required=True)
    p.add_argument("--model_name", default="moe_upcycled_smoke")
    p.add_argument("--output_dir", type=Path, default=Path("phase0/features/smoke"))
    p.add_argument("--checkpoint", default="")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    fp_path = args.routing_dir / f"{args.model_name}_fingerprints.npz"
    meta_path = args.routing_dir / f"{args.model_name}_metadata.json"
    if not fp_path.exists() or not meta_path.exists():
        LOG.error("missing routing output in %s (model_name=%s)",
                  args.routing_dir, args.model_name)
        return 1

    fingerprints = np.load(fp_path)["fingerprints"]
    with open(meta_path) as f:
        meta = json.load(f)

    subset = load_subset(args.subset)
    n = len(subset)
    dim = fingerprints.shape[1] if fingerprints.size else 96
    out = np.full((n, dim), np.nan, dtype=np.float32)

    alignment_rows: list[dict] = []
    n_hit = 0
    for i, row in enumerate(subset):
        indices = match_fingerprint_indices(row, meta)
        if indices:
            out[i] = fingerprints[indices].mean(axis=0)
            n_hit += 1
            status = "matched"
            fp_idx = ",".join(str(j) for j in indices)
        else:
            status = "missing"
            fp_idx = ""
        alignment_rows.append({
            "row_index": i,
            "entity_id": row["entity_id"],
            "match_status": status,
            "fingerprint_indices": fp_idx,
            "n_segments_merged": len(indices),
        })

    args.output_dir.mkdir(parents=True, exist_ok=True)
    np.save(args.output_dir / "F1.npy", out)

    with open(args.output_dir / "f1_alignment.tsv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(alignment_rows[0].keys()),
                                delimiter="\t")
        writer.writeheader()
        writer.writerows(alignment_rows)

    manifest = {
        "schema_version": "0.1-smoke",
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(Path(__file__).resolve().parents[2]),
        "n_rows": n,
        "n_matched": n_hit,
        "subset_path": str(args.subset),
        "routing_dir": str(args.routing_dir),
        "checkpoint": args.checkpoint,
        "views": {
            "F1": {
                "description": "Mean router probabilities (smoke subset)",
                "path": str(args.output_dir / "F1.npy"),
                "dtype": "float32",
                "shape": [n, dim],
            }
        },
    }
    with open(args.output_dir / "feature_manifest.json", "w") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")

    LOG.info("F1 smoke: %d/%d matched, shape=%s → %s",
             n_hit, n, out.shape, args.output_dir)
    return 0 if n_hit == n else 2


if __name__ == "__main__":
    raise SystemExit(main())
