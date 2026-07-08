#!/usr/bin/env python3
"""Reviewer-facing robustness diagnostics for MoE-vs-control experiments.

Consumes metrics TSV + per-query TSV and writes markdown summary:
  - bootstrap CI for delta(hit@10)
  - paired sign test summary
  - CDS length-bin sensitivity
  - class coverage counts
"""

from __future__ import annotations

import argparse
import csv
import math
import random
from collections import Counter, defaultdict
from pathlib import Path


def _rows(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _pct(vals: list[int]) -> float:
    return sum(vals) / len(vals) if vals else float("nan")


def bootstrap_delta(
    a: list[int], b: list[int], n_boot: int = 2000, seed: int = 7,
) -> tuple[float, float, float]:
    rng = random.Random(seed)
    n = min(len(a), len(b))
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    delta = _pct(a[:n]) - _pct(b[:n])
    draws: list[float] = []
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in range(n)]
        draws.append(sum(a[i] for i in idx) / n - sum(b[i] for i in idx) / n)
    draws.sort()
    lo = draws[int(0.025 * len(draws))]
    hi = draws[int(0.975 * len(draws))]
    return delta, lo, hi


def sign_test(a: list[int], b: list[int]) -> tuple[int, int, int, float]:
    wins = losses = ties = 0
    for x, y in zip(a, b):
        if x > y:
            wins += 1
        elif x < y:
            losses += 1
        else:
            ties += 1
    n = wins + losses
    if n == 0:
        return wins, losses, ties, float("nan")
    # two-sided normal approximation
    z = (wins - n / 2.0) / math.sqrt(n / 4.0)
    p = math.erfc(abs(z) / math.sqrt(2.0))
    return wins, losses, ties, p


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metrics", type=Path, default=Path("phase0/retrieval/f9_hard_identity_metrics.tsv"))
    p.add_argument("--per-query", type=Path, default=Path("phase0/retrieval/f9_hard_identity_per_query.tsv"))
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--output", type=Path, default=Path("phase0/reports/f9_reviewer_diagnostics.md"))
    p.add_argument("--focus-view", default="F9")
    p.add_argument("--control-view", default="BC3_aa")
    p.add_argument("--title", default="F9 Reviewer Diagnostics")
    args = p.parse_args(argv)

    metrics = _rows(args.metrics) if args.metrics.is_file() else []
    pq = _rows(args.per_query) if args.per_query.is_file() else []
    md = _rows(args.metadata)
    cds_len = {
        r["cds_id"]: max(1, int(r.get("end", "0")) - int(r.get("start", "0")) + 1)
        for r in md if r.get("cds_id")
    }

    # Primary aggregate table from metrics (@10 broad, hard+very_hard)
    agg = []
    for r in metrics:
        if r.get("label_field") != "broad":
            continue
        if r.get("identity_setting") not in {"hard", "very_hard"}:
            continue
        if r.get("metric_name") != "retrieval_at_10_broad":
            continue
        view = r.get("feature_view") or r.get("baseline_name", "")
        agg.append((r["split_policy"], r["identity_setting"], view, float(r["value"]), int(r.get("n_scored", "0"))))

    # Paired diagnostics on per-query hit@10
    by_key: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    for r in pq:
        key = (r.get("split_policy", ""), r.get("identity_setting", ""), r.get("feature_view", ""))
        by_key[key].append(r)

    def hit_list(split: str, identity: str, view: str) -> list[int]:
        rows = by_key.get((split, identity, view), [])
        rows.sort(key=lambda x: x.get("query_cds_id", ""))
        return [int(r.get("hit_at_10", "0")) for r in rows]

    paired_lines = []
    for split in ("random", "leave_genus"):
        for identity in ("hard", "very_hard"):
            f9 = hit_list(split, identity, args.focus_view)
            bc3 = hit_list(split, identity, args.control_view)
            if not f9 or not bc3:
                continue
            n = min(len(f9), len(bc3))
            f9 = f9[:n]
            bc3 = bc3[:n]
            delta, lo, hi = bootstrap_delta(f9, bc3)
            w, l, t, p = sign_test(f9, bc3)
            paired_lines.append((split, identity, n, delta, lo, hi, w, l, t, p))

    # Length-bin sensitivity
    length_bins = [(0, 300), (301, 900), (901, 100000)]
    length_rows = []
    for split in ("random", "leave_genus"):
        for identity in ("hard", "very_hard"):
            f9_rows = by_key.get((split, identity, args.focus_view), [])
            bc_rows = by_key.get((split, identity, args.control_view), [])
            if not f9_rows or not bc_rows:
                continue
            f9_map = {r["query_cds_id"]: int(r.get("hit_at_10", "0")) for r in f9_rows}
            bc_map = {r["query_cds_id"]: int(r.get("hit_at_10", "0")) for r in bc_rows}
            qids = sorted(set(f9_map) & set(bc_map))
            for lo, hi in length_bins:
                q = [qid for qid in qids if lo <= cds_len.get(qid, 0) <= hi]
                if not q:
                    continue
                f9_acc = sum(f9_map[qid] for qid in q) / len(q)
                bc_acc = sum(bc_map[qid] for qid in q) / len(q)
                length_rows.append((split, identity, f"{lo}-{hi}", len(q), f9_acc, bc_acc, f9_acc - bc_acc))

    # Class coverage
    broad_counts = Counter(r.get("broad_label", "") for r in md if r.get("split_random") == "query")
    top_labels = broad_counts.most_common(12)

    lines = [
        f"# {args.title}",
        "",
        "## 1) Primary endpoint snapshot (`retrieval_at_10_broad`)",
        "",
        "| split | identity | view | retrieval@10 | n_scored |",
        "|------|----------|------|-------------:|---------:|",
    ]
    for s, i, v, val, n in sorted(agg):
        lines.append(f"| {s} | {i} | `{v}` | {val:.4f} | {n} |")

    lines.extend([
        "",
        f"## 2) Paired {args.focus_view} vs {args.control_view} checks (query-level hit@10)",
        "",
        f"| split | identity | n | delta({args.focus_view}-{args.control_view}) | 95% CI | wins/losses/ties | p(sign) |",
        "|------|----------|--:|---------------:|--------|------------------:|--------:|",
    ])
    for s, i, n, d, lo, hi, w, l, t, pval in paired_lines:
        lines.append(
            f"| {s} | {i} | {n} | {d:.4f} | [{lo:.4f}, {hi:.4f}] | {w}/{l}/{t} | {pval:.4g} |",
        )

    lines.extend([
        "",
        f"## 3) Length-bin sensitivity ({args.focus_view} vs {args.control_view})",
        "",
        f"| split | identity | bp_bin | n | {args.focus_view}@10 | {args.control_view}@10 | delta |",
        "|------|----------|--------|--:|------:|-------:|------:|",
    ])
    for s, i, b, n, f9a, bca, d in length_rows:
        lines.append(f"| {s} | {i} | {b} | {n} | {f9a:.4f} | {bca:.4f} | {d:.4f} |")

    lines.extend([
        "",
        "## 4) Query class coverage (top broad labels in random-query split)",
        "",
        "| broad_label | n_queries |",
        "|-------------|----------:|",
    ])
    for lbl, n in top_labels:
        lines.append(f"| {lbl} | {n} |")

    lines.extend([
        "",
        "## 5) Alternative explanations explicitly checked",
        "",
        "- Length confounding: inspected via bp bins above.",
        "- Taxonomy leakage: compare broad vs genus runs and `leave_genus` behavior.",
        "- Near-duplicate leakage: emphasize hard/very_hard deltas and CIs.",
        "- Coverage bias: tracked via `n_scored` and class-frequency table.",
    ])

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
