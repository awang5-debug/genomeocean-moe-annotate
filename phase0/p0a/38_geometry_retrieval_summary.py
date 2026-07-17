#!/usr/bin/env python3
"""Summarize Phase 1C geometry / ablation retrieval (paired vs BC3_aa).

Answers RQ-G1: does ``F7_pca20`` (and supporting ablations / PCA ranks)
beat BC3_aa on leave_genus · hard · hit@10?

Consumes per-query TSV from ``08_retrieval.py`` (must include ``label_field``).
Writes markdown + JSON sidecar for ``41_geometry_residual_decision.py``.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
from lib.paired_stats import bootstrap_delta, sign_test  # noqa: E402
from lib.provenance import git_head_sha, utc_now  # noqa: E402


def _rows(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _view(r: dict[str, str]) -> str:
    return r.get("feature_view") or r.get("baseline_name", "")


def _map(
    rows: list[dict[str, str]],
    *,
    view: str,
    field: str,
    split: str,
    identity: str,
    label_field: str,
) -> dict[str, float]:
    out: dict[str, float] = {}
    for r in rows:
        if r.get("split_policy") != split:
            continue
        if r.get("identity_setting") != identity:
            continue
        if r.get("label_field", label_field) != label_field:
            continue
        if _view(r) != view:
            continue
        raw = r.get(field, "")
        qid = r.get("query_cds_id", "")
        if not qid or raw == "":
            continue
        out[qid] = float(raw)
    return out


def paired(rows, focus, control, field, split, identity, label_field):
    a = _map(
        rows, view=focus, field=field, split=split, identity=identity,
        label_field=label_field,
    )
    b = _map(
        rows, view=control, field=field, split=split, identity=identity,
        label_field=label_field,
    )
    qids = sorted(set(a) & set(b))
    if not qids:
        return None
    aa = [a[q] for q in qids]
    bb = [b[q] for q in qids]
    d, lo, hi = bootstrap_delta(aa, bb)
    w, l, t, p = sign_test(aa, bb)
    return {
        "n": len(qids),
        "mean_focus": sum(aa) / len(aa),
        "mean_control": sum(bb) / len(bb),
        "delta": d,
        "ci_lo": lo,
        "ci_hi": hi,
        "wins": w,
        "losses": l,
        "ties": t,
        "p_sign": p,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--per-query", type=Path, action="append", default=[],
                   help="Repeatable per-query TSVs (broad and/or family runs).")
    p.add_argument("--focus-views", default="F7_pca20,F7,F7_no_F5,F7_no_F2,"
                   "F7_drop_F2_L0toL3,F7_drop_F2_L8toL11,"
                   "F7_pca50,F7_pca96,F2_pca20",
                   help="Comma-separated MoE views to compare vs control.")
    p.add_argument("--control-view", default="BC3_aa")
    p.add_argument("--split", default="leave_genus")
    p.add_argument("--identity", default="hard")
    p.add_argument("--primary-focus", default="F7_pca20",
                   help="Confirmatory G1 view (prereg).")
    p.add_argument("--metadata", type=Path,
                   default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/geometry_retrieval_summary.md"))
    args = p.parse_args(argv)

    if not args.per_query:
        print("ERROR: pass at least one --per-query", file=sys.stderr)
        return 1
    if not args.metadata.is_file():
        print(f"ERROR: missing metadata {args.metadata}", file=sys.stderr)
        return 1

    rows: list[dict[str, str]] = []
    for path in args.per_query:
        if not path.is_file():
            print(f"ERROR: missing {path}", file=sys.stderr)
            return 1
        rows.extend(_rows(path))
    if not rows:
        print("ERROR: empty per-query input", file=sys.stderr)
        return 1

    focuses = [v.strip() for v in args.focus_views.split(",") if v.strip()]
    lines = [
        "# Geometry / ablation retrieval summary (Phase 1C · RQ-G1)",
        "",
        f"**Generated:** {utc_now()}",
        f"**code_commit:** `{git_head_sha(_HERE.parents[1]) or ''}`",
        f"**setting:** `{args.split}` · `{args.identity}` · control=`{args.control_view}`",
        f"**primary confirmatory view:** `{args.primary_focus}`",
        "",
        "## Research question",
        "",
        "Does dim-matched PCA (`F7_pca20`) and/or pre-registered block ablations beat "
        "BC3_aa on leave_genus · hard · hit@10 (broad primary; family supporting)?",
        "",
        "Win rule: Δ>0, CI_lo>0, p(sign)<0.05, n≥500.",
        "",
    ]

    comparisons: dict[str, dict] = {}
    primary_broad_win = False
    primary_family_win = False
    primary_n = 0
    primary_present = False

    for label_tag in ("broad", "family"):
        lines.extend([
            f"## Label: `{label_tag}`",
            "",
            "| view | n | hit@10 MoE | hit@10 BC3 | Δ | 95% CI | p(sign) | "
            "prec@10 Δ | MRR Δ | hit win? |",
            "|------|--:|----------:|-----------:|--:|--------|--------:|"
            "---------:|------:|---------:|",
        ])
        any_row = False
        for focus in focuses:
            hit = paired(
                rows, focus, args.control_view, "hit_at_10",
                args.split, args.identity, label_tag,
            )
            if hit is None:
                continue
            any_row = True
            prec = paired(
                rows, focus, args.control_view, "precision_at_10",
                args.split, args.identity, label_tag,
            )
            mrr = paired(
                rows, focus, args.control_view, "rr_first_hit",
                args.split, args.identity, label_tag,
            )
            win = (
                hit["delta"] > 0
                and hit["ci_lo"] > 0
                and hit["p_sign"] < 0.05
            )
            hit_win = win and hit["n"] >= 500
            key = f"{focus}__{label_tag}"
            comparisons[key] = {
                "focus": focus,
                "label": label_tag,
                "n": hit["n"],
                "mean_focus": hit["mean_focus"],
                "mean_control": hit["mean_control"],
                "delta": hit["delta"],
                "ci_lo": hit["ci_lo"],
                "ci_hi": hit["ci_hi"],
                "p_sign": hit["p_sign"],
                "hit_win": hit_win,
                "hit_win_unpowered": win,
            }
            if focus == args.primary_focus and label_tag == "broad":
                primary_present = True
                primary_broad_win = hit_win
                primary_n = hit["n"]
            if focus == args.primary_focus and label_tag == "family":
                primary_family_win = hit_win

            prec_d = f"{prec['delta']:.4f}" if prec else "—"
            mrr_d = f"{mrr['delta']:.4f}" if mrr else "—"
            lines.append(
                f"| `{focus}` | {hit['n']} | {hit['mean_focus']:.4f} | "
                f"{hit['mean_control']:.4f} | {hit['delta']:.4f} | "
                f"[{hit['ci_lo']:.4f}, {hit['ci_hi']:.4f}] | "
                f"{hit['p_sign']:.4g} | {prec_d} | {mrr_d} | "
                f"{'YES' if hit_win else 'no'} |"
            )
        if not any_row:
            lines.append("| — | — | — | — | — | — | — | — | — | no rows |")
        lines.append("")

    powered = primary_n >= 500
    complete = primary_present
    status = (
        "incomplete" if not complete
        else "underpowered" if not powered
        else "pass" if primary_broad_win
        else "fail"
    )
    lines.extend([
        "## G1 gate (confirmatory)",
        "",
        f"- Primary view: `{args.primary_focus}` · broad · n={primary_n}",
        f"- G1 broad hit@10 win: **{'YES' if primary_broad_win else 'NO'}**",
        f"- G1 family supporting win: **{'YES' if primary_family_win else 'NO'}**",
        f"- G1 status: **{status}**",
        "",
        "Ablation / alternate PCA ranks are supporting unless a dated addendum "
        "promotes them.",
        "",
    ])

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    sidecar = {
        "claim": "G1",
        "primary_focus": args.primary_focus,
        "control": args.control_view,
        "split": args.split,
        "identity": args.identity,
        "g1_broad_win": primary_broad_win,
        "g1_family_win": primary_family_win,
        "n_scored_primary_broad": primary_n,
        "primary_comparison_present": primary_present,
        "complete": complete,
        "powered": powered,
        "status": status,
        "comparisons": comparisons,
        "per_query_inputs": [str(p) for p in args.per_query],
        "panel_fingerprint_sha256": hashlib.sha256(
            args.metadata.read_bytes()
        ).hexdigest(),
        "code_commit": git_head_sha(_HERE.parents[1]) or "",
        "generated_utc": utc_now(),
    }
    args.output.with_suffix(".json").write_text(json.dumps(sidecar, indent=2) + "\n")
    print(f"wrote {args.output}")
    print(f"G1_broad_win={primary_broad_win} G1_family_win={primary_family_win}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
