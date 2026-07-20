#!/usr/bin/env python3
"""Export formal DIAMOND gap query IDs for MoE/BC3 gap-arm retrieval."""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("export_diamond_gaps")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--diamond-per-query", type=Path, required=True)
    p.add_argument(
        "--output", type=Path, required=True,
        help="TSV with cds_id (+ genome_id) for --query-ids-file",
    )
    p.add_argument(
        "--gap-column", default="is_gap",
        help="Column marking formal gaps (default is_gap)",
    )
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if not args.diamond_per_query.is_file():
        LOG.error("missing %s", args.diamond_per_query)
        return 1

    with open(args.diamond_per_query) as f:
        rows = list(csv.DictReader(f, delimiter="\t"))

    gaps = []
    for r in rows:
        flag = r.get(args.gap_column, "").lower()
        if flag not in {"1", "true", "yes"}:
            continue
        qid = (r.get("query_cds_id") or r.get("cds_id") or "").strip()
        if not qid:
            continue
        gaps.append({
            "cds_id": qid,
            "genome_id": r.get("genome_id", ""),
            "is_gap": "1",
        })

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["cds_id", "genome_id", "is_gap"], delimiter="\t")
        w.writeheader()
        w.writerows(gaps)

    side = {
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "diamond_per_query_sha256": file_sha256(args.diamond_per_query),
        "n_rows": len(rows),
        "n_gap": len(gaps),
        "n_genomes": len({g["genome_id"] for g in gaps if g["genome_id"]}),
        "output_sha256": file_sha256(args.output),
    }
    args.output.with_suffix(".provenance.json").write_text(
        json.dumps(side, indent=2) + "\n"
    )
    LOG.info("wrote %s n_gap=%d genomes=%s", args.output, len(gaps), side["n_genomes"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
