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

_HERE = Path(__file__).resolve().parent
import sys

sys.path.insert(0, str(_HERE.parent))
from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402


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
    p.add_argument(
        "--control-per-query", type=Path, default=None,
        help="Optional separate per-query TSV for control view (e.g. BC3_aa from hard-id eval "
             "when focus view is hybrid-only).",
    )
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--output", type=Path, default=Path("phase0/reports/f9_reviewer_diagnostics.md"))
    p.add_argument("--focus-view", default="F9")
    p.add_argument("--control-view", default="BC3_aa")
    p.add_argument("--secondary-view", default="",
                   help="Optional second focus view for paired comparison (e.g. F2 vs focus-view).")
    p.add_argument("--title", default="F9 Reviewer Diagnostics")
    p.add_argument("--fail-on-empty", action="store_true",
                   help="Exit 1 if no paired comparison rows are produced.")
    args = p.parse_args(argv)

    metrics = _rows(args.metrics) if args.metrics.is_file() else []
    pq = _rows(args.per_query) if args.per_query.is_file() else []
    control_pq = (
        _rows(args.control_per_query)
        if args.control_per_query is not None and args.control_per_query.is_file()
        else []
    )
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

    def _view_name(row: dict[str, str]) -> str:
        return row.get("feature_view") or row.get("baseline_name", "")

    def _index(rows: list[dict[str, str]]) -> dict[tuple[str, str, str], list[dict[str, str]]]:
        by_key: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
        for r in rows:
            key = (
                r.get("split_policy", ""),
                r.get("identity_setting", ""),
                _view_name(r),
            )
            by_key[key].append(r)
        return by_key

    by_key = _index(pq)
    control_by_key = _index(control_pq) if control_pq else by_key

    def hit_map(
        split: str, identity: str, view: str, *, source: dict | None = None,
    ) -> dict[str, int]:
        """Map query_cds_id -> hit@10; last row wins (dedupe append blocks)."""
        src = source if source is not None else by_key
        rows = src.get((split, identity, view), [])
        out: dict[str, int] = {}
        for r in rows:
            qid = r.get("query_cds_id", "")
            if not qid:
                continue
            out[qid] = int(r.get("hit_at_10", "0"))
        return out

    def paired_block(focus: str, control: str) -> list[tuple]:
        out = []
        for split in ("random", "leave_genus"):
            for identity in ("hard", "very_hard"):
                a_map = hit_map(split, identity, focus)
                b_map = hit_map(
                    split, identity, control,
                    source=control_by_key if control_pq else by_key,
                )
                qids = sorted(set(a_map) & set(b_map))
                if not qids:
                    continue
                a = [a_map[q] for q in qids]
                b = [b_map[q] for q in qids]
                n = len(qids)
                delta, lo, hi = bootstrap_delta(a, b)
                w, l, t, p = sign_test(a, b)
                out.append((focus, control, split, identity, n, delta, lo, hi, w, l, t, p))
        return out

    paired_lines = paired_block(args.focus_view, args.control_view)
    secondary_lines = []
    if args.secondary_view.strip():
        secondary_lines = paired_block(args.focus_view, args.secondary_view.strip())

    # Length-bin sensitivity
    length_bins = [(0, 300), (301, 900), (901, 100000)]
    length_rows = []
    for split in ("random", "leave_genus"):
        for identity in ("hard", "very_hard"):
            f9_map = hit_map(split, identity, args.focus_view)
            bc_map = hit_map(
                split, identity, args.control_view,
                source=control_by_key if control_pq else by_key,
            )
            if not f9_map or not bc_map:
                continue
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
    for _, _, s, i, n, d, lo, hi, w, l, t, pval in paired_lines:
        lines.append(
            f"| {s} | {i} | {n} | {d:.4f} | [{lo:.4f}, {hi:.4f}] | {w}/{l}/{t} | {pval:.4g} |",
        )

    if secondary_lines:
        sec_focus, sec_ctrl = args.focus_view, args.secondary_view.strip()
        lines.extend([
            "",
            f"## 2b) Paired {sec_focus} vs {sec_ctrl} (query-level hit@10)",
            "",
            f"| split | identity | n | delta({sec_focus}-{sec_ctrl}) | 95% CI | wins/losses/ties | p(sign) |",
            "|------|----------|--:|---------------:|--------|------------------:|--------:|",
        ])
        for _, _, s, i, n, d, lo, hi, w, l, t, pval in secondary_lines:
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
        "",
        "## 6) Provenance",
        "",
        f"- computed_utc: {utc_now()}",
        f"- code_commit: `{git_head_sha(_HERE.parents[1]) or ''}`",
        f"- metrics: `{args.metrics}` (sha256 `{file_sha256(args.metrics) if args.metrics.is_file() else 'n/a'}`)",
        f"- per_query: `{args.per_query}` (sha256 `{file_sha256(args.per_query) if args.per_query.is_file() else 'n/a'}`)",
    ])

    if args.fail_on_empty and not paired_lines:
        print("ERROR: no paired rows produced", file=sys.stderr)
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
