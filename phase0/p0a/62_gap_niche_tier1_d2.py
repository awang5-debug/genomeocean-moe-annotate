#!/usr/bin/env python3
"""Tier 1 + D2 follow-up for provisional length niche (reviewer 2026-07-21).

C1 case studies, C2 harm by length tertile, C3 genome map, C4 phenotype table,
D2 oracle ceiling, plus length-within-phenotype / within-multidomain confounder checks.

Does not authorize D1, entropy GPU, or product Pass.
Python 3.6+ compatible for LRC.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import random
from collections import defaultdict
from datetime import datetime

try:
    from datetime import timezone

    def _utc_now():
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
except ImportError:
    def _utc_now():
        return datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")

# Reuse enrichment helpers
import importlib.util
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location(
    "gap_niche", _HERE / "56_gap_niche_enrichment.py",
)
gap_niche = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(gap_niche)


def _length_tertile_bounds(lengths):
    vals = sorted(v for v in lengths if v is not None and math.isfinite(v))
    if len(vals) < 3:
        return None, None
    n = len(vals)
    return vals[n // 3], vals[(2 * n) // 3]


def _tertile(length, lo, hi):
    if length is None or not math.isfinite(length) or lo is None:
        return "unknown"
    if length <= lo:
        return "short"
    if length <= hi:
        return "mid"
    return "long"


def build_rows(
    predictions,
    metadata,
    diamond_per_query,
    panel=None,
    f5=None,
    cds_ids=None,
):
    """Build gene rows + in-memory Workstream A payload (same inputs as Tier 1)."""
    payload = gap_niche.run_analysis(
        predictions,
        metadata=metadata,
        diamond_per_query=diamond_per_query,
        panel=panel,
        f5=f5,
        cds_ids=cds_ids,
    )
    if payload.get("status") == "panel_mismatch":
        return payload, []
    # run_analysis omits status on success; mark ok so F1 prefers in-memory.
    if payload.get("status") is None:
        payload["status"] = "ok"
    moe, comp, pred_meta = gap_niche._load_gap_methods(predictions)
    strata = gap_niche._disagreement_strata(moe, comp)
    cds_meta = gap_niche._load_metadata(metadata)
    diamond_pheno = gap_niche._load_diamond_phenotypes(diamond_per_query)
    for qid, meta in pred_meta.items():
        if qid in diamond_pheno:
            meta["gap_phenotype"] = diamond_pheno[qid]
        elif not meta.get("gap_phenotype"):
            meta["gap_phenotype"] = "unknown_fail_closed"
    entropy_map = gap_niche._load_entropy_by_cds(f5, cds_ids) if f5 and cds_ids else {}
    rows = gap_niche.build_gene_table(strata, pred_meta, cds_meta, entropy_map)
    return payload, rows


def d2_oracle(rows):
    """Ceiling: on gaps, pick MoE when MoE-only, BC3 when Comp-only, else neither/both."""
    n = len(rows)
    n_oracle_correct = sum(
        1 for r in rows if r["stratum"] in ("both", "moe_only", "comp_only")
    )
    # Always-BC3 among all gaps: both + comp_only
    n_bc3 = sum(1 for r in rows if r["stratum"] in ("both", "comp_only"))
    # Always-MoE among all gaps: both + moe_only
    n_moe = sum(1 for r in rows if r["stratum"] in ("both", "moe_only"))
    return {
        "n_gap_genes": n,
        "oracle_correct_n": n_oracle_correct,
        "oracle_correct_rate": (n_oracle_correct / n) if n else None,
        "always_bc3_correct_n": n_bc3,
        "always_bc3_correct_rate": (n_bc3 / n) if n else None,
        "always_moe_correct_n": n_moe,
        "always_moe_correct_rate": (n_moe / n) if n else None,
        "oracle_lift_vs_bc3": (
            (n_oracle_correct - n_bc3) / n if n else None
        ),
        "oracle_lift_vs_moe": (
            (n_oracle_correct - n_moe) / n if n else None
        ),
        "definition": (
            "Oracle correct if stratum in {both, moe_only, comp_only}; "
            "lift vs always-BC3 = (oracle - always_bc3) / n_gaps"
        ),
    }


def c2_harm_by_length(rows):
    """Among Comp-correct gaps (both ∪ comp_only), rate MoE wrong (=comp_only), by length tertile."""
    lengths = [r["aa_length"] for r in rows if isinstance(r.get("aa_length"), float)]
    lo, hi = _length_tertile_bounds(lengths)
    by_t = defaultdict(lambda: {"comp_correct": 0, "moe_wrong_among_them": 0})
    n_comp_correct = 0
    n_moe_wrong = 0
    for r in rows:
        if r["stratum"] not in ("both", "comp_only"):
            continue
        n_comp_correct += 1
        if r["stratum"] == "comp_only":
            n_moe_wrong += 1
        t = _tertile(r.get("aa_length"), lo, hi)
        by_t[t]["comp_correct"] += 1
        if r["stratum"] == "comp_only":
            by_t[t]["moe_wrong_among_them"] += 1
    out = {
        "tertile_bounds_aa": {"lo": lo, "hi": hi},
        "overall": {
            "n_comp_correct": n_comp_correct,
            "n_moe_wrong": n_moe_wrong,
            "moe_harm_rate": (n_moe_wrong / n_comp_correct) if n_comp_correct else None,
        },
        "by_tertile": {},
    }
    for t, d in by_t.items():
        n = d["comp_correct"]
        out["by_tertile"][t] = {
            "n_comp_correct": n,
            "n_moe_wrong": d["moe_wrong_among_them"],
            "moe_harm_rate": (d["moe_wrong_among_them"] / n) if n else None,
        }
    return out


def c4_phenotype_rescue(rows):
    by_p = defaultdict(lambda: {"moe_only": 0, "neither": 0, "comp_only": 0, "both": 0})
    for r in rows:
        by_p[r.get("gap_phenotype") or "unknown"][r["stratum"]] += 1
    out = {}
    for p, c in by_p.items():
        cf = c["moe_only"] + c["neither"]
        out[p] = {
            **c,
            "composition_fail": cf,
            "moe_rescue_rate": (c["moe_only"] / cf) if cf else None,
        }
    return out


def length_within_stratum(rows, group_key):
    """Genome-mean Δ(aa_length) MoE-only − Neither within each group level."""
    levels = sorted({r.get(group_key) or "unknown" for r in rows})
    out = {}
    for level in levels:
        subset = [r for r in rows if (r.get(group_key) or "unknown") == level]
        block = gap_niche.enrich_continuous(subset, "aa_length")
        out[str(level)] = {
            "genome_mean_delta": block.get("genome_mean_delta"),
            "ci_lo": block.get("ci_lo"),
            "ci_hi": block.get("ci_hi"),
            "ci_excludes_0": block.get("ci_excludes_0"),
            "n_genomes_with_both": block.get("n_genomes_with_both"),
            "pos_pooled_mean": block.get("pos_pooled_mean"),
            "neg_pooled_mean": block.get("neg_pooled_mean"),
            "n_pos_genes": block.get("n_pos_genes"),
            "n_neg_genes": block.get("n_neg_genes"),
            "status": block.get("status"),
        }
    return out


def c3_genome_map(rows):
    by_g = defaultdict(lambda: {
        "moe_only": 0, "neither": 0, "comp_only": 0, "both": 0,
        "moe_lengths": [], "neither_lengths": [],
    })
    for r in rows:
        g = r["genome_id"]
        by_g[g][r["stratum"]] += 1
        L = r.get("aa_length")
        if isinstance(L, float) and math.isfinite(L):
            if r["stratum"] == "moe_only":
                by_g[g]["moe_lengths"].append(L)
            elif r["stratum"] == "neither":
                by_g[g]["neither_lengths"].append(L)
    out = {}
    for g, d in by_g.items():
        cf = d["moe_only"] + d["neither"]
        ml = d["moe_lengths"]
        nl = d["neither_lengths"]
        out[g] = {
            "moe_only": d["moe_only"],
            "neither": d["neither"],
            "comp_only": d["comp_only"],
            "both": d["both"],
            "rescue_rate": (d["moe_only"] / cf) if cf else None,
            "mean_aa_length_moe_only": (sum(ml) / len(ml)) if ml else None,
            "mean_aa_length_neither": (sum(nl) / len(nl)) if nl else None,
            "delta_mean_length": (
                (sum(ml) / len(ml) - sum(nl) / len(nl)) if ml and nl else None
            ),
        }
    return out


def c1_case_studies(rows, seed=20260721, n_per=20):
    rng = random.Random(seed)
    lengths = [
        r["aa_length"] for r in rows
        if isinstance(r.get("aa_length"), float) and math.isfinite(r["aa_length"])
    ]
    lo, hi = _length_tertile_bounds(lengths)
    cases = {}
    for stratum in ("moe_only", "neither", "comp_only"):
        pool = [r for r in rows if r["stratum"] == stratum]
        rng.shuffle(pool)
        picked = pool[:n_per]
        cases[stratum] = [
            {
                "query_cds_id": r["query_cds_id"],
                "genome_id": r["genome_id"],
                "aa_length": r.get("aa_length"),
                "length_tertile": _tertile(r.get("aa_length"), lo, hi),
                "gc_content": r.get("gc_content"),
                "broad_label": r.get("broad_label"),
                "primary_family_label": r.get("primary_family_label"),
                "multidomain": r.get("multidomain"),
                "gap_phenotype": r.get("gap_phenotype"),
                "routing_entropy": r.get("routing_entropy"),
            }
            for r in picked
        ]
    return {"seed": seed, "n_per_stratum": n_per, "tertile_bounds_aa": {"lo": lo, "hi": hi}, "cases": cases}


def render_md(payload):
    lines = [
        "# Gap niche Tier 1 + D2 follow-up",
        "",
        "**Generated:** {}".format(payload.get("generated_at")),
        "**Status:** {}".format(payload.get("status")),
        "**A snapshot source:** {}".format(payload.get("a_snapshot_source", "")),
        "",
        "Length niche remains **provisional**. No D1 / entropy GPU / product Pass.",
        "",
        "## D2 oracle",
        "",
    ]
    d2 = payload.get("d2_oracle") or {}
    for k, v in d2.items():
        lines.append("- {}: {}".format(k, v))
    lines.extend(["", "## C2 harm among composition-correct gaps", ""])
    c2 = payload.get("c2_harm") or {}
    ov = c2.get("overall") or {}
    lines.append(
        "- overall: n_comp_correct={} n_moe_wrong={} moe_harm_rate={}".format(
            ov.get("n_comp_correct"), ov.get("n_moe_wrong"), ov.get("moe_harm_rate"),
        )
    )
    lines.append("- tertile bounds (aa): {}".format(c2.get("tertile_bounds_aa")))
    for t, d in sorted((c2.get("by_tertile") or {}).items()):
        lines.append(
            "- {}: n_comp_correct={} n_moe_wrong={} moe_harm_rate={}".format(
                t, d.get("n_comp_correct"), d.get("n_moe_wrong"), d.get("moe_harm_rate"),
            )
        )
    lines.extend(["", "## C4 phenotype × rescue", ""])
    for p, d in sorted((payload.get("c4_phenotype") or {}).items()):
        lines.append(
            "- `{}`: moe_only={} neither={} rescue_rate={} comp_only={} both={}".format(
                p, d.get("moe_only"), d.get("neither"), d.get("moe_rescue_rate"),
                d.get("comp_only"), d.get("both"),
            )
        )
    lines.extend(["", "## Confounder: length Δ within phenotype", ""])
    for p, d in sorted((payload.get("length_within_phenotype") or {}).items()):
        lines.append(
            "- `{}`: delta={} CI=[{}, {}] excludes_0={} genomes={} "
            "moe_mean={} neither_mean={}".format(
                p, d.get("genome_mean_delta"), d.get("ci_lo"), d.get("ci_hi"),
                d.get("ci_excludes_0"), d.get("n_genomes_with_both"),
                d.get("pos_pooled_mean"), d.get("neg_pooled_mean"),
            )
        )
    lines.extend(["", "## Confounder: length Δ within multidomain flag", ""])
    for p, d in sorted((payload.get("length_within_multidomain") or {}).items()):
        lines.append(
            "- `{}`: delta={} CI=[{}, {}] excludes_0={} genomes={}".format(
                p, d.get("genome_mean_delta"), d.get("ci_lo"), d.get("ci_hi"),
                d.get("ci_excludes_0"), d.get("n_genomes_with_both"),
            )
        )
    a = payload.get("from_enrichment_a") or {}
    lines.extend(["", "## A enrichment snapshot (length / Q2 / GC)", ""])
    for key in (
        "q3_aa_length_vs_neither", "q2_multidomain_vs_neither",
        "q3_gc_content_vs_neither", "q1_routing_entropy_vs_neither",
    ):
        b = (a.get("enrichments") or {}).get(key) or {}
        lines.append(
            "- {}: delta={} CI=[{}, {}] pos_mean={} neg_mean={}".format(
                key, b.get("genome_mean_delta"), b.get("ci_lo"), b.get("ci_hi"),
                b.get("pos_pooled_mean"), b.get("neg_pooled_mean"),
            )
        )

    # C3: compact genome map (all genomes; sorted by rescue rate)
    c3 = payload.get("c3_genome_map") or {}
    lines.extend([
        "",
        "## C3 per-genome rescue × mean length",
        "",
        "| genome | moe_only | neither | rescue_rate | mean_len_moe | mean_len_neither | delta_len |",
        "|--------|--------:|--------:|------------:|-------------:|-----------------:|----------:|",
    ])
    ranked = sorted(
        c3.items(),
        key=lambda kv: (
            -(kv[1].get("rescue_rate") or -1),
            kv[0],
        ),
    )
    for g, d in ranked:
        lines.append(
            "| {} | {} | {} | {} | {} | {} | {} |".format(
                g,
                d.get("moe_only"),
                d.get("neither"),
                "{:.4f}".format(d["rescue_rate"]) if d.get("rescue_rate") is not None else "",
                "{:.1f}".format(d["mean_aa_length_moe_only"])
                if d.get("mean_aa_length_moe_only") is not None else "",
                "{:.1f}".format(d["mean_aa_length_neither"])
                if d.get("mean_aa_length_neither") is not None else "",
                "{:.1f}".format(d["delta_mean_length"])
                if d.get("delta_mean_length") is not None else "",
            )
        )

    lines.extend(["", "## C1 case study counts", ""])
    c1 = payload.get("c1_case_studies") or {}
    for s, cases in (c1.get("cases") or {}).items():
        lines.append("- {}: n={}".format(s, len(cases)))
    lines.append("")
    return "\n".join(lines)


def _prefer_a_snapshot(fresh_a, enrichment_json_path):
    """Prefer in-memory A; use disk only if fresh rebuild is not ok (reviewer F1)."""
    if fresh_a.get("status") == "ok":
        return fresh_a, "in_memory"
    if enrichment_json_path and os.path.isfile(enrichment_json_path):
        try:
            with open(enrichment_json_path) as f:
                disk_a = json.load(f)
            if disk_a.get("status") == "ok":
                return disk_a, "disk_fallback_fresh_not_ok"
        except Exception:
            pass
    return fresh_a, "in_memory_incomplete"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument(
        "--predictions",
        default="phase0/retrieval_phase2/gap_confirm/gap_moe_vs_bc3_predictions.tsv",
    )
    p.add_argument("--metadata", default="phase0/cds_phase2/cds_metadata.tsv")
    p.add_argument(
        "--diamond-per-query",
        default="phase0/diamond_phase2/confirm/diamond_per_query.tsv",
    )
    p.add_argument("--panel", default="phase0/data/phase2_panel_genomes.tsv")
    p.add_argument("--f5", default="phase0/features_phase2/F5.npy")
    p.add_argument("--cds-ids", default="phase0/cds_phase2/cds_metadata.tsv")
    p.add_argument(
        "--enrichment-json",
        default="phase0/reports/gap_niche_enrichment.json",
        help="Disk A used only if in-memory rebuild is not status=ok",
    )
    p.add_argument("--out-json", default="phase0/reports/gap_niche_tier1_d2.json")
    p.add_argument("--out-md", default="phase0/reports/gap_niche_tier1_d2.md")
    p.add_argument(
        "--sync-team-reviews",
        default="team_reviews/artifacts",
        help="Also write copies here for Dori/git review",
    )
    p.add_argument("--seed", type=int, default=20260721)
    p.add_argument("--n-cases", type=int, default=20)
    args = p.parse_args(argv)

    meta = args.metadata if os.path.isfile(args.metadata) else None
    diamond = args.diamond_per_query if os.path.isfile(args.diamond_per_query) else None
    panel = args.panel if os.path.isfile(args.panel) else None
    f5 = args.f5 if args.f5 and os.path.isfile(args.f5) else None
    cds_ids = args.cds_ids if args.cds_ids and os.path.isfile(args.cds_ids) else None

    exit_code = 0
    if not os.path.isfile(args.predictions):
        payload = {
            "generated_at": _utc_now(),
            "status": "missing_predictions",
            "decision_note": "Run on LRC with Phase 2 gap predictions.",
        }
        exit_code = 1
    else:
        a_fresh, rows = build_rows(
            args.predictions, meta, diamond, panel, f5=f5, cds_ids=cds_ids,
        )
        if a_fresh.get("status") == "panel_mismatch":
            payload = a_fresh
            exit_code = 1
        else:
            a_payload, a_src = _prefer_a_snapshot(a_fresh, args.enrichment_json)
            for r in rows:
                r["multidomain_str"] = "multidomain" if r.get("multidomain") else "single_domain"
            payload = {
                "generated_at": _utc_now(),
                "status": "ok",
                "predictions": args.predictions,
                "a_snapshot_source": a_src,
                "from_enrichment_a": {
                    "counts": a_payload.get("counts"),
                    "composition_fail_rescue": a_payload.get("composition_fail_rescue"),
                    "decision": a_payload.get("decision"),
                    "enrichments": a_payload.get("enrichments"),
                    "q4_phenotype_join": a_payload.get("q4_phenotype_join"),
                },
                "d2_oracle": d2_oracle(rows),
                "c2_harm": c2_harm_by_length(rows),
                "c3_genome_map": c3_genome_map(rows),
                "c4_phenotype": c4_phenotype_rescue(rows),
                "length_within_phenotype": length_within_stratum(rows, "gap_phenotype"),
                "length_within_multidomain": length_within_stratum(rows, "multidomain_str"),
                "c1_case_studies": c1_case_studies(rows, seed=args.seed, n_per=args.n_cases),
                "claim_boundary": (
                    "Provisional length niche diagnostics only; no D1 / B / product Pass."
                ),
            }

    os.makedirs(os.path.dirname(args.out_json) or ".", exist_ok=True)
    with open(args.out_json, "w") as f:
        json.dump(payload, f, indent=2, sort_keys=True)
        f.write("\n")
    with open(args.out_md, "w") as f:
        f.write(render_md(payload))
        f.write("\n")

    if args.sync_team_reviews:
        sync = args.sync_team_reviews
        os.makedirs(sync, exist_ok=True)
        for src, name in (
            (args.out_json, "gap_niche_tier1_d2.json"),
            (args.out_md, "gap_niche_tier1_d2.md"),
        ):
            dst = os.path.join(sync, name)
            with open(src) as fsrc, open(dst, "w") as fdst:
                fdst.write(fsrc.read())
        for name in ("gap_niche_enrichment.json", "gap_niche_enrichment.md"):
            src = os.path.join("phase0/reports", name)
            if os.path.isfile(src):
                dst = os.path.join(sync, name)
                with open(src) as fsrc, open(dst, "w") as fdst:
                    fdst.write(fsrc.read())

    print("wrote", args.out_json)
    print("wrote", args.out_md)
    print("a_snapshot_source", payload.get("a_snapshot_source", payload.get("status")))
    if payload.get("status") == "ok":
        d2 = payload.get("d2_oracle") or {}
        print("oracle_lift_vs_bc3", d2.get("oracle_lift_vs_bc3"))
        print(
            "c2_overall_harm",
            (payload.get("c2_harm") or {}).get("overall", {}).get("moe_harm_rate"),
        )
        q3 = ((payload.get("from_enrichment_a") or {}).get("enrichments") or {}).get(
            "q3_aa_length_vs_neither"
        ) or {}
        print(
            "length_delta", q3.get("genome_mean_delta"),
            "CI", q3.get("ci_lo"), q3.get("ci_hi"),
            "means", q3.get("pos_pooled_mean"), q3.get("neg_pooled_mean"),
        )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
