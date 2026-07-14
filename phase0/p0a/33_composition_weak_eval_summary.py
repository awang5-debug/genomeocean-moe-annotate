#!/usr/bin/env python3
"""Summarize a composition-weak regime eval (paired F7 vs BC3_aa).

Consumes per-query TSV from ``08_retrieval.py`` (hit/precision/rr columns).

For Regime B use ``--regime short_fragment_600`` or ``short_fragment_900``
(no ``bp``); outputs ``{regime}_eval_summary.{md,json}`` for ``34``.
"""

from __future__ import annotations

import argparse
import csv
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


def _map(rows, *, view, field, split, identity) -> dict[str, float]:
    out: dict[str, float] = {}
    for r in rows:
        if r.get("split_policy") != split:
            continue
        if r.get("identity_setting") != identity:
            continue
        if _view(r) != view:
            continue
        raw = r.get(field, "")
        qid = r.get("query_cds_id", "")
        if not qid or raw == "":
            continue
        out[qid] = float(raw)
    return out


def paired(rows, focus, control, field, split, identity):
    a = _map(rows, view=focus, field=field, split=split, identity=identity)
    b = _map(rows, view=control, field=field, split=split, identity=identity)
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
    p.add_argument("--per-query", type=Path, required=True)
    p.add_argument("--regime", required=True)
    p.add_argument("--focus-view", default="F7")
    p.add_argument("--control-view", default="BC3_aa")
    p.add_argument("--split", default="leave_genus")
    p.add_argument("--identity", default="hard")
    p.add_argument("--slice-tsv", type=Path, default=None)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args(argv)

    rows = _rows(args.per_query)
    if not rows:
        print(f"ERROR: empty {args.per_query}", file=sys.stderr)
        return 1

    lines = [
        f"# Composition-weak eval — `{args.regime}`",
        "",
        f"**Generated:** {utc_now()}",
        f"**code_commit:** `{git_head_sha(_HERE.parents[1]) or ''}`",
        f"**per_query:** `{args.per_query}`",
        f"**setting:** `{args.split}` · `{args.identity}` · `{args.focus_view}` vs `{args.control_view}`",
        "",
        "## Scope",
        "",
        "- Locked primary: binary hit@10 paired win rule (CI_lo>0, p(sign)<0.05).",
        "- Secondary: precision@10, MRR (`rr_first_hit`).",
        "- Does **not** reopen Phase 1 full-pool negatives or authorize P0-B alone.",
        "",
    ]
    if args.slice_tsv and args.slice_tsv.is_file():
        n_slice = sum(1 for _ in open(args.slice_tsv)) - 1
        lines.append(f"- Slice file `{args.slice_tsv}`: ~{n_slice} rows")
        lines.append("")

    lines.extend([
        "## Paired metrics",
        "",
        "| metric | n | mean(F7) | mean(BC3) | Δ | 95% CI | wins/losses/ties | p(sign) | win? |",
        "|--------|--:|---------:|----------:|--:|--------|-----------------:|--------:|-----:|",
    ])

    win_hit = False
    n_scored = 0
    for name, field in (
        ("hit@10", "hit_at_10"),
        ("precision@10", "precision_at_10"),
        ("MRR", "rr_first_hit"),
    ):
        block = paired(
            rows, args.focus_view, args.control_view, field,
            args.split, args.identity,
        )
        if block is None:
            lines.append(f"| {name} | — | — | — | — | — | — | — | — |")
            continue
        n_scored = max(n_scored, block["n"])
        win = (
            name == "hit@10"
            and block["delta"] > 0
            and block["ci_lo"] > 0
            and block["p_sign"] < 0.05
        )
        if win:
            win_hit = True
        lines.append(
            f"| {name} | {block['n']} | {block['mean_focus']:.4f} | "
            f"{block['mean_control']:.4f} | {block['delta']:.4f} | "
            f"[{block['ci_lo']:.4f}, {block['ci_hi']:.4f}] | "
            f"{block['wins']}/{block['losses']}/{block['ties']} | "
            f"{block['p_sign']:.4g} | {'YES' if win else 'no'} |"
        )

    lines.extend([
        "",
        "## Gate snapshot",
        "",
        f"- n_scored (paired): **{n_scored}**",
        f"- hit@10 win rule met: **{'YES' if win_hit else 'NO'}**",
        f"- power floor (n≥500): **{'OK' if n_scored >= 500 else 'UNDERPOWERED / waiver needed'}**",
        "",
    ])

    # Attach remote-slice QC when present (Regime A hygiene).
    if args.regime == "remote_family":
        qc_md = Path("phase0/reports/remote_family_slice_qc.md")
        qc_json = Path("phase0/reports/remote_family_slice_qc.json")
        if qc_json.is_file():
            import json
            q = json.loads(qc_json.read_text())
            lines.extend([
                "## Remote-slice QC (attached)",
                "",
                f"- frac_zero_id: **{q.get('frac_zero_id', 'n/a')}** "
                f"(n_zero={q.get('n_zero_id')}, n_slice={q.get('n_slice')})",
                f"- See `{qc_md}` for histogram / checklist.",
                "",
            ])

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    # machine sidecar for decision script
    import json
    args.output.with_suffix(".json").write_text(json.dumps({
        "regime": args.regime,
        "n_scored": n_scored,
        "hit_win": win_hit,
        "focus": args.focus_view,
        "control": args.control_view,
    }, indent=2) + "\n")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
