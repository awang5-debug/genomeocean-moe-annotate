#!/usr/bin/env python3
"""Classify DIAMOND post-mask shortfalls for Phase 2 coverage diagnostics."""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from collections import Counter
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.phase2_annotator_config import TOPK  # noqa: E402
from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("diamond_coverage")


def classify_row(row: dict[str, str], topk: int, *, max_target_seqs: int | None = None) -> str:
    n_raw = int(float(row.get("n_raw_hits", row.get("n_raw_targets", "0") or 0)))
    n_post = int(float(row.get("n_postmask_neighbors", "0") or 0))
    n_excl = int(float(row.get("n_excluded", "0") or 0))
    if n_raw <= 0 and n_post <= 0:
        return "no_raw_alignment"
    if (
        max_target_seqs is not None
        and n_raw >= max_target_seqs
        and n_post < topk
    ):
        return "max_target_seqs_saturation"
    if n_post >= topk:
        return "adequate_topk"
    if n_excl > 0 and n_post < topk:
        return "identity_mask_shortfall"
    if 0 < n_post < topk:
        return "fewer_than_k_retained"
    return "other_shortfall"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--diamond-per-query", type=Path, required=True)
    p.add_argument("--topk", type=int, default=TOPK)
    p.add_argument(
        "--max-target-seqs", type=int, default=1000,
        help="DIAMOND --max-target-seqs used for the search (saturation class)",
    )
    p.add_argument("--metadata", type=Path, default=None)
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/diamond_coverage_diagnostics.md"))
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if not args.diamond_per_query.is_file():
        LOG.error("missing %s", args.diamond_per_query)
        return 1

    with open(args.diamond_per_query) as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    meta = {}
    if args.metadata and args.metadata.is_file():
        with open(args.metadata) as f:
            meta = {r["cds_id"]: r for r in csv.DictReader(f, delimiter="\t")}

    classes = Counter()
    by_genome = Counter()
    classified = []
    for row in rows:
        cls = classify_row(row, args.topk, max_target_seqs=args.max_target_seqs)
        classes[cls] += 1
        qid = row.get("query_cds_id", row.get("cds_id", ""))
        genome = meta.get(qid, {}).get("genome_id", row.get("genome_id", ""))
        if genome:
            by_genome[f"{genome}|{cls}"] += 1
        classified.append({**row, "coverage_class": cls, "genome_id": genome})

    tsv_path = args.output.with_name(args.output.stem + "_per_query.tsv")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if classified:
        fields = list(classified[0].keys())
        with open(tsv_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
            writer.writeheader()
            writer.writerows(classified)

    sidecar = {
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "diamond_per_query_sha256": file_sha256(args.diamond_per_query),
        "topk": args.topk,
        "max_target_seqs": args.max_target_seqs,
        "n": len(rows),
        "class_counts": dict(classes),
        "per_query_tsv": str(tsv_path),
    }
    args.output.with_suffix(".json").write_text(json.dumps(sidecar, indent=2) + "\n")
    lines = [
        "# DIAMOND coverage diagnostics (Phase 2)",
        "",
        f"n={len(rows)} topk={args.topk}",
        "",
        "| class | n |",
        "|-------|--:|",
    ]
    for k, v in sorted(classes.items()):
        lines.append(f"| `{k}` | {v} |")
    args.output.write_text("\n".join(lines) + "\n")
    LOG.info("wrote %s", args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
