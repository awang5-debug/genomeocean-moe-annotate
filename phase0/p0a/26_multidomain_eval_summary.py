#!/usr/bin/env python3
"""Reviewer summary for multi-domain retrieval (paired MoE vs BC3_aa)."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.paired_stats import bootstrap_delta, pct, sign_test  # noqa: E402
from lib.provenance import git_head_sha, utc_now  # noqa: E402


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _metric(metrics: list[dict[str, str]], view: str, metric_name: str) -> float | None:
    for r in metrics:
        if r.get("split_policy") != "leave_genus":
            continue
        if r.get("identity_setting") != "hard":
            continue
        if r.get("metric_name") != metric_name:
            continue
        v = r.get("feature_view") or r.get("baseline_name", "")
        if v != view:
            continue
        return float(r["value"])
    return None


def _paired_hits_by_query(
    per_query: list[dict[str, str]],
    *,
    focus_view: str,
    control_view: str,
    field: str = "full_component_hit",
) -> tuple[list[int], list[int]]:
    """Align focus vs control hits on ``query_cds_id``."""
    focus_map: dict[str, int] = {}
    ctrl_map: dict[str, int] = {}
    for r in per_query:
        if r.get("split_policy") != "leave_genus":
            continue
        if r.get("identity_setting") != "hard":
            continue
        qid = r.get("query_cds_id", "")
        v = r.get("feature_view") or r.get("baseline_name", "")
        if v == focus_view:
            focus_map[qid] = int(r.get(field, "0"))
        elif v == control_view:
            ctrl_map[qid] = int(r.get(field, "0"))
    shared = sorted(set(focus_map) & set(ctrl_map))
    return [focus_map[q] for q in shared], [ctrl_map[q] for q in shared]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metrics", type=Path, default=Path("phase0/retrieval/multidomain_metrics.tsv"))
    p.add_argument("--per-query", type=Path, default=Path("phase0/retrieval/multidomain_per_query.tsv"))
    p.add_argument("--coverage", type=Path, default=Path("phase0/reports/multidomain_label_coverage.md"))
    p.add_argument("--focus-view", default="F7")
    p.add_argument("--control-view", default="BC3_aa")
    p.add_argument("--output", type=Path, default=Path("phase0/reports/multidomain_eval_summary.md"))
    args = p.parse_args(argv)

    metrics = _rows(args.metrics)
    per_q = _rows(args.per_query)
    commit = git_head_sha(_HERE.parents[1]) or ""

    lines = [
        "# Multi-domain retrieval evaluation summary",
        "",
        f"- **UTC:** {utc_now()}",
        f"- **Commit:** `{commit}`",
        f"- **Regime:** `multi_domain` (`leave_genus|hard`, HMMER tier-2)",
        "",
        "## Project alignment",
        "",
        "Tests whether MoE routing retrieval recovers **multiple broad functional "
        "components** on proteins with HMMER-confirmed distinct domain architecture — "
        "the differentiation needed for a retrieval-based annotator that flags "
        "multi-domain genes.",
        "",
    ]

    if args.coverage.is_file():
        cov = args.coverage.read_text().strip()
        if len(cov) > 2500:
            cov = cov[:2500] + "\n...(truncated)"
        lines.extend(["## Label coverage", "", cov, ""])

    lines.extend([
        "## Aggregate metrics",
        "",
        "| view | component_recall@10 | full_component_hit@10 | composite_hit@10 |",
        "|------|---------------------|------------------------|------------------|",
    ])
    views = sorted({r.get("feature_view") or r.get("baseline_name", "") for r in metrics})
    for view in views:
        if not view:
            continue
        cr = _metric(metrics, view, "component_recall_at_10")
        fh = _metric(metrics, view, "full_component_hit_at_10")
        ch = _metric(metrics, view, "composite_hit_at_10")
        cr_s = f"{cr:.4f}" if cr is not None else "n/a"
        fh_s = f"{fh:.4f}" if fh is not None else "n/a"
        ch_s = f"{ch:.4f}" if ch is not None else "n/a"
        lines.append(f"| {view} | {cr_s} | {fh_s} | {ch_s} |")

    focus_hits, ctrl_hits = _paired_hits_by_query(
        per_q, focus_view=args.focus_view, control_view=args.control_view,
    )
    n = len(focus_hits)

    lines.extend(["", "## Paired comparison (full component hit@10)", ""])
    if n == 0:
        lines.append("_No paired per-query rows — run `09_multidomain_retrieval.py` first._")
    else:
        delta, lo, hi = bootstrap_delta(focus_hits, ctrl_hits)
        wins, losses, ties, p = sign_test(focus_hits, ctrl_hits)
        supported = lo > 0 and p < 0.05
        lines.extend([
            f"- **Focus:** `{args.focus_view}` hit rate = {pct(focus_hits):.4f} (n={n})",
            f"- **Control:** `{args.control_view}` hit rate = {pct(ctrl_hits):.4f}",
            f"- **Δ (focus − control):** {delta:.4f}, 95% CI [{lo:.4f}, {hi:.4f}]",
            f"- **Sign test:** wins={wins} losses={losses} ties={ties}, p≈{p:.4f}",
            f"- **Interpretation:** {'supported' if supported else 'not supported'} "
            f"(pre-registered: CI lower > 0 and p < 0.05)",
            "",
            "### Metric definitions",
            "",
            "- **component_recall@10:** mean fraction of query broad components found in "
            "union of top-10 neighbor `component_broad_labels`.",
            "- **full_component_hit@10:** recall = 1.0 (all components recovered).",
            "- **composite_hit@10:** exact `composite_broad_label` match in top-10 (sparse).",
        ])

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
