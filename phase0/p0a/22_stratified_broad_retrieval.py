#!/usr/bin/env python3
"""Stratified broad-label retrieval@k from per-query eval TSV.

Scientific claim tested
-----------------------
Whether MoE routing (e.g. F7) beats composition (BC3_aa) on cross-genus hard
retrieval **within well-defined broad_label strata**, or only in pooled metrics
dominated by mixed-ambiguous / hypothetical queries.

Null hypothesis (H0)
--------------------
Pooled and per-label performance differences are explained by label imbalance
and ambiguous buckets; MoE does not beat BC3_aa in any evaluable stratum with
adequate n at leave_genus + hard identity.

Alternative explanations checked
--------------------------------
- Dominance of mixed-ambiguous / hypothetical-uncharacterized queries in pooled metrics.
- Stratum size too small for stable comparison (min-queries filter).
- View-specific missing data (per-query rows not aligned across views).

Decision rules (pre-registered)
-------------------------------
- **Support MoE stratum claim:** F7 retrieval@10 > BC3_aa in a stratum with
  n_scored >= min_queries, on leave_genus + hard (or very_hard).
- **Weaken pooled MoE claim:** BC3_aa >= F7 in all strata with n >= min_queries.
- **Falsify routing value:** BC3_aa beats F7 in every stratum with n >= 50.

Outputs: TSV table + markdown summary with filter counts and provenance.
"""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from collections import defaultdict
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.broad_rules import NON_EVAL_LABELS  # noqa: E402
from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("stratified_broad")


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _rate(hits: int, n: int) -> float:
    return hits / n if n else float("nan")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--per-query", type=Path, required=True,
                   help="Per-query TSV from 08_retrieval.py (--per-query-output).")
    p.add_argument("--split-policy", default="leave_genus",
                   help="Split policy to analyze (default: leave_genus).")
    p.add_argument("--identity", action="append", default=[],
                   help="Identity setting(s); default: hard, very_hard.")
    p.add_argument("--views", default="F7,F2,BC3_aa",
                   help="Comma-separated views to compare.")
    p.add_argument("--topk", type=int, default=10)
    p.add_argument("--min-queries", type=int, default=50,
                   help="Minimum scored queries per stratum to include in tables.")
    p.add_argument("--exclude-label", action="append", default=[],
                   help="broad_label values to exclude (repeatable).")
    p.add_argument("--output-tsv", type=Path,
                   default=Path("phase0/retrieval/stratified_broad_retrieval.tsv"))
    p.add_argument("--output-md", type=Path,
                   default=Path("phase0/reports/stratified_broad_retrieval.md"))
    p.add_argument("--fail-on-empty", action="store_true",
                   help="Exit 1 if no stratified rows are written.")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if not args.per_query.is_file():
        LOG.error("missing per-query input: %s", args.per_query)
        return 1

    identities = args.identity or ["hard", "very_hard"]
    views = [v.strip() for v in args.views.split(",") if v.strip()]
    exclude = set(args.exclude_label) | set(NON_EVAL_LABELS)
    hit_col = f"hit_at_{args.topk}"

    pq = _rows(args.per_query)
    n_input = len(pq)
    n_skip_split = n_skip_identity = n_skip_view = n_skip_label = 0

    # (identity, label, view, query_id) -> hit (dedupe append blocks)
    hit_by_stratum: dict[tuple[str, str, str, str], int] = {}

    for r in pq:
        if r.get("split_policy") != args.split_policy:
            n_skip_split += 1
            continue
        ident = r.get("identity_setting", "")
        if ident not in identities:
            n_skip_identity += 1
            continue
        view = r.get("feature_view") or r.get("baseline_name", "")
        if view not in views:
            n_skip_view += 1
            continue
        label = r.get("query_label", "")
        if not label or label in exclude:
            n_skip_label += 1
            continue
        qid = r.get("query_cds_id", "")
        if not qid:
            continue
        try:
            hit = int(r.get(hit_col, "0"))
        except ValueError:
            LOG.warning("bad %s for %s", hit_col, qid)
            continue
        hit_by_stratum[(ident, label, view, qid)] = hit

    buckets: dict[tuple[str, str, str], list[int]] = defaultdict(list)
    for (ident, label, view, _qid), hit in hit_by_stratum.items():
        buckets[(ident, label, view)].append(hit)

    now = utc_now()
    commit = git_head_sha(_HERE.parents[1]) or ""

    out_rows: list[dict[str, str]] = []
    labels_seen: set[str] = set()
    for (ident, label, view), hits in sorted(buckets.items()):
        labels_seen.add(label)
        n = len(hits)
        if n < args.min_queries:
            continue
        out_rows.append({
            "split_policy": args.split_policy,
            "identity_setting": ident,
            "broad_label": label,
            "feature_view": view,
            "topk": str(args.topk),
            "n_scored": str(n),
            "retrieval_at_k": f"{_rate(sum(hits), n):.6f}",
            "excluded_labels": ",".join(sorted(exclude)) if exclude else "",
            "computed_utc": now,
            "code_commit": commit,
            "input_per_query": str(args.per_query),
        })

    args.output_tsv.parent.mkdir(parents=True, exist_ok=True)
    tsv_cols = [
        "split_policy", "identity_setting", "broad_label", "feature_view",
        "topk", "n_scored", "retrieval_at_k", "excluded_labels",
        "computed_utc", "code_commit", "input_per_query",
    ]
    with open(args.output_tsv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=tsv_cols, delimiter="\t")
        w.writeheader()
        w.writerows(out_rows)

    # Pooled excluding excluded labels (all views)
    pooled: dict[tuple[str, str], list[int]] = defaultdict(list)
    for (ident, label, view), hits in buckets.items():
        if label in exclude:
            continue
        pooled[(ident, view)].extend(hits)

    # Decision summary: F7 vs BC3_aa per label
    f7_wins: list[str] = []
    bc3_wins: list[str] = []
    for label in sorted(labels_seen):
        for ident in identities:
            f7_h = buckets.get((ident, label, "F7"), [])
            bc_h = buckets.get((ident, label, "BC3_aa"), [])
            if len(f7_h) < args.min_queries or len(bc_h) < args.min_queries:
                continue
            f7_r = _rate(sum(f7_h), len(f7_h))
            bc_r = _rate(sum(bc_h), len(bc_h))
            key = f"{ident}|{label}"
            if f7_r > bc_r:
                f7_wins.append(key)
            elif bc_r > f7_r:
                bc3_wins.append(key)

    md_lines = [
        "# Stratified broad-label retrieval",
        "",
        "## Claim under test",
        "MoE (F7) vs composition (BC3_aa) on cross-genus hard retrieval within",
        "well-defined `broad_label` strata (not pooled across ambiguous buckets).",
        "",
        "## Run parameters",
        f"- split_policy: `{args.split_policy}`",
        f"- identity: {', '.join(identities)}",
        f"- views: {', '.join(views)}",
        f"- min_queries per stratum: {args.min_queries}",
        f"- excluded labels: {', '.join(sorted(exclude)) or '(none)'}",
        f"- per-query input: `{args.per_query}`",
        "",
        "## Input filter audit",
        f"| stage | rows removed |",
        f"|-------|-------------:|",
        f"| input rows | {n_input} |",
        f"| wrong split_policy | {n_skip_split} |",
        f"| wrong identity | {n_skip_identity} |",
        f"| view not in list | {n_skip_view} |",
        f"| empty/excluded label | {n_skip_label} |",
        f"| strata written (>= min_queries) | {len(out_rows)} |",
        "",
        "## Pooled (excluded labels removed)",
        "",
        "| identity | view | n_scored | retrieval@10 |",
        "|----------|------|----------:|-------------:|",
    ]
    for (ident, view), hits in sorted(pooled.items()):
        md_lines.append(
            f"| {ident} | `{view}` | {len(hits)} | {_rate(sum(hits), len(hits)):.4f} |",
        )

    md_lines.extend([
        "",
        "## Per-stratum F7 vs BC3_aa (n >= min_queries)",
        "",
        f"- F7 > BC3_aa: {len(f7_wins)} strata",
        f"- BC3_aa > F7: {len(bc3_wins)} strata",
        "",
    ])
    if f7_wins:
        md_lines.append("F7 wins: " + "; ".join(f7_wins[:20]))
        if len(f7_wins) > 20:
            md_lines.append(f"(+ {len(f7_wins) - 20} more)")
        md_lines.append("")
    if bc3_wins:
        md_lines.append("BC3_aa wins: " + "; ".join(bc3_wins[:20]))
        if len(bc3_wins) > 20:
            md_lines.append(f"(+ {len(bc3_wins) - 20} more)")
        md_lines.append("")

    md_lines.extend([
        "## Decision",
        "",
    ])
    if f7_wins:
        md_lines.append(
            "- **Partial support:** F7 beats BC3_aa in at least one evaluable stratum; "
            "inspect labels before any category-conditional product claim.",
        )
    else:
        md_lines.append(
            "- **No stratum-level support for F7 over BC3_aa** at this min_queries threshold.",
        )
    if bc3_wins and not f7_wins:
        md_lines.append(
            "- **Consistent with pooled negative result:** BC3_aa wins in all "
            f"evaluable strata (n >= {args.min_queries}).",
        )

    md_lines.extend([
        "",
        "## Provenance",
        f"- computed_utc: {now}",
        f"- code_commit: `{commit}`",
        f"- input_sha256: `{file_sha256(args.per_query)}`",
        f"- output_tsv: `{args.output_tsv}`",
        "",
    ])

    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    args.output_md.write_text("\n".join(md_lines) + "\n")
    LOG.info("wrote %s (%d rows)", args.output_tsv, len(out_rows))
    LOG.info("wrote %s", args.output_md)

    if args.fail_on_empty and not out_rows:
        LOG.error("no stratified rows written")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
