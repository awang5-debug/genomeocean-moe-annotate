#!/usr/bin/env python3
"""Summarize MoE vs composition at hard / very_hard identity (fair comparison)."""

from __future__ import annotations

import argparse
import csv
import logging
from pathlib import Path

LOG = logging.getLogger("moe_hard_summary")


def load_rows(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    dedup: dict[tuple[str, ...], dict[str, str]] = {}
    for r in rows:
        key = (
            r.get("feature_view", ""),
            r.get("baseline_name", ""),
            r.get("split_policy", ""),
            r.get("identity_setting", ""),
            r.get("metric_name", ""),
            r.get("topk", ""),
        )
        if key in dedup and dedup[key].get("value") != r.get("value"):
            raise ValueError(f"inconsistent duplicate metric row for key={key}")
        dedup[key] = r
    return list(dedup.values())


def pivot(rows: list[dict[str, str]], split: str, identity: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for r in rows:
        if r.get("split_policy") != split:
            continue
        if r.get("identity_setting") != identity:
            continue
        if r.get("label_field") != "broad":
            continue
        if r.get("metric_name") != "retrieval_at_10_broad":
            continue
        view = r.get("feature_view") or r.get("baseline_name") or ""
        if view:
            out[view] = float(r["value"])
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metrics", type=Path,
                   default=Path("phase0/retrieval/moe_hard_identity_metrics.tsv"))
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/moe_hard_identity_summary.md"))
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if not args.metrics.is_file():
        LOG.error("missing %s", args.metrics)
        return 1

    rows = load_rows(args.metrics)
    lines = [
        "# MoE vs composition at hard identity",
        "",
        "Compares MoE views (F7, F2) vs composition baselines with **cluster_70** "
        "and **cluster_50** neighbor exclusion — stricter than medium (cluster_90).",
        "",
        "This is the fair test for whether MoE routing adds signal beyond "
        "amino-acid composition when near-duplicates are masked more aggressively.",
        "",
    ]

    for split in ("random", "leave_genus"):
        lines.extend([f"## {split} | broad@10", ""])
        for identity in ("hard", "very_hard"):
            vals = pivot(rows, split, identity)
            if not vals:
                continue
            lines.extend([
                f"### identity={identity}",
                "",
                "| View | retrieval@10 |",
                "|------|-------------:|",
            ])
            for view, val in sorted(vals.items(), key=lambda x: -x[1]):
                tag = "MoE" if view.startswith("F") else "baseline"
                lines.append(f"| `{view}` ({tag}) | {val:.4f} |")
            lines.append("")

            moe_best = max((v for k, v in vals.items() if k.startswith("F")), default=None)
            bc3 = vals.get("BC3_aa")
            if moe_best is not None and bc3 is not None:
                delta = moe_best - bc3
                if delta > 0.005:
                    lines.append(
                        f"- **MoE beats BC3_aa** by {delta:+.4f} at {split}/{identity}."
                    )
                elif delta < -0.005:
                    lines.append(
                        f"- BC3_aa beats best MoE by {-delta:.4f} at {split}/{identity}."
                    )
                else:
                    lines.append(f"- MoE ≈ BC3_aa at {split}/{identity}.")
                lines.append("")

    lines.extend([
        "## Interpretation",
        "",
        "- **very_hard** (50% cluster exclusion) is the closest proxy to remote homology "
        "available on this 20-genome panel — still limited, but harder than medium.",
        "- A MoE win here is meaningful; a loss here does not rule out wins on F9 windows "
        "or family labels (not yet evaluated).",
    ])

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    LOG.info("wrote %s", args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
