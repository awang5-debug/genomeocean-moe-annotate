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


def view_name(row: dict[str, str]) -> str:
    if row.get("method") == "hybrid":
        return row.get("baseline_name") or row.get("feature_view") or "?"
    if row.get("method") == "moe":
        return row.get("feature_view") or "F2"
    return row.get("baseline_name") or row.get("feature_view") or "?"


def dedupe_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    seen: dict[tuple[str, ...], dict[str, str]] = {}
    for row in rows:
        key = (
            view_name(row),
            row.get("split_policy", ""),
            row.get("label_field", ""),
            row.get("identity_setting", ""),
            row.get("metric_name", ""),
        )
        seen[key] = row
    return list(seen.values())


def pivot_medium_retrieval(rows: list[dict[str, str]]) -> dict[tuple[str, str, str], float]:
    """{(view, split, label_field): value}"""
    out: dict[tuple[str, str, str], float] = {}
    for r in dedupe_rows(rows):
        if r.get("identity_setting") != "medium":
            continue
        mn = r.get("metric_name", "")
        if not mn.startswith("retrieval_at_"):
            continue
        key = (view_name(r), r.get("split_policy", ""), r.get("label_field", ""))
        out[key] = float(r["value"])
    return out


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
    p.add_argument("--single-metrics", type=Path,
                   default=Path("phase0/retrieval/retrieval_metrics_sweep.tsv"),
                   help="Single-view metrics (sweep preferred; falls back to retrieval_metrics.tsv).")
    p.add_argument("--annotations-dir", type=Path, default=Path("phase0/annotations"))
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/overnight_summary.md"))
    args = p.parse_args(argv)

    hybrid_rows = load_tsv(args.hybrid_metrics) if args.hybrid_metrics.is_file() else []
    single_path = args.single_metrics
    if not single_path.is_file():
        fallback = Path("phase0/retrieval/retrieval_metrics.tsv")
        single_path = fallback if fallback.is_file() else single_path
    single_rows = load_tsv(single_path) if single_path.is_file() else []
    hybrid_p = pivot_medium_retrieval(hybrid_rows)
    single_p = pivot_medium_retrieval(single_rows)

    lines = [
        "# Overnight run summary",
        "",
        f"Generated: {utc_now()}",
        "",
        "> **Note:** Run `16_validate_results.py` before acting on these numbers. "
        "Compare hybrids to **single-view** baselines — best hybrid may still trail BC3_aa.",
        "",
        "## Hybrid retrieval (medium identity)",
        "",
    ]

    if hybrid_p:
        lines.extend([
            "| Fuse views | Split | Label | retrieval@10 |",
            "|------------|-------|-------|-------------:|",
        ])
        for (view, split, label), val in sorted(hybrid_p.items()):
            lines.append(f"| {view} | {split} | {label} | {val:.4f} |")
    else:
        lines.append(f"_Missing {args.hybrid_metrics}_")

    if single_p:
        lines.extend([
            "",
            "## Single-view baselines (medium, from sweep)",
            "",
            "| View | Split | Label | retrieval@10 |",
            "|------|-------|-------|-------------:|",
        ])
        for (view, split, label), val in sorted(single_p.items()):
            if view.startswith("HYBRID_"):
                continue
            lines.append(f"| {view} | {split} | {label} | {val:.4f} |")

        # Head-to-head callout for random broad
        rb_singles = {
            v: val for (v, sp, lb), val in single_p.items()
            if sp == "random" and lb == "broad"
        }
        rb_hybrids = {
            v: val for (v, sp, lb), val in hybrid_p.items()
            if sp == "random" and lb == "broad"
        }
        if rb_singles and rb_hybrids:
            best_s = max(rb_singles, key=rb_singles.get)
            best_h = max(rb_hybrids, key=rb_hybrids.get)
            lines.extend([
                "",
                f"- Best single (random broad): **{best_s}** = {rb_singles[best_s]:.4f}",
                f"- Best hybrid (random broad): **{best_h}** = {rb_hybrids[best_h]:.4f}",
            ])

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
        "- **Single-view rows** (if present) are required to interpret hybrids — "
        "a hybrid can improve F2 yet still trail BC3_aa alone.",
        "- **Annotator rows** are majority-vote broad labels from atlas neighbors.",
        "- **leave_genus genus@0** is expected (query genera absent from atlas).",
        "",
    ])

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    print(f"Wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
