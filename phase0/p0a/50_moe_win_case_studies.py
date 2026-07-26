#!/usr/bin/env python3
"""Optional MoE win/harm case studies from joined per-query audit TSV.

Reads ``moe_win_harm_joined_per_query.tsv`` and samples MoE-only / BC3-only
rows for manual review. Does not reverse G1 Fail or lock a product stack.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import random
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("moe_win_case_studies")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument(
        "--joined", type=Path,
        default=Path("phase0/reports/moe_win_harm_joined_per_query.tsv"),
    )
    p.add_argument("--max-cases", type=int, default=40)
    p.add_argument("--seed", type=int, default=20260717)
    p.add_argument(
        "--focus-block", default="F7_pca20|broad|hard",
        help="focus_view|label_field|identity filter (empty = all primary hard·broad)",
    )
    p.add_argument(
        "--output", type=Path,
        default=Path("phase0/reports/moe_win_case_studies.md"),
    )
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if not args.joined.is_file():
        LOG.error("missing joined TSV %s (run 49_moe_win_harm_audit first)", args.joined)
        return 1

    with open(args.joined) as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    if not rows:
        LOG.error("empty joined TSV")
        return 1

    if args.focus_block:
        parts = args.focus_block.split("|")
        if len(parts) == 3:
            view, label, identity = parts
            rows = [
                r for r in rows
                if r.get("focus_view") == view
                and r.get("label_field") == label
                and r.get("identity") == identity
            ]

    moe_only = [r for r in rows if r.get("cell") == "moe_only"]
    bc3_only = [r for r in rows if r.get("cell") == "bc3_only"]
    multi = [r for r in rows if r.get("multi_metric_moe_win") == "1"]

    rng = random.Random(args.seed)
    half = max(1, args.max_cases // 2)
    sample_moe = moe_only[:]
    sample_bc3 = bc3_only[:]
    rng.shuffle(sample_moe)
    rng.shuffle(sample_bc3)
    sample_moe = sample_moe[:half]
    sample_bc3 = sample_bc3[: max(0, args.max_cases - len(sample_moe))]

    cases = []
    for r in sample_moe:
        cases.append({**r, "case_class": "moe_only"})
    for r in sample_bc3:
        cases.append({**r, "case_class": "bc3_only"})

    tsv_path = args.output.with_name(args.output.stem + "_sample.tsv")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if cases:
        fields = list(cases[0].keys())
        with open(tsv_path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
            w.writeheader()
            w.writerows(cases)

    sidecar = {
        "claim": "moe_win_case_studies",
        "exploratory": True,
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "joined_sha256": file_sha256(args.joined),
        "focus_block": args.focus_block,
        "n_moe_only_available": len(moe_only),
        "n_bc3_only_available": len(bc3_only),
        "n_multi_metric_available": len(multi),
        "n_sampled": len(cases),
        "sample_tsv": str(tsv_path),
        "notes": (
            "Manual review only. Neighbor CDS IDs require re-running 08_retrieval "
            "with --export-topk-neighbors if not already present."
        ),
    }
    args.output.with_suffix(".json").write_text(json.dumps(sidecar, indent=2) + "\n")
    lines = [
        "# MoE win/harm case studies (exploratory)",
        "",
        f"**Generated:** {sidecar['generated_utc']}",
        f"**focus:** `{args.focus_block}`",
        "",
        f"Sampled {len(cases)} / max {args.max_cases} "
        f"(moe_only pool={len(moe_only)}, bc3_only pool={len(bc3_only)}, "
        f"multi_metric={len(multi)}).",
        "",
        f"Sample TSV: `{tsv_path}`",
        "",
        "Does not reverse G1 Fail. Does not lock a product stack.",
        "",
    ]
    args.output.write_text("\n".join(lines) + "\n")
    LOG.info("wrote %s n=%d", args.output, len(cases))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
