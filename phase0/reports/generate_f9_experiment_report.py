#!/usr/bin/env python3
"""Generate concise F9 experiment report markdown from pipeline outputs."""

from __future__ import annotations

import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _pick(
    rows: list[dict[str, str]],
    *,
    split: str,
    identity: str,
    metric: str = "retrieval_at_10_broad",
) -> list[tuple[str, float, int]]:
    out = []
    for r in rows:
        if r.get("split_policy") != split:
            continue
        if r.get("identity_setting") != identity:
            continue
        if r.get("label_field") != "broad":
            continue
        if r.get("metric_name") != metric:
            continue
        view = r.get("feature_view") or r.get("baseline_name") or ""
        if not view:
            continue
        out.append((view, float(r["value"]), int(r.get("n_scored", "0"))))
    out.sort(key=lambda x: -x[1])
    return out


def main() -> int:
    f9_metrics = ROOT / "phase0/retrieval/f9_hard_identity_metrics.tsv"
    native_metrics = ROOT / "phase0/retrieval/f9_native_metrics.tsv"
    reviewer_diag = ROOT / "phase0/reports/f9_reviewer_diagnostics.md"
    out = ROOT / "phase0/reports/f9_experiment_report.md"

    hard = _rows(f9_metrics)
    native = _rows(native_metrics)

    lines = [
        "---",
        'title: "F9 Experiment Report"',
        "---",
        "",
        "# F9 Experiment Report",
        "",
        "## Scope",
        "- Hypothesis: window-level routing (`F9`) improves broad functional retrieval versus whole-CDS MoE (`F7/F2`) and composition controls (`BC3_aa`, `BC2_codon`).",
        "- Primary settings: `leave_genus` + hard/very_hard identity.",
        "",
        "## Native ranking (random | broad | medium)",
        "",
        "| View | retrieval@10 | n_scored |",
        "|------|-------------:|---------:|",
    ]
    for view, val, n in _pick(native, split="random", identity="medium"):
        lines.append(f"| `{view}` | {val:.4f} | {n} |")

    lines.extend([
        "",
        "## Hard-identity comparison (random | broad@10)",
        "",
        "| View | retrieval@10 (hard) |",
        "|------|--------------------:|",
    ])
    for view, val, _ in _pick(hard, split="random", identity="hard"):
        lines.append(f"| `{view}` | {val:.4f} |")

    lines.extend([
        "",
        "## Hard-identity comparison (leave_genus | broad@10)",
        "",
        "| View | retrieval@10 (hard) |",
        "|------|--------------------:|",
    ])
    for view, val, _ in _pick(hard, split="leave_genus", identity="hard"):
        lines.append(f"| `{view}` | {val:.4f} |")

    lines.extend([
        "",
        "## Decision rubric",
        "- **Promising**: `F9` or `F9+BC3_aa` beats `BC3_aa` on `leave_genus` hard/very_hard with stable CI.",
        "- **Mixed**: gains only in random/medium or only genus diagnostics.",
        "- **Negative**: no robust gains under hard settings; report negative result and pivot.",
        "",
        "## Robustness diagnostics",
        f"- See `{reviewer_diag.relative_to(ROOT)}` for CIs, paired tests, length bins, and coverage checks.",
        "",
    ])

    if not hard and not native:
        lines.append("_No F9 metrics found yet. Run submit/p0a/run_moe_eval_f9_native.sh and run_moe_eval_f9_hard_identity.sh first._")

    out.write_text("\n".join(lines) + "\n")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
