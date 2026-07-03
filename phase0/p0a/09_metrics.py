#!/usr/bin/env python3
"""Write a human-readable retrieval report from retrieval_metrics.tsv."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.provenance import utc_now  # noqa: E402


def load_metrics(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def display_name(row: dict[str, str]) -> str:
    if row.get("method") == "moe":
        return row.get("feature_view") or "MoE"
    return row.get("baseline_name") or row.get("feature_view") or "baseline"


def label_title(rows: list[dict[str, str]]) -> str:
    field = rows[0].get("label_field", "genus") if rows else "genus"
    return "broad function" if field == "broad" else "genus"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--input", type=Path,
                   default=Path("phase0/retrieval/retrieval_metrics.tsv"))
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/retrieval_report.md"))
    args = p.parse_args(argv)

    if not args.input.exists():
        print(f"ERROR: missing {args.input}", file=sys.stderr)
        return 1

    rows = load_metrics(args.input)
    if not rows:
        print(f"ERROR: empty {args.input}", file=sys.stderr)
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)

    meta = rows[0]
    atlas_id = meta.get("atlas_id", "?")
    split_policy = meta.get("split_policy", "?")
    query_split = meta.get("query_split", "?")
    topk = meta.get("topk", "?")
    label_field = meta.get("label_field", "genus")
    title_label = label_title(rows)

    lines = [
        f"# Phase 0 retrieval report ({title_label} @k)",
        "",
        f"Generated: {utc_now()}",
        "",
        "## Setup",
        "",
        f"- Atlas: `{atlas_id}`",
        f"- Split policy: `{split_policy}`",
        f"- Query split: `{query_split}`",
        f"- Label field: `{label_field}`",
        f"- Top-k: {topk}",
        "",
        f"Scoring uses **same-{title_label}** retrieval@k "
        f"(`retrieval_at_{topk}_{label_field}`).",
        "",
        "## Results",
        "",
        "| View | Identity | Metric | Value | n_scored |",
        "|------|----------|--------|------:|---------:|",
    ]

    for row in rows:
        if "retrieval_at_" not in row.get("metric_name", ""):
            continue
        lines.append(
            f"| {display_name(row)} | {row['identity_setting']} | "
            f"{row['metric_name']} | {float(row['value']):.4f} | "
            f"{row['n_scored']} |"
        )

    lines.extend([
        "",
        f"## Head-to-head (medium identity, {title_label}@{topk})",
        "",
    ])

    medium = [
        r for r in rows
        if r.get("identity_setting") == "medium"
        and r.get("metric_name", "").startswith("retrieval_at_")
    ]
    ranked = sorted(medium, key=lambda r: float(r["value"]), reverse=True)
    if ranked:
        best = ranked[0]
        lines.append(
            f"Best view: **{display_name(best)}** "
            f"({float(best['value']):.4f} on {best['n_scored']} queries)."
        )
        if ranked[0].get("method") == "moe":
            lines.append("")
            lines.append("MoE F2 leads among compared views on this run.")
        else:
            f2_rows = [r for r in ranked if r.get("feature_view") == "F2"]
            if f2_rows:
                f2_val = float(f2_rows[0]["value"])
                best_val = float(ranked[0]["value"])
                delta = f2_val - best_val
                lines.append("")
                lines.append(
                    f"F2 vs best baseline: {delta:+.4f} "
                    f"(F2={f2_val:.4f}, best={best_val:.4f})."
                )
    else:
        lines.append("_No medium-identity rows found._")

    lines.append("")
    args.output.write_text("\n".join(lines) + "\n")
    print(f"Wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
