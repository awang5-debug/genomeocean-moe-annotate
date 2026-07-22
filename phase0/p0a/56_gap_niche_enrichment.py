#!/usr/bin/env python3
"""Gap niche enrichment: where MoE helps when DIAMOND and composition both fail.

Primary RQ: on formal DIAMOND gap genes where composition is wrong, when/where
is MoE correct (MoE-only = DIAMOND fail ∩ composition fail ∩ MoE success)?

Contrasts (locked):
  Primary:   MoE-only vs Neither   (rescue vs remaining double-failures)
  Secondary: MoE-only vs Comp-only (specificity vs composition-unique wins)

Implements team_reviews/2026-07-20_gap_niche_quantification_prereg.md.
Python 3.6+ compatible for LRC login nodes.
"""

import argparse
import csv
import json
import math
import os
from collections import defaultdict
from datetime import datetime

try:
    from datetime import timezone

    def _utc_now():
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
except ImportError:
    def _utc_now():
        return datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")

NON_EVAL = {"", "unknown", "mixed-ambiguous", "no_pfam_support"}
F5_ENTROPY_SLICES = 12
PRIMARY_POS = "moe_only"
PRIMARY_NEG = "neither"
SECONDARY_NEG = "comp_only"

# Locked Q4 phenotype levels (prereg addendum 2026-07-21). First match wins.
GAP_PHENOTYPE_PRIORITY = (
    "no_raw_alignment",
    "postmask_shortfall",
    "low_bitscore",
    "low_qcov",
    "abstain",
    "unknown_fail_closed",
)
DEFAULT_TOPK = 10
DEFAULT_MIN_BITSCORE = 50.0
DEFAULT_MIN_COVER = 0.5


def derive_gap_phenotype(
    row,
    *,
    topk=DEFAULT_TOPK,
    min_bitscore=DEFAULT_MIN_BITSCORE,
    min_cover=DEFAULT_MIN_COVER,
):
    """Map a DIAMOND per-query row to one locked gap phenotype (first match)."""
    try:
        n_raw = int(float(row.get("n_raw_hits", row.get("n_raw_targets", "0") or 0)))
    except (TypeError, ValueError):
        n_raw = 0
    try:
        n_post = int(float(row.get("n_postmask_neighbors", "0") or 0))
    except (TypeError, ValueError):
        n_post = 0
    abstain = str(row.get("abstain", "")).lower() in {"1", "true", "yes"}

    if n_raw <= 0 and n_post <= 0:
        return "no_raw_alignment"
    if n_post < topk:
        return "postmask_shortfall"

    bitscore = None
    for key in ("top_bitscore", "bitscore"):
        raw = row.get(key, "")
        if raw not in (None, ""):
            try:
                bitscore = float(raw)
                break
            except (TypeError, ValueError):
                pass
    if bitscore is not None and math.isfinite(bitscore) and bitscore < min_bitscore:
        return "low_bitscore"

    cover = None
    for key in ("query_cover", "qcov"):
        raw = row.get(key, "")
        if raw not in (None, ""):
            try:
                cover = float(raw)
                break
            except (TypeError, ValueError):
                pass
    if cover is not None and math.isfinite(cover) and cover < min_cover:
        return "low_qcov"

    if abstain:
        return "abstain"
    return "unknown_fail_closed"


def _load_diamond_phenotypes(
    path,
    *,
    topk=DEFAULT_TOPK,
    min_bitscore=DEFAULT_MIN_BITSCORE,
    min_cover=DEFAULT_MIN_COVER,
):
    """cds_id -> locked gap_phenotype from DIAMOND per-query TSV."""
    if not path or not os.path.isfile(path):
        return {}
    out = {}
    with open(path) as f:
        for row in csv.DictReader(f, delimiter="\t"):
            qid = row.get("query_cds_id") or row.get("cds_id") or ""
            if not qid:
                continue
            out[qid] = derive_gap_phenotype(
                row, topk=topk, min_bitscore=min_bitscore, min_cover=min_cover,
            )
    return out


def _confirmation_genomes(metadata_rows, panel_path=None):
    """Confirmation genome_ids from panel TSV and/or metadata phase2_role."""
    genomes = set()
    if panel_path and os.path.isfile(panel_path):
        with open(panel_path) as f:
            for row in csv.DictReader(f, delimiter="\t"):
                if row.get("phase2_role") == "confirmation":
                    gid = row.get("genome_id") or ""
                    if gid:
                        genomes.add(gid)
    for row in (metadata_rows or {}).values():
        if row.get("phase2_role") == "confirmation":
            gid = row.get("genome_id") or ""
            if gid:
                genomes.add(gid)
    return genomes


def _check_genome_subset(pred_meta, confirm_genomes):
    """Fail-closed if prediction genomes are not ⊆ Phase 2 confirmation set."""
    if not confirm_genomes:
        return {
            "status": "skipped_no_confirmation_genome_list",
            "n_pred_genomes": len({
                m.get("genome_id") for m in pred_meta.values() if m.get("genome_id")
            }),
            "ok": True,
        }
    pred_genomes = {
        m.get("genome_id") for m in pred_meta.values() if m.get("genome_id")
    }
    extra = sorted(g for g in pred_genomes if g not in confirm_genomes)
    return {
        "status": "ok" if not extra else "prediction_genomes_not_subset",
        "n_pred_genomes": len(pred_genomes),
        "n_confirmation_genomes": len(confirm_genomes),
        "n_extra": len(extra),
        "extra_genomes_sample": extra[:10],
        "ok": not extra,
    }


def _correct(row):
    tb = row.get("true_broad_label", "")
    pb = row.get("predicted_broad_label", "")
    if not tb or tb in NON_EVAL or not pb:
        return None
    if str(row.get("abstain", "")).lower() in {"true", "1"}:
        return False
    return pb == tb


def _load_gap_methods(path):
    moe = {}
    comp = {}
    meta_from_pred = {}
    with open(path) as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if str(row.get("is_gap", "")).lower() not in {"1", "true", "yes"}:
                continue
            qid = row.get("query_cds_id") or row.get("cds_id") or ""
            if not qid:
                continue
            ok = _correct(row)
            if ok is None:
                continue
            method = row.get("method", "")
            if method == "MoE_gap":
                moe[qid] = ok
            elif method == "BC3_aa":
                comp[qid] = ok
            existing = meta_from_pred.get(qid, {})
            pheno = (
                row.get("gap_phenotype")
                or row.get("gap_reason")
                or row.get("diamond_gap_reason")
                or existing.get("gap_phenotype")
                or ""
            )
            meta_from_pred[qid] = {
                "genome_id": (
                    row.get("genome_id")
                    or row.get("query_genome_id")
                    or existing.get("genome_id")
                    or ""
                ),
                "gap_phenotype": pheno,
                "remote_identity_stratum": (
                    row.get("remote_identity_stratum")
                    or existing.get("remote_identity_stratum")
                    or ""
                ),
                "true_broad_label": (
                    row.get("true_broad_label")
                    or existing.get("true_broad_label")
                    or ""
                ),
            }
    return moe, comp, meta_from_pred


def _disagreement_strata(moe, comp):
    strata = {}
    for qid in set(moe) & set(comp):
        m_ok, c_ok = moe[qid], comp[qid]
        if m_ok and c_ok:
            strata[qid] = "both"
        elif m_ok and not c_ok:
            strata[qid] = "moe_only"
        elif c_ok and not m_ok:
            strata[qid] = "comp_only"
        else:
            strata[qid] = "neither"
    return strata


def _load_metadata(path):
    if not path or not os.path.isfile(path):
        return {}
    out = {}
    with open(path) as f:
        for row in csv.DictReader(f, delimiter="\t"):
            cid = row.get("cds_id") or row.get("query_cds_id") or ""
            if cid:
                out[cid] = row
    return out


def _f5_mean_entropy(f5_row):
    if f5_row is None or len(f5_row) < F5_ENTROPY_SLICES:
        return None
    try:
        import numpy as np
        ent = np.asarray(f5_row[-F5_ENTROPY_SLICES:], dtype=float)
        if not np.isfinite(ent).all():
            return None
        return float(ent.mean())
    except Exception:
        vals = [float(x) for x in f5_row[-F5_ENTROPY_SLICES:]]
        if any(math.isnan(v) or math.isinf(v) for v in vals):
            return None
        return sum(vals) / len(vals)


def _load_entropy_by_cds(f5_path, cds_ids_path):
    if not f5_path or not cds_ids_path:
        return {}
    if not os.path.isfile(f5_path) or not os.path.isfile(cds_ids_path):
        return {}
    import numpy as np

    f5 = np.load(f5_path)
    with open(cds_ids_path) as f:
        first = f.readline()
        if "cds_id" in first:
            f.seek(0)
            ids = [r["cds_id"] for r in csv.DictReader(f, delimiter="\t")]
        else:
            ids = [first.strip()] + [ln.strip() for ln in f if ln.strip()]
    if len(ids) != f5.shape[0]:
        return {}
    out = {}
    for i, cid in enumerate(ids):
        ent = _f5_mean_entropy(f5[i])
        if ent is not None:
            out[cid] = ent
    return out


def _genome_t_ci(values):
    n = len(values)
    if n == 0:
        return None, None, None
    mean = sum(values) / n
    if n < 3:
        return mean, None, None
    var = sum((v - mean) ** 2 for v in values) / (n - 1)
    se = math.sqrt(var / n)
    tcrit = {2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571}.get(n - 1, 2.0)
    if n - 1 > 5:
        tcrit = 2.0 if n - 1 >= 30 else 2.228 if n - 1 >= 10 else 2.447
    half = tcrit * se
    return mean, mean - half, mean + half


def _is_multidomain(meta_row):
    pfam = (meta_row.get("pfam_ids") or "").replace("|", ";").replace(",", ";")
    parts = [p for p in pfam.split(";") if p.strip()]
    if len(parts) >= 2:
        return True
    dom = meta_row.get("domain_architecture") or ""
    return dom.count(";") >= 1 or dom.count("|") >= 1


def build_gene_table(strata, pred_meta, cds_meta, entropy_map):
    rows = []
    for qid, stratum in strata.items():
        pm = pred_meta.get(qid, {})
        cm = cds_meta.get(qid, {})
        genome = pm.get("genome_id") or cm.get("genome_id") or "unknown"
        broad = pm.get("true_broad_label") or cm.get("broad_label") or ""
        try:
            aa_len = float(cm.get("aa_length") or pm.get("aa_length") or "nan")
        except ValueError:
            aa_len = float("nan")
        try:
            gc = float(cm.get("gc_content") or "nan")
        except ValueError:
            gc = float("nan")
        ent = entropy_map.get(qid)
        if ent is None:
            for key in ("routing_entropy_mean", "routing_entropy"):
                raw = cm.get(key) or pm.get(key)
                if raw not in (None, ""):
                    try:
                        ent = float(raw)
                        break
                    except ValueError:
                        pass
        rows.append({
            "query_cds_id": qid,
            "stratum": stratum,
            "genome_id": genome,
            "broad_label": broad,
            "primary_family_label": cm.get("primary_family_label") or "",
            "aa_length": aa_len,
            "gc_content": gc,
            "cluster_70": cm.get("cluster_70") or cm.get("mmseqs_cluster_70") or "",
            "gap_phenotype": pm.get("gap_phenotype") or "unknown",
            "routing_entropy": ent,
            "multidomain": _is_multidomain(cm),
            "remote_identity_stratum": pm.get("remote_identity_stratum") or "",
        })
    return rows


def enrich_continuous(rows, field, pos=PRIMARY_POS, neg=PRIMARY_NEG, genomes_min=2):
    by_g = defaultdict(lambda: {pos: [], neg: []})
    for r in rows:
        if r["stratum"] not in (pos, neg):
            continue
        v = r.get(field)
        if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
            continue
        by_g[r["genome_id"]][r["stratum"]].append(float(v))
    deltas = []
    per_genome = {}
    for g, d in by_g.items():
        if len(d[pos]) < 1 or len(d[neg]) < 1:
            continue
        dp = sum(d[pos]) / len(d[pos])
        dn = sum(d[neg]) / len(d[neg])
        delta = dp - dn
        deltas.append(delta)
        per_genome[g] = {
            "pos_mean": dp, "neg_mean": dn, "delta": delta,
            "n_pos": len(d[pos]), "n_neg": len(d[neg]),
        }
    mean, lo, hi = _genome_t_ci(deltas)
    n_pos_sign = sum(1 for d in deltas if d > 0)
    n_neg_sign = sum(1 for d in deltas if d < 0)
    # Pooled gene-level means (descriptive; primary inference is genome-mean delta).
    all_pos = [v for g in by_g for v in by_g[g][pos]]
    all_neg = [v for g in by_g for v in by_g[g][neg]]
    return {
        "field": field,
        "contrast": "{} - {}".format(pos, neg),
        "n_genomes_with_both": len(deltas),
        "genome_mean_delta": mean,
        "ci_lo": lo,
        "ci_hi": hi,
        "ci_excludes_0": (lo is not None and hi is not None and (lo > 0 or hi < 0)),
        "replicates_ge_2": len(deltas) >= genomes_min,
        "n_genomes_delta_positive": n_pos_sign,
        "n_genomes_delta_negative": n_neg_sign,
        "pos_pooled_mean": (sum(all_pos) / len(all_pos)) if all_pos else None,
        "neg_pooled_mean": (sum(all_neg) / len(all_neg)) if all_neg else None,
        "n_pos_genes": len(all_pos),
        "n_neg_genes": len(all_neg),
        "per_genome": per_genome,
        "status": "ok" if deltas else "incomplete",
    }


def enrich_binary(rows, predicate_name, predicate_fn, pos=PRIMARY_POS, neg=PRIMARY_NEG):
    by_g = defaultdict(lambda: {pos: [], neg: []})
    for r in rows:
        if r["stratum"] not in (pos, neg):
            continue
        by_g[r["genome_id"]][r["stratum"]].append(1.0 if predicate_fn(r) else 0.0)
    deltas = []
    per_genome = {}
    for g, d in by_g.items():
        if len(d[pos]) < 1 or len(d[neg]) < 1:
            continue
        rp = sum(d[pos]) / len(d[pos])
        rn = sum(d[neg]) / len(d[neg])
        deltas.append(rp - rn)
        per_genome[g] = {
            "pos_rate": rp, "neg_rate": rn, "delta": rp - rn,
            "n_pos": len(d[pos]), "n_neg": len(d[neg]),
        }
    mean, lo, hi = _genome_t_ci(deltas)
    return {
        "predicate": predicate_name,
        "contrast": "{} - {}".format(pos, neg),
        "n_genomes_with_both": len(deltas),
        "genome_mean_delta": mean,
        "ci_lo": lo,
        "ci_hi": hi,
        "ci_excludes_0": (lo is not None and hi is not None and (lo > 0 or hi < 0)),
        "replicates_ge_2": len(deltas) >= 2,
        "per_genome": per_genome,
        "status": "ok" if deltas else "incomplete",
    }


def enrich_categorical(rows, field, pos=PRIMARY_POS, neg=PRIMARY_NEG, min_level_n=20):
    levels = sorted({
        r.get(field) or "unknown" for r in rows if r["stratum"] in (pos, neg)
    })
    out_levels = {}
    for level in levels:
        subset = [
            r for r in rows
            if r["stratum"] in (pos, neg) and (r.get(field) or "unknown") == level
        ]
        n_p = sum(1 for r in subset if r["stratum"] == pos)
        n_n = sum(1 for r in subset if r["stratum"] == neg)
        n = n_p + n_n
        by_g = defaultdict(lambda: {"p": 0, "n": 0})
        for r in subset:
            if r["stratum"] == pos:
                by_g[r["genome_id"]]["p"] += 1
            else:
                by_g[r["genome_id"]]["n"] += 1
        rates = []
        for g, d in by_g.items():
            tot = d["p"] + d["n"]
            if tot:
                rates.append(d["p"] / tot)
        out_levels[level] = {
            "n_pos": n_p, "n_neg": n_n, "n_contrast": n,
            "pos_fraction": (n_p / n) if n else None,
            "genome_mean_pos_fraction": (sum(rates) / len(rates)) if rates else None,
            "n_genomes": len(rates),
            "interpretable": n >= min_level_n,
        }
    return {
        "field": field,
        "contrast": "{} vs {}".format(pos, neg),
        "levels": out_levels,
        "status": "ok" if levels else "incomplete",
    }


def composition_fail_rescue_summary(counts, q5):
    n_rescue = counts.get("moe_only", 0)
    n_remain = counts.get("neither", 0)
    n_comp_fail = n_rescue + n_remain
    rate = (n_rescue / float(n_comp_fail)) if n_comp_fail else None
    per_g = {}
    for g, c in q5.items():
        r = c.get("moe_only", 0)
        n = c.get("neither", 0)
        tot = r + n
        per_g[g] = {
            "moe_rescue": r,
            "both_fail": n,
            "composition_fail_gaps": tot,
            "moe_rescue_rate": (r / float(tot)) if tot else None,
        }
    rates = [v["moe_rescue_rate"] for v in per_g.values() if v["moe_rescue_rate"] is not None]
    return {
        "definition": (
            "composition_fail_gaps = moe_only + neither "
            "(DIAMOND gap and composition incorrect); moe_rescue = moe_only"
        ),
        "n_composition_fail_gaps": n_comp_fail,
        "n_moe_rescue": n_rescue,
        "pooled_moe_rescue_rate": rate,
        "genome_mean_moe_rescue_rate": (sum(rates) / len(rates)) if rates else None,
        "n_genomes_with_composition_fail": len(rates),
        "per_genome": per_g,
    }


def _same_sign_replication(enrichment, prefer_negative=False, prefer_positive=False):
    """Require ≥2-genome replication in the requested direction.

    ``ci_excludes_0`` alone is not enough when a direction is locked: a CI entirely
    above 0 must not promote a low-entropy (prefer_negative) hypothesis.
    """
    if enrichment.get("n_genomes_with_both", 0) < 2:
        return False
    delta = enrichment.get("genome_mean_delta")
    if delta is None:
        return False
    per = enrichment.get("per_genome") or {}
    deltas = [v.get("delta") for v in per.values() if v.get("delta") is not None]
    if len(deltas) < 2:
        return False
    lo = enrichment.get("ci_lo")
    hi = enrichment.get("ci_hi")
    ci_neg = lo is not None and hi is not None and hi < 0
    ci_pos = lo is not None and hi is not None and lo > 0
    if prefer_negative:
        if ci_neg:
            return True
        return delta < 0 and all(d < 0 for d in deltas)
    if prefer_positive:
        if ci_pos:
            return True
        return delta > 0 and all(d > 0 for d in deltas)
    # Direction unlocked (e.g. length): CI exclusion of 0 or same-sign ≥2 genomes.
    if enrichment.get("ci_excludes_0"):
        return True
    if delta < 0:
        return all(d < 0 for d in deltas)
    if delta > 0:
        return all(d > 0 for d in deltas)
    return False


def decide_hypotheses(q1_pri, q2_pri, q3_pri, q1_sec, q5_counts, rescue):
    hyps = []
    n_genomes_moe = sum(1 for g, c in q5_counts.items() if c.get("moe_only", 0) > 0)
    if n_genomes_moe < 2:
        return {
            "decision": "no_multi_genome_rescues",
            "hypotheses": [],
            "secondary_notes": [],
            "pursue_entropy_weighted_arm": False,
            "rationale": (
                "MoE-only rescues (DIAMOND fail ∩ composition fail ∩ MoE success) "
                "do not appear in ≥2 confirmation genomes under Q5."
            ),
        }

    if q1_pri.get("status") == "ok" and _same_sign_replication(q1_pri, prefer_negative=True):
        hyps.append({
            "id": "H_entropy_sharp_rescue",
            "statement": (
                "Among DIAMOND-gap genes where composition fails, MoE rescues "
                "(MoE-only) enrich at lower routing entropy than remaining double-failures "
                "(neither); requires sealed niche confirmation."
            ),
            "supports_entropy_weighted_arm": True,
            "contrast": "moe_only_vs_neither",
        })
    if q2_pri.get("status") == "ok" and _same_sign_replication(q2_pri, prefer_positive=True):
        hyps.append({
            "id": "H_multidomain_rescue",
            "statement": (
                "Among DIAMOND-gap genes where composition fails, MoE rescues enrich "
                "among multi-domain genes relative to remaining double-failures; "
                "requires sealed niche confirmation."
            ),
            "supports_entropy_weighted_arm": False,
            "contrast": "moe_only_vs_neither",
        })
    if q3_pri.get("status") == "ok" and _same_sign_replication(q3_pri):
        direction = "longer" if q3_pri["genome_mean_delta"] > 0 else "shorter"
        hyps.append({
            "id": "H_length_rescue",
            "statement": (
                "Among DIAMOND-gap genes where composition fails, MoE rescues enrich "
                "among {0} proteins relative to remaining double-failures; "
                "requires sealed niche confirmation."
            ).format(direction),
            "supports_entropy_weighted_arm": False,
            "contrast": "moe_only_vs_neither",
        })

    if len(hyps) < 3 and q1_sec.get("status") == "ok" and _same_sign_replication(
            q1_sec, prefer_negative=True):
        # Specificity footnote only — not a co-equal niche hypothesis (reviewer C3).
        secondary_entropy_note = {
            "id": "footnote_entropy_vs_comp_only",
            "statement": (
                "Secondary only: MoE-only vs Comp-only routing entropy "
                "(genome_mean_delta={:.6g}, CI=[{}, {}]). Not a primary niche; "
                "does not open Workstream B."
            ).format(
                q1_sec.get("genome_mean_delta"),
                q1_sec.get("ci_lo"),
                q1_sec.get("ci_hi"),
            ),
            "supports_entropy_weighted_arm": False,
            "contrast": "moe_only_vs_comp_only",
            "enrichment": {
                "genome_mean_delta": q1_sec.get("genome_mean_delta"),
                "ci_lo": q1_sec.get("ci_lo"),
                "ci_hi": q1_sec.get("ci_hi"),
                "n_genomes_with_both": q1_sec.get("n_genomes_with_both"),
            },
        }
    else:
        secondary_entropy_note = None

    hyps = hyps[:3]
    # Gate B solely on primary Q1 (MoE-only vs Neither), never secondary alone.
    pursue = any(
        h.get("supports_entropy_weighted_arm")
        and h.get("contrast") == "moe_only_vs_neither"
        for h in hyps
    )
    if not hyps:
        rate = rescue.get("pooled_moe_rescue_rate")
        return {
            "decision": "no_locked_covariate_niche",
            "hypotheses": [],
            "secondary_notes": [secondary_entropy_note] if secondary_entropy_note else [],
            "pursue_entropy_weighted_arm": False,
            "rationale": (
                "MoE rescues exist across genomes (pooled rescue rate among composition-fail "
                "gaps={:.3f}) but no locked covariate distinguished rescues from remaining "
                "double-failures under replication rules."
            ).format(rate if rate is not None else float("nan")),
        }
    return {
        "decision": "niche_hypotheses",
        "hypotheses": hyps,
        "secondary_notes": [secondary_entropy_note] if secondary_entropy_note else [],
        "pursue_entropy_weighted_arm": pursue,
        "rationale": (
            "≤3 hypotheses meet preregistered replication rules on the primary "
            "rescue contrast (MoE-only vs Neither). Secondary entropy vs Comp-only "
            "is recorded as a footnote only."
        ),
    }


def _fmt_enrich_continuous(block, title):
    lines = ["", "## {}".format(title), ""]
    if not block:
        lines.append("- status=missing")
        return lines
    lines.append(
        "- status={} contrast={} genome_mean_delta={} CI=[{}, {}] excludes_0={} "
        "genomes={} delta_pos_genomes={} delta_neg_genomes={}".format(
            block.get("status"), block.get("contrast"), block.get("genome_mean_delta"),
            block.get("ci_lo"), block.get("ci_hi"), block.get("ci_excludes_0"),
            block.get("n_genomes_with_both"),
            block.get("n_genomes_delta_positive"),
            block.get("n_genomes_delta_negative"),
        )
    )
    lines.append(
        "- pooled means: pos={} (n={}) neg={} (n={})".format(
            block.get("pos_pooled_mean"), block.get("n_pos_genes"),
            block.get("neg_pooled_mean"), block.get("n_neg_genes"),
        )
    )
    return lines


def _fmt_enrich_binary(block, title):
    lines = ["", "## {}".format(title), ""]
    if not block:
        lines.append("- status=missing")
        return lines
    lines.append(
        "- status={} contrast={} genome_mean_delta={} CI=[{}, {}] excludes_0={} genomes={}".format(
            block.get("status"), block.get("contrast"), block.get("genome_mean_delta"),
            block.get("ci_lo"), block.get("ci_hi"), block.get("ci_excludes_0"),
            block.get("n_genomes_with_both"),
        )
    )
    return lines


def _fmt_enrich_categorical(block, title):
    lines = ["", "## {}".format(title), ""]
    if not block:
        lines.append("- status=missing")
        return lines
    lines.append("- status={} contrast={}".format(block.get("status"), block.get("contrast")))
    for level, info in sorted((block.get("levels") or {}).items()):
        lines.append(
            "- `{}`: n_pos={} n_neg={} pos_fraction={} genome_mean_pos_fraction={} "
            "interpretable={}".format(
                level, info.get("n_pos"), info.get("n_neg"), info.get("pos_fraction"),
                info.get("genome_mean_pos_fraction"), info.get("interpretable"),
            )
        )
    return lines


def render_md(payload):
    lines = [
        "# Gap niche enrichment report",
        "",
        "**Overarching RQ:** Where does MoE help when DIAMOND and composition both fail?",
        "",
        "**Generated:** {}".format(payload.get("generated_at", "")),
        "**Predictions:** `{}`".format(payload.get("predictions", "")),
        "**Status:** {}".format(payload.get("status", "ok")),
        "**Decision:** **{}**".format(payload.get("decision", {}).get("decision", "")),
        "",
        "## Claim boundary",
        "",
        "Overall gap gate remains Fail (MoE trails composition on all gaps). "
        "This report quantifies the MoE-only niche among composition-fail gaps only. "
        "Length niche is provisional until effect size + confounders (Q2/Q4/GC) are shown.",
        "",
    ]
    if payload.get("status") != "ok":
        lines.append(payload.get("decision", {}).get("rationale", ""))
        lines.append("")
        lines.append(
            "**Pursue entropy-weighted representation arm:** {}".format(
                payload.get("decision", {}).get("pursue_entropy_weighted_arm")
            )
        )
        lines.append("")
        return "\n".join(lines)

    lines.extend(["## Outcome counts (DIAMOND gaps)", ""])
    counts = payload.get("counts", {})
    for k in ("both", "moe_only", "comp_only", "neither"):
        lines.append("- {}: {}".format(k, counts.get(k, 0)))
    rescue = payload.get("composition_fail_rescue", {})
    lines.extend([
        "",
        "## Primary niche: composition-fail gaps",
        "",
        "- Definition: {}".format(rescue.get("definition", "")),
        "- n composition-fail gaps: {}".format(rescue.get("n_composition_fail_gaps")),
        "- n MoE rescues (moe_only): {}".format(rescue.get("n_moe_rescue")),
        "- pooled MoE rescue rate: {}".format(rescue.get("pooled_moe_rescue_rate")),
        "- genome-mean MoE rescue rate: {}".format(rescue.get("genome_mean_moe_rescue_rate")),
        "",
        "## Q5 genome replication",
        "",
    ])
    for g, c in sorted(payload.get("q5_genome_counts", {}).items()):
        lines.append(
            "- {}: MoE-only={}, Neither={}, Comp-only={}, Both={}".format(
                g, c.get("moe_only", 0), c.get("neither", 0),
                c.get("comp_only", 0), c.get("both", 0),
            )
        )

    enr = payload.get("enrichments") or {}
    lines.extend(_fmt_enrich_continuous(
        enr.get("q1_routing_entropy_vs_neither"),
        "Q1 routing entropy (MoE-only vs Neither)",
    ))
    lines.extend(_fmt_enrich_continuous(
        enr.get("q1_routing_entropy_vs_comp_only"),
        "Q1 routing entropy (MoE-only vs Comp-only) — secondary / footnote only",
    ))
    lines.extend(_fmt_enrich_binary(
        enr.get("q2_multidomain_vs_neither"),
        "Q2 multidomain (MoE-only vs Neither)",
    ))
    lines.extend(_fmt_enrich_categorical(
        enr.get("q2_broad_label_vs_neither"),
        "Q2 broad_label (MoE-only vs Neither)",
    ))
    lines.extend(_fmt_enrich_continuous(
        enr.get("q3_aa_length_vs_neither"),
        "Q3 aa_length (MoE-only vs Neither) — provisional length niche",
    ))
    lines.extend(_fmt_enrich_continuous(
        enr.get("q3_gc_content_vs_neither"),
        "Q3 gc_content (MoE-only vs Neither)",
    ))
    lines.extend(_fmt_enrich_categorical(
        enr.get("q4_gap_phenotype_vs_neither"),
        "Q4 gap_phenotype (MoE-only vs Neither)",
    ))
    q4j = payload.get("q4_phenotype_join") or {}
    if q4j:
        lines.extend([
            "",
            "## Q4 phenotype join provenance",
            "",
            "- n_gap_genes: {}".format(q4j.get("n_gap_genes")),
            "- n_joined_from_diamond: {}".format(q4j.get("n_joined_from_diamond")),
            "- derivation: {}".format(q4j.get("derivation")),
            "- phenotype_counts: {}".format(q4j.get("phenotype_counts")),
        ])

    lines.extend(["", "## Hypotheses / stop", ""])
    lines.append(payload.get("decision", {}).get("rationale", ""))
    for h in payload.get("decision", {}).get("hypotheses", []):
        lines.append("- **{}** [{}]: {}".format(h["id"], h.get("contrast", ""), h["statement"]))
    notes = payload.get("decision", {}).get("secondary_notes") or []
    if notes:
        lines.extend(["", "### Secondary footnotes (not co-equal niches)", ""])
        for n in notes:
            if not n:
                continue
            lines.append("- {}: {}".format(n.get("id"), n.get("statement")))
    lines.append("")
    lines.append(
        "**Pursue entropy-weighted representation arm:** {}".format(
            payload.get("decision", {}).get("pursue_entropy_weighted_arm")
        )
    )
    lines.append("")
    return "\n".join(lines)


def run_analysis(
    predictions,
    metadata=None,
    f5=None,
    cds_ids=None,
    diamond_per_query=None,
    panel=None,
    topk=DEFAULT_TOPK,
    min_bitscore=DEFAULT_MIN_BITSCORE,
    min_cover=DEFAULT_MIN_COVER,
):
    moe, comp, pred_meta = _load_gap_methods(predictions)
    strata = _disagreement_strata(moe, comp)
    cds_meta = _load_metadata(metadata)

    confirm_genomes = _confirmation_genomes(cds_meta, panel)
    genome_check = _check_genome_subset(pred_meta, confirm_genomes)
    if not genome_check.get("ok", True):
        return {
            "generated_at": _utc_now(),
            "research_question": (
                "Where does MoE help when DIAMOND fails and composition also fails?"
            ),
            "predictions": predictions,
            "metadata": metadata,
            "panel": panel,
            "status": "panel_mismatch",
            "genome_subset_check": genome_check,
            "decision": {
                "decision": "data_unavailable",
                "hypotheses": [],
                "pursue_entropy_weighted_arm": False,
                "rationale": (
                    "Prediction genome_ids are not a subset of Phase 2 confirmation "
                    "genomes (extra={}). Refusing enrichment (wrong panel join)."
                ).format(genome_check.get("extra_genomes_sample")),
            },
            "counts": {},
            "composition_fail_rescue": {},
            "q5_genome_counts": {},
            "enrichments": {},
            "prereg": "team_reviews/2026-07-20_gap_niche_quantification_prereg.md",
        }

    diamond_pheno = _load_diamond_phenotypes(
        diamond_per_query,
        topk=topk,
        min_bitscore=min_bitscore,
        min_cover=min_cover,
    )
    n_joined = 0
    for qid, meta in pred_meta.items():
        if qid in diamond_pheno:
            meta["gap_phenotype"] = diamond_pheno[qid]
            n_joined += 1
        elif not meta.get("gap_phenotype"):
            meta["gap_phenotype"] = "unknown_fail_closed"

    entropy_map = _load_entropy_by_cds(f5, cds_ids)
    rows = build_gene_table(strata, pred_meta, cds_meta, entropy_map)

    counts = {"both": 0, "moe_only": 0, "comp_only": 0, "neither": 0}
    q5 = defaultdict(lambda: {"both": 0, "moe_only": 0, "comp_only": 0, "neither": 0})
    pheno_counts = defaultdict(int)
    for r in rows:
        counts[r["stratum"]] += 1
        q5[r["genome_id"]][r["stratum"]] += 1
        pheno_counts[r.get("gap_phenotype") or "unknown_fail_closed"] += 1

    rescue = composition_fail_rescue_summary(counts, q5)

    q1_pri = enrich_continuous(rows, "routing_entropy", PRIMARY_POS, PRIMARY_NEG)
    q2_pri = enrich_binary(
        rows, "multidomain", lambda r: bool(r.get("multidomain")), PRIMARY_POS, PRIMARY_NEG,
    )
    q3_pri = enrich_continuous(rows, "aa_length", PRIMARY_POS, PRIMARY_NEG)
    q3_gc_pri = enrich_continuous(rows, "gc_content", PRIMARY_POS, PRIMARY_NEG)
    q4_pri = enrich_categorical(rows, "gap_phenotype", PRIMARY_POS, PRIMARY_NEG)
    q2_broad_pri = enrich_categorical(rows, "broad_label", PRIMARY_POS, PRIMARY_NEG)

    q1_sec = enrich_continuous(rows, "routing_entropy", PRIMARY_POS, SECONDARY_NEG)
    q2_sec = enrich_binary(
        rows, "multidomain", lambda r: bool(r.get("multidomain")), PRIMARY_POS, SECONDARY_NEG,
    )
    q3_sec = enrich_continuous(rows, "aa_length", PRIMARY_POS, SECONDARY_NEG)

    decision = decide_hypotheses(q1_pri, q2_pri, q3_pri, q1_sec, q5, rescue)
    return {
        "generated_at": _utc_now(),
        "research_question": (
            "Where does MoE help when DIAMOND fails and composition also fails?"
        ),
        "predictions": predictions,
        "metadata": metadata,
        "f5": f5,
        "cds_ids": cds_ids,
        "diamond_per_query": diamond_per_query,
        "panel": panel,
        "genome_subset_check": genome_check,
        "q4_phenotype_join": {
            "n_gap_genes": len(pred_meta),
            "n_joined_from_diamond": n_joined,
            "phenotype_counts": dict(pheno_counts),
            "derivation": (
                "locked priority: no_raw_alignment > postmask_shortfall > "
                "low_bitscore > low_qcov > abstain > unknown_fail_closed"
            ),
            "topk": topk,
            "min_bitscore": min_bitscore,
            "min_cover": min_cover,
        },
        "counts": counts,
        "composition_fail_rescue": rescue,
        "q5_genome_counts": dict(q5),
        "enrichments": {
            "q1_routing_entropy_vs_neither": q1_pri,
            "q1_routing_entropy_vs_comp_only": q1_sec,
            "q2_multidomain_vs_neither": q2_pri,
            "q2_multidomain_vs_comp_only": q2_sec,
            "q2_broad_label_vs_neither": q2_broad_pri,
            "q3_aa_length_vs_neither": q3_pri,
            "q3_aa_length_vs_comp_only": q3_sec,
            "q3_gc_content_vs_neither": q3_gc_pri,
            "q4_gap_phenotype_vs_neither": q4_pri,
        },
        "decision": decision,
        "prereg": "team_reviews/2026-07-20_gap_niche_quantification_prereg.md",
        "prereg_addendum": "team_reviews/2026-07-21_gap_phenotype_derivation_addendum.md",
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument(
        "--predictions",
        default="phase0/retrieval_phase2/gap_confirm/gap_moe_vs_bc3_predictions.tsv",
    )
    p.add_argument(
        "--metadata",
        default="phase0/cds_phase2/cds_metadata.tsv",
        help="Phase 2 CDS metadata TSV (not phase0/cds/)",
    )
    p.add_argument(
        "--f5",
        default="phase0/features_phase2/F5.npy",
        help="Optional Phase 2 F5.npy aligned to --cds-ids",
    )
    p.add_argument(
        "--cds-ids",
        default="phase0/cds_phase2/cds_metadata.tsv",
        help="CDS id list/TSV aligned to F5 rows (Phase 2)",
    )
    p.add_argument(
        "--diamond-per-query",
        default="phase0/diamond_phase2/confirm/diamond_per_query.tsv",
        help="DIAMOND confirm per-query TSV for locked Q4 phenotype derivation",
    )
    p.add_argument(
        "--panel",
        default="phase0/data/phase2_panel_genomes.tsv",
        help="Phase 2 panel TSV with phase2_role (genome subset check)",
    )
    p.add_argument("--topk", type=int, default=DEFAULT_TOPK)
    p.add_argument("--min-bitscore", type=float, default=DEFAULT_MIN_BITSCORE)
    p.add_argument("--min-cover", type=float, default=DEFAULT_MIN_COVER)
    p.add_argument("--out-json", default="phase0/reports/gap_niche_enrichment.json")
    p.add_argument("--out-md", default="phase0/reports/gap_niche_enrichment.md")
    args = p.parse_args(argv)

    # Empty string disables optional inputs (tests / dry runs).
    metadata = args.metadata or None
    f5 = args.f5 or None
    cds_ids = args.cds_ids or None
    diamond = args.diamond_per_query or None
    panel = args.panel or None
    if metadata and not os.path.isfile(metadata):
        metadata = None
    if f5 and not os.path.isfile(f5):
        f5 = None
    if cds_ids and not os.path.isfile(cds_ids):
        cds_ids = None
    if diamond and not os.path.isfile(diamond):
        diamond = None
    if panel and not os.path.isfile(panel):
        panel = None

    if not os.path.isfile(args.predictions):
        payload = {
            "generated_at": _utc_now(),
            "research_question": (
                "Where does MoE help when DIAMOND fails and composition also fails?"
            ),
            "predictions": args.predictions,
            "status": "missing_predictions",
            "decision": {
                "decision": "data_unavailable",
                "hypotheses": [],
                "pursue_entropy_weighted_arm": False,
                "rationale": (
                    "Confirmation gap predictions not found at {}. "
                    "Run on LRC after pull, then re-emit hypotheses."
                ).format(args.predictions),
            },
            "counts": {},
            "composition_fail_rescue": {},
            "q5_genome_counts": {},
            "enrichments": {},
            "prereg": "team_reviews/2026-07-20_gap_niche_quantification_prereg.md",
        }
    else:
        payload = run_analysis(
            args.predictions,
            metadata=metadata,
            f5=f5,
            cds_ids=cds_ids,
            diamond_per_query=diamond,
            panel=panel,
            topk=args.topk,
            min_bitscore=args.min_bitscore,
            min_cover=args.min_cover,
        )
        if payload.get("status") != "panel_mismatch":
            payload["status"] = "ok"

    os.makedirs(os.path.dirname(args.out_json) or ".", exist_ok=True)
    with open(args.out_json, "w") as f:
        json.dump(payload, f, indent=2, sort_keys=True)
        f.write("\n")
    with open(args.out_md, "w") as f:
        f.write(render_md(payload))
        f.write("\n")
    print("wrote", args.out_json)
    print("wrote", args.out_md)
    print("decision:", payload["decision"]["decision"])
    print("pursue_entropy_weighted_arm:", payload["decision"].get("pursue_entropy_weighted_arm"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
