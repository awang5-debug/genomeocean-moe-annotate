#!/usr/bin/env python3
"""Concordant MoE-rescue complementarity dossier (non-product).

Primary value set:
  R_concordant = MoE-only(broad_mv_k10) ∩ MoE-only(hit_at_10)
Primary contrast: R_concordant vs Neither(broad_mv_k10)

Runs locked multi-def strata, help/harm, D2 oracle ceiling, and Q1–Q5 niches
(length, GC, phenotype, entropy tertiles, genome/genus). Never authorizes
product Pass or entropy-weighted re-extract.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import logging
import math
import shutil
import sys
from collections import defaultdict
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("concordant_rescue")

MIN_CONCORDANT = 50
MIN_LEVEL_N = 20
POS = "moe_only"
NEG = "neither"


def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gap_sens = _load_mod("gap_sens67", _HERE / "63_gap_metric_label_sensitivity.py")
gap_niche = _load_mod("gap_niche67", _HERE / "56_gap_niche_enrichment.py")
tier1 = _load_mod("tier1_67", _HERE / "62_gap_niche_tier1_d2.py")


def _sha_ids(ids) -> str | None:
    ids = sorted(ids)
    if not ids:
        return None
    return hashlib.sha256(("\n".join(ids)).encode()).hexdigest()


def _success_maps(
    sealed_rows: list[dict],
    moe_pq: dict[str, dict],
    bc3_pq: dict[str, dict],
    moe_method: str = "MoE_gap",
    bc3_method: str = "BC3_aa",
) -> dict:
    moe_pred = gap_sens.index_predictions(sealed_rows, moe_method)
    bc3_pred = gap_sens.index_predictions(sealed_rows, bc3_method)

    moe_broad: dict[str, bool] = {}
    bc3_broad: dict[str, bool] = {}
    for qid in set(moe_pred) & set(bc3_pred):
        m = gap_sens.sealed_broad_correct(moe_pred[qid])
        c = gap_sens.sealed_broad_correct(bc3_pred[qid])
        if m is None or c is None:
            continue
        moe_broad[qid] = bool(m)
        bc3_broad[qid] = bool(c)

    moe_hit: dict[str, bool] = {}
    bc3_hit: dict[str, bool] = {}
    moe_prec: dict[str, bool] = {}
    bc3_prec: dict[str, bool] = {}
    for qid in set(moe_pq) & set(bc3_pq) & set(moe_broad):
        mh, _ = gap_sens.success_hit_prec(moe_pq[qid], kind="hit")
        ch, _ = gap_sens.success_hit_prec(bc3_pq[qid], kind="hit")
        mp, _ = gap_sens.success_hit_prec(moe_pq[qid], kind="prec_ge")
        cp, _ = gap_sens.success_hit_prec(bc3_pq[qid], kind="prec_ge")
        if mh is not None and ch is not None:
            moe_hit[qid] = bool(mh)
            bc3_hit[qid] = bool(ch)
        if mp is not None and cp is not None:
            moe_prec[qid] = bool(mp)
            bc3_prec[qid] = bool(cp)

    return {
        "broad_mv_k10": {"moe": moe_broad, "bc3": bc3_broad},
        "hit_at_10": {"moe": moe_hit, "bc3": bc3_hit},
        "precision_at_10_ge_0.5": {"moe": moe_prec, "bc3": bc3_prec},
    }


def _neither_set(moe_ok: dict, bc3_ok: dict) -> set:
    return {
        qid for qid in set(moe_ok) & set(bc3_ok)
        if (not moe_ok[qid]) and (not bc3_ok[qid])
    }


def _comp_only_set(moe_ok: dict, bc3_ok: dict) -> set:
    return {
        qid for qid in set(moe_ok) & set(bc3_ok)
        if (not moe_ok[qid]) and bc3_ok[qid]
    }


def _tertile_bounds(values):
    vals = sorted(v for v in values if v is not None and math.isfinite(v))
    if len(vals) < 3:
        return None, None
    n = len(vals)
    return vals[n // 3], vals[(2 * n) // 3]


def _tertile_label(v, lo, hi) -> str:
    if v is None or not math.isfinite(v) or lo is None or hi is None:
        return "unknown"
    if v <= lo:
        return "low"
    if v <= hi:
        return "mid"
    return "high"


def tertile_rescue_table(
    rows,
    field: str,
    *,
    pos: str = POS,
    neg: str = NEG,
    min_level_n: int = MIN_LEVEL_N,
) -> dict:
    vals = []
    for r in rows:
        if r["stratum"] not in (pos, neg):
            continue
        try:
            fv = float(r.get(field))
        except (TypeError, ValueError):
            continue
        if math.isfinite(fv):
            vals.append(fv)
    lo, hi = _tertile_bounds(vals)
    levels = {lab: {"n_pos": 0, "n_neg": 0} for lab in ("low", "mid", "high", "unknown")}
    for r in rows:
        if r["stratum"] not in (pos, neg):
            continue
        try:
            fv = float(r.get(field))
        except (TypeError, ValueError):
            fv = float("nan")
        lab = _tertile_label(fv, lo, hi)
        if r["stratum"] == pos:
            levels[lab]["n_pos"] += 1
        else:
            levels[lab]["n_neg"] += 1
    out_levels = {}
    for lab, d in levels.items():
        n = d["n_pos"] + d["n_neg"]
        out_levels[lab] = {
            **d,
            "n_contrast": n,
            "rescue_rate": (d["n_pos"] / n) if n else None,
            "interpretable": n >= min_level_n and lab != "unknown",
        }
    return {
        "field": field,
        "bounds": {"lo": lo, "hi": hi},
        "levels": out_levels,
        "note": "Descriptive across ALL tertiles; not a low-only filter.",
    }


def purity_supporting(concordant, neither, moe_pq: dict) -> dict:
    def mean_purity(ids) -> float | None:
        vals = []
        for qid in ids:
            r = moe_pq.get(qid) or {}
            raw = r.get("topk_broad_purity") or r.get("confidence_score") or ""
            if raw == "":
                continue
            try:
                vals.append(float(raw))
            except ValueError:
                continue
        return (sum(vals) / len(vals)) if vals else None

    return {
        "role": "supporting_only_unweighted_primary",
        "concordant_mean_purity": mean_purity(concordant),
        "neither_mean_purity": mean_purity(neither),
        "n_concordant_with_purity": sum(
            1 for q in concordant
            if (moe_pq.get(q) or {}).get("topk_broad_purity")
            or (moe_pq.get(q) or {}).get("confidence_score")
        ),
    }


def genus_map(rows, cds_meta: dict) -> dict:
    by_g = defaultdict(lambda: {"moe_only": 0, "neither": 0})
    for r in rows:
        if r["stratum"] not in (POS, NEG):
            continue
        cm = cds_meta.get(r["query_cds_id"], {})
        genus = (cm.get("genus") or r.get("genus") or "unknown").strip() or "unknown"
        by_g[genus][r["stratum"]] += 1
    out = {}
    for g, d in sorted(by_g.items()):
        tot = d["moe_only"] + d["neither"]
        out[g] = {
            **d,
            "composition_fail": tot,
            "rescue_rate": (d["moe_only"] / tot) if tot else None,
        }
    return out


def power_status(n_concordant: int, n_genomes_both: int) -> str:
    if n_concordant < MIN_CONCORDANT:
        return "underpowered_concordant"
    if n_genomes_both < 2:
        return "underpowered_genomes"
    return "powered"


def build_dossier(
    *,
    sealed_rows,
    moe_pq_rows,
    bc3_pq_rows,
    cds_meta: dict,
    pred_meta: dict,
    entropy_map: dict,
    moe_view: str = "F7_pca20",
    bc3_view: str = "BC3_aa",
    moe_family_pq_rows: list | None = None,
    bc3_family_pq_rows: list | None = None,
) -> dict:
    moe_pq = gap_sens.index_per_query(moe_pq_rows, moe_view)
    bc3_pq = gap_sens.index_per_query(bc3_pq_rows, "")
    if not bc3_pq:
        bc3_pq = gap_sens.index_per_query(bc3_pq_rows, bc3_view)

    maps = _success_maps(sealed_rows, moe_pq, bc3_pq)
    genomes = {}
    for qid, m in cds_meta.items():
        if m.get("genome_id"):
            genomes[qid] = m["genome_id"]
    for qid, m in pred_meta.items():
        genomes.setdefault(qid, m.get("genome_id") or "unknown")

    def_blocks = {}
    moe_only_sets = {}
    for name, pair in maps.items():
        moe_ok, bc3_ok = pair["moe"], pair["bc3"]
        if not moe_ok or not bc3_ok:
            def_blocks[name] = {
                "definition_id": name,
                "status": "incomplete",
                "counts": {},
                "n_moe_only": 0,
            }
            moe_only_sets[name] = set()
            continue
        block = gap_sens.analyze_definition(name, moe_ok, bc3_ok, genomes)
        def_blocks[name] = {k: v for k, v in block.items() if not k.startswith("_")}
        moe_only_sets[name] = block.get("_moe_only_set") or set()

    broad_moe = moe_only_sets.get("broad_mv_k10") or set()
    hit_moe = moe_only_sets.get("hit_at_10") or set()
    prec_moe = moe_only_sets.get("precision_at_10_ge_0.5") or set()
    neither_broad = _neither_set(
        maps["broad_mv_k10"]["moe"], maps["broad_mv_k10"]["bc3"],
    ) if maps["broad_mv_k10"]["moe"] else set()
    neither_hit = _neither_set(
        maps["hit_at_10"]["moe"], maps["hit_at_10"]["bc3"],
    ) if maps["hit_at_10"]["moe"] else set()
    neither_concordant = neither_broad & neither_hit
    comp_broad = _comp_only_set(
        maps["broad_mv_k10"]["moe"], maps["broad_mv_k10"]["bc3"],
    ) if maps["broad_mv_k10"]["moe"] else set()

    r_concordant = broad_moe & hit_moe
    r_triple = r_concordant & prec_moe
    r_broad_only = broad_moe - hit_moe

    # Optional family MoE-only ∩ R_concordant (post-family refresh)
    r_family: set = set()
    family_block: dict = {
        "status": "incomplete",
        "reason": "phase2_family_labels_or_per_query_missing",
    }
    n_with_family = sum(
        1 for m in cds_meta.values()
        if (m.get("primary_family_label") or "").strip()
    )
    if moe_family_pq_rows and bc3_family_pq_rows and n_with_family > 0:
        fam_map = {
            cid: (m.get("primary_family_label") or "")
            for cid, m in cds_meta.items()
        }
        mf = gap_sens.index_per_query(moe_family_pq_rows, "")
        cf = gap_sens.index_per_query(bc3_family_pq_rows, "")
        moe_fam: dict[str, bool] = {}
        bc3_fam: dict[str, bool] = {}
        for qid in set(mf) & set(cf):
            m_ok, _ = gap_sens.success_from_mv(
                qid, gap_sens._nbr_ids(mf[qid]), fam_map, fam_map,
            )
            c_ok, _ = gap_sens.success_from_mv(
                qid, gap_sens._nbr_ids(cf[qid]), fam_map, fam_map,
            )
            if m_ok is None or c_ok is None:
                continue
            moe_fam[qid] = bool(m_ok)
            bc3_fam[qid] = bool(c_ok)
        if moe_fam and bc3_fam:
            fam_an = gap_sens.analyze_definition(
                "family_mv_k10", moe_fam, bc3_fam, genomes,
            )
            family_moe = fam_an.get("_moe_only_set") or set()
            r_family = family_moe & r_concordant
            family_block = {
                k: v for k, v in fam_an.items() if not k.startswith("_")
            }
            family_block["n_r_family_concordant"] = len(r_family)
            family_block["r_family_sha256"] = _sha_ids(r_family)
        else:
            family_block = {
                "status": "incomplete",
                "reason": "family_per_query_no_evaluable_pairs",
            }
    elif n_with_family > 0:
        family_block = {
            "status": "incomplete",
            "reason": "family_per_query_missing_for_refresh",
            "n_metadata_with_family": n_with_family,
        }

    # Remote rescue slice (exclude missing identity)
    remote_slice = _remote_rescue_slice(r_concordant, neither_broad, pred_meta)

    j_broad_hit = gap_sens.jaccard(broad_moe, hit_moe)
    j_broad_prec = gap_sens.jaccard(broad_moe, prec_moe)

    def _run_contrast(pos_ids, neg_ids):
        strata = {}
        for qid in pos_ids:
            strata[qid] = POS
        for qid in neg_ids:
            strata[qid] = NEG
        rows = gap_niche.build_gene_table(strata, pred_meta, cds_meta, entropy_map)
        for r in rows:
            cm = cds_meta.get(r["query_cds_id"], {})
            r["genus"] = cm.get("genus") or ""
        q1 = gap_niche.enrich_continuous(rows, "routing_entropy", pos=POS, neg=NEG)
        q2 = gap_niche.enrich_binary(
            rows, "multidomain", lambda r: bool(r.get("multidomain")),
            pos=POS, neg=NEG,
        )
        n_md = sum(1 for r in rows if r.get("multidomain"))
        if n_md == 0:
            q2 = dict(q2)
            q2["status"] = "incomplete"
            q2["reason"] = "phase2_multidomain_labels_missing_or_empty"
            q2["note"] = (
                "Do not interpret delta≈0 as a null enrichment — multidomain "
                "flags are unavailable on Phase2 metadata."
            )
        q3_len = gap_niche.enrich_continuous(rows, "aa_length", pos=POS, neg=NEG)
        q3_gc = gap_niche.enrich_continuous(rows, "gc_content", pos=POS, neg=NEG)
        q4 = gap_niche.enrich_categorical(
            rows, "gap_phenotype", pos=POS, neg=NEG, min_level_n=MIN_LEVEL_N,
        )
        q2_broad = gap_niche.enrich_categorical(
            rows, "broad_label", pos=POS, neg=NEG, min_level_n=MIN_LEVEL_N,
        )
        q5_counts = defaultdict(lambda: {POS: 0, NEG: 0})
        for r in rows:
            q5_counts[r["genome_id"]][r["stratum"]] += 1
        q5 = {
            g: {
                "moe_only": d[POS],
                "neither": d[NEG],
                "composition_fail": d[POS] + d[NEG],
                "rescue_rate": (
                    d[POS] / (d[POS] + d[NEG]) if (d[POS] + d[NEG]) else None
                ),
            }
            for g, d in sorted(q5_counts.items())
        }
        n_genomes_both = sum(
            1 for d in q5.values() if d["moe_only"] > 0 and d["neither"] > 0
        )
        return {
            "rows": rows,
            "q1_routing_entropy": q1,
            "q2_multidomain": q2,
            "q2_broad_label": q2_broad,
            "q3_aa_length": q3_len,
            "q3_gc_content": q3_gc,
            "q4_gap_phenotype": q4,
            "q5_per_genome": q5,
            "q5_n_genomes_with_both": n_genomes_both,
            "q5_genus_supporting": genus_map(rows, cds_meta),
            "entropy_tertiles_all_levels": tertile_rescue_table(rows, "routing_entropy"),
            "length_tertiles": tertile_rescue_table(rows, "aa_length"),
            "gc_tertiles": tertile_rescue_table(rows, "gc_content"),
        }

    primary = _run_contrast(r_concordant, neither_broad)
    secondary = _run_contrast(r_concordant, neither_concordant)

    def _fragile_fields(pri: dict, sec: dict) -> list:
        fragile = []
        for key in ("q1_routing_entropy", "q3_aa_length", "q3_gc_content", "q2_multidomain"):
            p, s = pri.get(key) or {}, sec.get(key) or {}
            if p.get("status") != "ok" or p.get("genome_mean_delta") is None:
                continue
            if not p.get("ci_excludes_0"):
                continue
            # Primary shows CI signal; secondary missing/opposite → control-fragile
            sd = s.get("genome_mean_delta")
            if s.get("status") != "ok" or sd is None:
                fragile.append(key)
                continue
            if (p["genome_mean_delta"] > 0) != (sd > 0):
                fragile.append(key)
            elif not s.get("ci_excludes_0"):
                fragile.append(key)
        return fragile

    control_fragile_fields = _fragile_fields(primary, secondary)

    help_harm = {
        "definition": "broad_mv_k10",
        "n_moe_only": len(broad_moe),
        "n_comp_only": len(comp_broad),
        "n_neither": len(neither_broad),
        "help_over_harm_ratio": (
            len(broad_moe) / len(comp_broad) if comp_broad else None
        ),
        "note": "Absolute Comp-only harm typically exceeds MoE-only help.",
    }
    help_harm_concordant = {
        "n_concordant_help": len(r_concordant),
        "n_comp_only_broad_harm": len(comp_broad),
        "harm_to_help_ratio": (
            len(comp_broad) / len(r_concordant) if r_concordant else None
        ),
        "note": (
            "Concordant-scale help vs absolute Comp-only harm; blocks soft "
            "product/D1 temptation from niche plots (~20:1 if n≈208 vs 4081)."
        ),
        "expected_n_concordant_approx": (
            "Jaccard is |A∩B|/|A∪B|; |A∩B|≈J(|A|+|B|)/(1+J) ≈208 from "
            "sealed 1545∩1422 at J≈0.075 — not Jaccard×1545."
        ),
    }

    oracle_rows = []
    for qid in set(maps["broad_mv_k10"]["moe"]) & set(maps["broad_mv_k10"]["bc3"]):
        m = maps["broad_mv_k10"]["moe"][qid]
        c = maps["broad_mv_k10"]["bc3"][qid]
        if m and c:
            st = "both"
        elif m and not c:
            st = "moe_only"
        elif c and not m:
            st = "comp_only"
        else:
            st = "neither"
        oracle_rows.append({"stratum": st})
    d2 = tier1.d2_oracle(oracle_rows)

    counts = {
        "moe_only": len(r_concordant),
        "neither": len(neither_broad),
        "comp_only": len(comp_broad),
        "both": 0,
    }
    rescue = gap_niche.composition_fail_rescue_summary(
        counts, primary["q5_per_genome"],
    )
    n_genomes_both = primary["q5_n_genomes_with_both"]
    status = power_status(len(r_concordant), n_genomes_both)

    if status != "powered":
        decision = {
            "decision": "underpowered_stop",
            "hypotheses": [],
            "secondary_notes": [],
            "pursue_entropy_weighted_arm": False,
            "product_pass_authorized": False,
            "claim_scope": "non_product_complementarity",
            "rationale": (
                f"status={status}; niche hypothesis IDs suppressed. "
                "Descriptive tables may still be reported."
            ),
        }
    else:
        q5_for_decide = {
            g: {
                "moe_only": d["moe_only"], "neither": d["neither"],
                "comp_only": 0, "both": 0,
            }
            for g, d in primary["q5_per_genome"].items()
        }
        decision = gap_niche.decide_hypotheses(
            primary["q1_routing_entropy"],
            primary["q2_multidomain"],
            primary["q3_aa_length"],
            {"status": "incomplete"},
            q5_for_decide,
            rescue,
        )
        # Never promote multidomain hyp when Q2 incomplete
        if (primary["q2_multidomain"] or {}).get("status") == "incomplete":
            decision["hypotheses"] = [
                h for h in (decision.get("hypotheses") or [])
                if h.get("id") != "H_multidomain_rescue"
            ]
        decision["pursue_entropy_weighted_arm"] = False
        decision["product_pass_authorized"] = False
        decision["claim_scope"] = "non_product_complementarity"

    decision["pursue_entropy_weighted_arm"] = False
    decision["product_pass_authorized"] = False
    if j_broad_hit is not None and j_broad_hit < 0.5:
        decision["broad_definition_conditional"] = True
        decision["jaccard_broad_vs_hit"] = j_broad_hit
    if control_fragile_fields:
        decision["control_fragile"] = True
        decision["control_fragile_fields"] = control_fragile_fields
        decision["control_fragile_note"] = (
            "Primary (vs Neither broad) signals not replicated on "
            "Neither_concordant secondary control."
        )

    hyp_passed = bool(decision.get("hypotheses"))
    power_ok = status == "powered"

    return {
        "claim": "moe_concordant_rescue_dossier",
        "claim_scope": "non_product_complementarity",
        "product_pass_authorized": False,
        "pursue_entropy_weighted_arm": False,
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "status": status,
        "power_floors_met": power_ok,
        "niche_hypotheses_passed": hyp_passed,
        "niches_claimable": hyp_passed,  # deprecated: was power-only; now = hyps passed
        "power_floors": {
            "min_concordant": MIN_CONCORDANT,
            "min_level_n": MIN_LEVEL_N,
            "min_genomes_with_both": 2,
        },
        "sets": {
            "n_concordant": len(r_concordant),
            "n_triple": len(r_triple),
            "n_broad_only_fragile": len(r_broad_only),
            "n_neither_broad": len(neither_broad),
            "n_neither_hit": len(neither_hit),
            "n_neither_concordant": len(neither_concordant),
            "concordant_sha256": _sha_ids(r_concordant),
            "triple_sha256": _sha_ids(r_triple),
            "broad_only_sha256": _sha_ids(r_broad_only),
            "neither_concordant_sha256": _sha_ids(neither_concordant),
            "expected_n_concordant_note": (
                "|A∩B|≈J(|A|+|B|)/(1+J)≈208 from sealed counts; "
                "not Jaccard×|MoE-only_broad|"
            ),
        },
        "jaccard": {
            "broad_mv_k10_vs_hit_at_10": j_broad_hit,
            "broad_mv_k10_vs_precision_at_10_ge_0.5": j_broad_prec,
            "broad_conditional_if_jaccard_lt_0.5": (
                j_broad_hit is not None and j_broad_hit < 0.5
            ),
        },
        "definitions": def_blocks,
        "family_mv_k10": family_block,
        "r_family_concordant": {
            "n": len(r_family),
            "definition": "MoE-only(family_mv_k10) ∩ R_concordant",
            "sha256": _sha_ids(r_family) if r_family else None,
        },
        "remote_rescue_slice": remote_slice,
        "refresh_note": (
            "Post-family refresh: Q2 multidomain uses Pfam/architecture on "
            "metadata; remote slice excludes missing max_atlas_identity."
        ),
        "help_harm_absolute": help_harm,
        "help_harm_concordant_vs_comp_only": help_harm_concordant,
        "d2_oracle": d2,
        "purity_supporting": purity_supporting(
            r_concordant, neither_broad, moe_pq,
        ),
        "niches": {
            **{k: v for k, v in primary.items() if k != "rows"},
            "contrast": "R_concordant vs Neither(broad_mv_k10)",
        },
        "niches_secondary_neither_concordant": {
            **{k: v for k, v in secondary.items() if k != "rows"},
            "contrast": "R_concordant vs Neither_concordant",
            "definition": "Neither(broad) ∩ Neither(hit)",
            "control_fragile_fields": control_fragile_fields,
        },
        "composition_fail_rescue": rescue,
        "decision": decision,
        "primary_contrast": "R_concordant vs Neither(broad_mv_k10)",
        "secondary_contrast": "R_concordant vs Neither(broad)∩Neither(hit)",
        "metric_path": "unweighted_locked_defs",
        "forbidden": [
            "moe_product_pass",
            "DIAMOND_MoE_BC3",
            "length_D1",
            "entropy_gpu",
            "panel_expansion",
            "low_entropy_only_filter",
            "single_metric_niche_pass",
        ],
    }


def render_md(pkg: dict) -> str:
    s = pkg.get("sets") or {}
    j = pkg.get("jaccard") or {}
    hh = pkg.get("help_harm_absolute") or {}
    hhc = pkg.get("help_harm_concordant_vs_comp_only") or {}
    d2 = pkg.get("d2_oracle") or {}
    niches = pkg.get("niches") or {}
    niches2 = pkg.get("niches_secondary_neither_concordant") or {}
    dec = pkg.get("decision") or {}
    lines = [
        "# MoE concordant rescue complementarity dossier (non-product)",
        "",
        f"**status:** `{pkg.get('status')}`  ",
        f"**power_floors_met:** `{pkg.get('power_floors_met')}`  ",
        f"**niche_hypotheses_passed:** `{pkg.get('niche_hypotheses_passed')}`  ",
        f"**product_pass_authorized:** `{pkg.get('product_pass_authorized')}`  ",
        f"**pursue_entropy_weighted_arm:** `{pkg.get('pursue_entropy_weighted_arm')}`",
        "",
        "## Claim scope",
        "",
        "Complementarity where DIAMOND and composition fail, under multi-def "
        "concordance. MoE is not the default gap filler; this dossier never "
        "authorizes product Pass.",
        "",
        "## Concordant sets",
        "",
        f"- R_concordant (broad ∩ hit MoE-only): `{s.get('n_concordant')}`  ",
        f"- R_triple (+ precision@10): `{s.get('n_triple')}`  ",
        f"- R_broad_only (metric-fragile): `{s.get('n_broad_only_fragile')}`  ",
        f"- Neither(broad): `{s.get('n_neither_broad')}`  ",
        f"- Neither(hit): `{s.get('n_neither_hit')}`  ",
        f"- Neither_concordant (broad ∩ hit): `{s.get('n_neither_concordant')}`  ",
        f"- Jaccard broad vs hit: `{j.get('broad_mv_k10_vs_hit_at_10')}`  ",
        f"- broad_conditional: `{j.get('broad_conditional_if_jaccard_lt_0.5')}`  ",
        f"- N note: `{s.get('expected_n_concordant_note')}`",
        "",
        "## Help / harm",
        "",
        "### Absolute (broad MoE-only vs Comp-only)",
        "",
        f"- MoE-only: `{hh.get('n_moe_only')}`  ",
        f"- Comp-only: `{hh.get('n_comp_only')}`  ",
        f"- Neither: `{hh.get('n_neither')}`",
        "",
        "### Concordant help vs Comp-only harm (A3)",
        "",
        f"- n(R_concordant): `{hhc.get('n_concordant_help')}`  ",
        f"- n(Comp-only broad): `{hhc.get('n_comp_only_broad_harm')}`  ",
        f"- harm:help ratio: `{hhc.get('harm_to_help_ratio')}`",
        "",
        "## D2 oracle ceiling",
        "",
        f"- oracle_lift_vs_bc3: `{d2.get('oracle_lift_vs_bc3')}`  ",
        f"- always_bc3_rate: `{d2.get('always_bc3_correct_rate')}`  ",
        f"- always_moe_rate: `{d2.get('always_moe_correct_rate')}`",
        "",
        "## Niches — primary (R_concordant vs Neither broad)",
        "",
    ]
    for key in (
        "q1_routing_entropy", "q3_aa_length", "q3_gc_content", "q2_multidomain",
    ):
        block = niches.get(key) or {}
        extra = ""
        if key == "q2_multidomain" and block.get("status") == "incomplete":
            extra = f" reason=`{block.get('reason')}`"
        lines.append(
            f"- `{key}`: delta=`{block.get('genome_mean_delta')}` "
            f"CI=[`{block.get('ci_lo')}`, `{block.get('ci_hi')}`] "
            f"status=`{block.get('status')}` genomes=`{block.get('n_genomes_with_both')}`"
            f"{extra}"
        )
    lines.extend([
        "",
        f"- q5 genomes with both strata: `{niches.get('q5_n_genomes_with_both')}`",
        "",
        "### Q4 phenotype (primary)",
        "",
    ])
    q4 = (niches.get("q4_gap_phenotype") or {}).get("levels") or {}
    if not q4:
        lines.append("- (empty)")
    for lab, d in sorted(q4.items()):
        lines.append(
            f"- `{lab}`: n={d.get('n_contrast')} pos_frac={d.get('pos_fraction')} "
            f"interpretable={d.get('interpretable')}"
        )
    lines.extend([
        "",
        "### Entropy tertiles (all levels; descriptive)",
        "",
    ])
    et = (niches.get("entropy_tertiles_all_levels") or {}).get("levels") or {}
    for lab, d in et.items():
        lines.append(
            f"- {lab}: n={d.get('n_contrast')} rescue_rate={d.get('rescue_rate')} "
            f"interpretable={d.get('interpretable')}"
        )
    lines.extend([
        "",
        "## Niches — secondary (R_concordant vs Neither_concordant)",
        "",
        f"contrast: `{niches2.get('contrast')}`  ",
        f"control_fragile_fields: `{niches2.get('control_fragile_fields')}`",
        "",
    ])
    for key in (
        "q1_routing_entropy", "q3_aa_length", "q3_gc_content", "q2_multidomain",
    ):
        block = niches2.get(key) or {}
        lines.append(
            f"- `{key}`: delta=`{block.get('genome_mean_delta')}` "
            f"status=`{block.get('status')}` "
            f"ci_excludes_0=`{block.get('ci_excludes_0')}`"
        )
    lines.extend([
        "",
        "## Decision",
        "",
        f"- decision: `{dec.get('decision')}`  ",
        f"- hypotheses: `{[h.get('id') for h in (dec.get('hypotheses') or [])]}`  ",
        f"- control_fragile: `{dec.get('control_fragile')}`",
        "",
        "## Forbidden",
        "",
        ", ".join(f"`{x}`" for x in (pkg.get("forbidden") or [])),
        "",
    ])
    return "\n".join(lines) + "\n"


def _load_meta(path: Path) -> dict:
    out = {}
    with open(path) as f:
        for r in csv.DictReader(f, delimiter="\t"):
            qid = (r.get("cds_id") or r.get("query_cds_id") or "").strip()
            if qid:
                out[qid] = r
    return out


def _pred_meta_from_sealed(rows, pheno: dict) -> dict:
    out = {}
    for r in rows:
        qid = (r.get("query_cds_id") or r.get("cds_id") or "").strip()
        if not qid:
            continue
        cur = out.setdefault(qid, {
            "genome_id": r.get("genome_id", ""),
            "true_broad_label": r.get("true_broad_label", ""),
            "aa_length": r.get("aa_length", ""),
        })
        if r.get("genome_id"):
            cur["genome_id"] = r["genome_id"]
        if r.get("true_broad_label"):
            cur["true_broad_label"] = r["true_broad_label"]
        cur["gap_phenotype"] = pheno.get(qid, cur.get("gap_phenotype", "unknown"))
    return out


def overlay_remote_identity(pred_meta: dict, identity_rows: list[dict]) -> dict:
    """Stamp remote_identity_stratum from max_atlas_identity (fraction).

    Empty / missing identity → leave stratum empty (excluded from remote slice).
    """
    from lib.phase2_annotator_config import REMOTE_IDENTITY_MAX

    for r in identity_rows:
        qid = (r.get("query_cds_id") or r.get("cds_id") or "").strip()
        if not qid:
            continue
        cur = pred_meta.setdefault(qid, {})
        raw = (r.get("max_atlas_identity") or "").strip()
        missing = str(r.get("max_atlas_identity_missing", "")).lower() in {
            "1", "true", "yes",
        }
        if missing or raw == "":
            cur["remote_identity_stratum"] = ""
            cur["max_atlas_identity"] = ""
            continue
        try:
            ident = float(raw)
        except ValueError:
            cur["remote_identity_stratum"] = ""
            cur["max_atlas_identity"] = ""
            continue
        cur["max_atlas_identity"] = f"{ident:.6f}"
        if ident <= REMOTE_IDENTITY_MAX:
            cur["remote_identity_stratum"] = "remote_le_35"
        else:
            cur["remote_identity_stratum"] = "near"
    return pred_meta


def _remote_rescue_slice(
    r_concordant: set,
    neither_broad: set,
    pred_meta: dict,
) -> dict:
    """Rescue rates among identity-known genes; exclude missing identity."""
    def _bucket(ids: set) -> dict[str, int]:
        counts = {"remote_le_35": 0, "near": 0, "missing": 0}
        for qid in ids:
            st = (pred_meta.get(qid) or {}).get("remote_identity_stratum") or ""
            if st == "remote_le_35":
                counts["remote_le_35"] += 1
            elif st == "near":
                counts["near"] += 1
            else:
                counts["missing"] += 1
        return counts

    c = _bucket(r_concordant)
    n = _bucket(neither_broad)
    known_c = c["remote_le_35"] + c["near"]
    known_n = n["remote_le_35"] + n["near"]
    return {
        "status": "ok" if known_c > 0 else "incomplete_no_identity",
        "concordant_remote_le_35": c["remote_le_35"],
        "concordant_near": c["near"],
        "concordant_missing_identity": c["missing"],
        "neither_remote_le_35": n["remote_le_35"],
        "neither_near": n["near"],
        "neither_missing_identity": n["missing"],
        "concordant_remote_fraction_among_known": (
            c["remote_le_35"] / known_c if known_c else None
        ),
        "neither_remote_fraction_among_known": (
            n["remote_le_35"] / known_n if known_n else None
        ),
        "note": (
            "Missing max_atlas_identity excluded from remote/near fractions "
            "(no-hit ≠ remote)."
        ),
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument(
        "--sealed-predictions",
        type=Path,
        default=Path(
            "phase0/retrieval_phase2/gap_confirm/gap_moe_vs_bc3_predictions.tsv"
        ),
    )
    p.add_argument(
        "--moe-per-query",
        type=Path,
        default=Path("phase0/retrieval_phase2/gap_confirm/MoE_gap_per_query.tsv"),
    )
    p.add_argument(
        "--bc3-per-query",
        type=Path,
        default=Path("phase0/retrieval_phase2/gap_confirm/BC3_aa_per_query.tsv"),
    )
    p.add_argument(
        "--metadata",
        type=Path,
        default=Path("phase0/cds_phase2/cds_metadata.tsv"),
    )
    p.add_argument(
        "--diamond-per-query",
        type=Path,
        default=Path("phase0/diamond_phase2/confirm/diamond_per_query.tsv"),
    )
    p.add_argument("--f5", type=Path, default=Path("phase0/features_phase2/F5.npy"))
    p.add_argument(
        "--cds-ids",
        type=Path,
        default=Path("phase0/cds_phase2/cds_metadata.tsv"),
    )
    p.add_argument(
        "--output",
        type=Path,
        default=Path("phase0/reports/moe_concordant_rescue_dossier.md"),
    )
    p.add_argument(
        "--team-reviews-copy",
        type=str,
        default="team_reviews/artifacts/moe_concordant_rescue_dossier.md",
    )
    p.add_argument(
        "--identity-predictions",
        type=Path,
        default=None,
        help="DIAMOND (or other) TSV with max_atlas_identity for remote slice",
    )
    p.add_argument(
        "--moe-family-per-query",
        type=Path,
        default=None,
        help="Family-field MoE per-query (post-family refresh)",
    )
    p.add_argument(
        "--bc3-family-per-query",
        type=Path,
        default=None,
        help="Family-field BC3 per-query (post-family refresh)",
    )
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    for path in (
        args.sealed_predictions, args.moe_per_query, args.bc3_per_query, args.metadata,
    ):
        if not path.is_file():
            LOG.error("missing %s", path)
            return 1

    sealed = list(csv.DictReader(open(args.sealed_predictions), delimiter="\t"))
    moe_pq = list(csv.DictReader(open(args.moe_per_query), delimiter="\t"))
    bc3_pq = list(csv.DictReader(open(args.bc3_per_query), delimiter="\t"))
    cds_meta = _load_meta(args.metadata)

    pheno = {}
    if args.diamond_per_query.is_file():
        pheno = gap_niche._load_diamond_phenotypes(str(args.diamond_per_query))
    else:
        LOG.warning("missing diamond per-query; Q4 phenotypes unknown")

    pred_meta = _pred_meta_from_sealed(sealed, pheno)
    if args.identity_predictions and args.identity_predictions.is_file():
        id_rows = list(csv.DictReader(open(args.identity_predictions), delimiter="\t"))
        overlay_remote_identity(pred_meta, id_rows)
        LOG.info("overlaid remote identity from %s", args.identity_predictions)
    else:
        LOG.warning("no identity predictions — remote rescue slice incomplete")

    moe_fam_rows = None
    bc3_fam_rows = None
    if args.moe_family_per_query and args.moe_family_per_query.is_file():
        moe_fam_rows = list(csv.DictReader(open(args.moe_family_per_query), delimiter="\t"))
    if args.bc3_family_per_query and args.bc3_family_per_query.is_file():
        bc3_fam_rows = list(csv.DictReader(open(args.bc3_family_per_query), delimiter="\t"))

    entropy_map = {}
    if args.f5.is_file() and args.cds_ids.is_file():
        entropy_map = gap_niche._load_entropy_by_cds(
            str(args.f5), str(args.cds_ids),
        ) or {}
    else:
        LOG.warning("F5/cds-ids missing; Q1 entropy may be incomplete")

    pkg = build_dossier(
        sealed_rows=sealed,
        moe_pq_rows=moe_pq,
        bc3_pq_rows=bc3_pq,
        cds_meta=cds_meta,
        pred_meta=pred_meta,
        entropy_map=entropy_map,
        moe_family_pq_rows=moe_fam_rows,
        bc3_family_pq_rows=bc3_fam_rows,
    )
    pkg["inputs"] = {
        "sealed_predictions_sha256": file_sha256(args.sealed_predictions),
        "moe_per_query_sha256": file_sha256(args.moe_per_query),
        "bc3_per_query_sha256": file_sha256(args.bc3_per_query),
        "metadata_sha256": file_sha256(args.metadata),
        "identity_predictions": (
            str(args.identity_predictions) if args.identity_predictions else None
        ),
        "moe_family_per_query": (
            str(args.moe_family_per_query) if args.moe_family_per_query else None
        ),
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render_md(pkg))
    args.output.with_suffix(".json").write_text(
        json.dumps(pkg, indent=2, sort_keys=True, default=str) + "\n"
    )
    LOG.info(
        "wrote %s status=%s n_concordant=%s",
        args.output, pkg["status"], pkg["sets"]["n_concordant"],
    )

    copy_raw = (args.team_reviews_copy or "").strip()
    if copy_raw and copy_raw.lower() not in {"none", "-", "skip"}:
        dest = Path(copy_raw)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(args.output, dest)
        shutil.copy2(args.output.with_suffix(".json"), dest.with_suffix(".json"))
        LOG.info("copied to %s", dest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
