#!/usr/bin/env python3
"""Pooling ablation summary: F7 variants vs baseline F7 and BC3_aa."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
from lib.provenance import git_head_sha, utc_now  # noqa: E402


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _metric(rows: list[dict[str, str]], view: str, label: str = "broad") -> float | None:
    for r in rows:
        if r.get("split_policy") != "leave_genus":
            continue
        if r.get("identity_setting") != "hard":
            continue
        if r.get("label_field") != label:
            continue
        if r.get("metric_name") != f"retrieval_at_10_{label}":
            continue
        v = r.get("feature_view") or r.get("baseline_name", "")
        if v != view:
            continue
        return float(r["value"])
    return None


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metrics", type=Path, default=Path("phase0/retrieval/pooling_ablation_metrics.tsv"))
    p.add_argument("--diag-md", type=Path, default=Path("phase0/reports/pooling_ablation_diagnostics.md"))
    p.add_argument("--output", type=Path, default=Path("phase0/reports/pooling_ablation_summary.md"))
    args = p.parse_args(argv)

    rows = _rows(args.metrics)
    views = sorted({
        r.get("feature_view") or r.get("baseline_name", "")
        for r in rows if r.get("feature_view") or r.get("baseline_name")
    })
    f7 = _metric(rows, "F7")
    bc3 = _metric(rows, "BC3_aa")

    lines = [
        "# Pooling ablation summary",
        "",
        f"**Generated:** {utc_now()}",
        f"**code_commit:** `{git_head_sha(_HERE.parents[1]) or ''}`",
        "",
        "## Primary endpoint: leave_genus | hard | broad@10",
        "",
        "| View | retrieval@10 | Δ vs F7 | Δ vs BC3_aa |",
        "|------|-------------:|--------:|------------:|",
    ]
    for v in views:
        val = _metric(rows, v)
        if val is None:
            continue
        d_f7 = (val - f7) * 100 if f7 is not None else float("nan")
        d_bc3 = (val - bc3) * 100 if bc3 is not None else float("nan")
        lines.append(
            f"| `{v}` | {val:.4f} | {d_f7:+.2f} pp | {d_bc3:+.2f} pp |",
        )

    lines.extend([
        "",
        "## Interpretation",
        "- PRIMARY_VIEW selection: best MoE view by **aggregate** leave_genus|hard broad@10 "
        "among scanned pooling variants (exploratory / best-of-N — **not** a locked confirmatory "
        "hypothesis). Paired CI vs BC3_aa is reported for that selected view + mean F7.",
        "- Pooling variants require GPU re-extract with updated `eval_routing_fingerprint.py`.",
        "- If no pooling view beats mean F7 by >>1 pp, treat localization as weakly supportive only.",
        "",
        f"- Diagnostics: `{args.diag_md}`",
        f"- Metrics: `{args.metrics}`",
        "",
    ])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
