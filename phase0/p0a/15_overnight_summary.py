#!/usr/bin/env python3
"""Summarize overnight hybrid eval, annotator accuracy, and top-k exports."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.broad_rules import NON_EVAL_LABELS  # noqa: E402
from lib.provenance import utc_now  # noqa: E402


def load_tsv(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def annotator_accuracy(path: Path) -> tuple[float, int, int, str]:
    rows = load_tsv(path)
    correct = 0
    labeled = 0
    view = rows[0].get("feature_view", "?") if rows else "?"
    for row in rows:
        true_l = row.get("true_broad_label", "")
        if not true_l or true_l in NON_EVAL_LABELS:
            continue
        labeled += 1
        if row.get("predicted_broad_label") == true_l:
            correct += 1
    acc = correct / labeled if labeled else float("nan")
    return acc, correct, labeled, view


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--hybrid-metrics", type=Path,
                   default=Path("phase0/retrieval/hybrid_metrics_all.tsv"))
    p.add_argument("--annotations-dir", type=Path, default=Path("phase0/annotations"))
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/overnight_summary.md"))
    args = p.parse_args(argv)

    lines = [
        "# Overnight run summary",
        "",
        f"Generated: {utc_now()}",
        "",
        "## Hybrid retrieval (medium identity)",
        "",
    ]

    if args.hybrid_metrics.is_file():
        rows = load_tsv(args.hybrid_metrics)
        medium = [
            r for r in rows
            if r.get("identity_setting") == "medium"
            and r.get("metric_name", "").startswith("retrieval_at_")
        ]
        if medium:
            lines.extend([
                "| Fuse views | Split | Label | broad/genus@10 | n_scored |",
                "|------------|-------|-------|---------------:|---------:|",
            ])
            for r in sorted(
                medium,
                key=lambda x: (
                    x.get("baseline_name", ""),
                    x.get("split_policy", ""),
                    x.get("label_field", ""),
                ),
            ):
                fuse = r.get("baseline_name") or r.get("feature_view", "")
                lines.append(
                    f"| {fuse} | {r.get('split_policy', '?')} | "
                    f"{r.get('label_field', '?')} | "
                    f"{float(r['value']):.4f} | {r.get('n_scored', '?')} |"
                )
        else:
            lines.append("_No medium-identity hybrid rows found._")
    else:
        lines.append(f"_Missing {args.hybrid_metrics}_")

    lines.extend([
        "",
        "## Annotator accuracy (broad label, evaluable queries)",
        "",
    ])

    ann_files = sorted(args.annotations_dir.glob("query_broad_*.tsv"))
    if ann_files:
        lines.extend([
            "| Output file | View | Accuracy | correct | labeled |",
            "|-------------|------|---------:|--------:|--------:|",
        ])
        for path in ann_files:
            acc, correct, labeled, view = annotator_accuracy(path)
            lines.append(
                f"| `{path.name}` | {view} | {acc:.4f} | {correct} | {labeled} |"
            )
    else:
        lines.append(f"_No files in {args.annotations_dir}_")

    lines.extend([
        "",
        "## Interpretation",
        "",
        "- **Hybrid rows** test whether averaging MoE + composition similarity "
        "beats either alone on retrieval@10.",
        "- **Annotator rows** are majority-vote broad labels from atlas neighbors "
        "(prototype annotation path).",
        "- Compare `query_broad_hybrid.tsv` vs `query_broad_F2.tsv` for whether "
        "fusion improves end-to-end labeling.",
        "",
    ])

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    print(f"Wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
