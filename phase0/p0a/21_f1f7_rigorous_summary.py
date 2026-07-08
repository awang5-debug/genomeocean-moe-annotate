#!/usr/bin/env python3
"""Build a rigorous F1–F7 summary from native/hard metrics + diagnostics."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _pick(rows: list[dict[str, str]], split: str, label: str, identity: str) -> list[tuple[str, float, int]]:
    out = []
    for r in rows:
        if r.get("split_policy") != split:
            continue
        if r.get("label_field") != label:
            continue
        if r.get("identity_setting") != identity:
            continue
        if r.get("metric_name") != "retrieval_at_10_broad" and label == "broad":
            continue
        if r.get("metric_name") != "retrieval_at_10_genus" and label == "genus":
            continue
        view = r.get("feature_view") or r.get("baseline_name") or ""
        if not view:
            continue
        out.append((view, float(r["value"]), int(r.get("n_scored", "0"))))
    out.sort(key=lambda x: -x[1])
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--native-metrics", type=Path, default=Path("phase0/retrieval/moe_native_metrics.tsv"))
    p.add_argument("--hard-metrics", type=Path, default=Path("phase0/retrieval/moe_hard_identity_metrics.tsv"))
    p.add_argument("--diag-md", type=Path, default=Path("phase0/reports/f1f7_reviewer_diagnostics.md"))
    p.add_argument("--output", type=Path, default=Path("phase0/reports/f1f7_rigorous_summary.md"))
    args = p.parse_args(argv)

    native = _rows(args.native_metrics)
    hard = _rows(args.hard_metrics)

    lines = [
        "# F1–F7 Rigorous Re-test Summary",
        "",
        "## Primary endpoint",
        "- Broad retrieval@10 under `leave_genus` + hard/very_hard identity.",
        "",
        "## MoE-native ranking (random | broad | medium)",
        "",
        "| View | retrieval@10 | n_scored |",
        "|------|-------------:|---------:|",
    ]
    for v, x, n in _pick(native, "random", "broad", "medium"):
        lines.append(f"| `{v}` | {x:.4f} | {n} |")

    lines.extend([
        "",
        "## Hard-identity comparison (leave_genus | broad | hard)",
        "",
        "| View | retrieval@10 |",
        "|------|-------------:|",
    ])
    for v, x, _ in _pick(hard, "leave_genus", "broad", "hard"):
        lines.append(f"| `{v}` | {x:.4f} |")

    lines.extend([
        "",
        "## Interpretation checklist",
        "- If `F7` (or `F2`) does not beat `BC3_aa` on leave_genus hard/very_hard, claim is negative for whole-CDS routing.",
        "- Use reviewer diagnostics for CIs, paired test, and confounders.",
        "",
        f"- Reviewer diagnostics: `{args.diag_md}`",
        "",
    ])

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
