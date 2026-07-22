#!/usr/bin/env python3
"""Workstream A: gap-arm metric/label sensitivity (MoE vs BC3).

Compares success definitions on the same confirmation DIAMOND gap IDs.
Does not authorize MoE product Pass, D1, or entropy GPU.

Family modes (prereg addendum):
  family_retrieval — mode (b): family-field per-query / predictions
  on_broad_neighbors — mode (a): remap family onto broad neighbor lists
    (definition id family_mv_k10_on_broad_neighbors only)
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

try:
    from datetime import timezone

    def _utc_now():
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
except ImportError:
    def _utc_now():
        return datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")

NON_EVAL = {"", "unknown", "mixed-ambiguous", "no_pfam_support"}
TOPK = 10
JACCARD_BROAD_CONDITIONAL = 0.5


def _sha256(path: str) -> str | None:
    if not path or not os.path.isfile(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _git_head() -> str:
    try:
        import subprocess
        r = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True, text=True, check=False,
        )
        return (r.stdout or "").strip()
    except Exception:
        return ""


def _load_tsv(path: str) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _gap_ids(path: str) -> list[str]:
    rows = _load_tsv(path)
    out = []
    for r in rows:
        qid = r.get("cds_id") or r.get("query_cds_id") or ""
        if qid:
            out.append(qid)
    return out


def _meta_maps(metadata: str, family_labels: str | None):
    broad = {}
    family = {}
    genome = {}
    for r in _load_tsv(metadata):
        cid = r.get("cds_id") or ""
        if not cid:
            continue
        broad[cid] = r.get("broad_label") or ""
        family[cid] = r.get("primary_family_label") or r.get("family_label") or ""
        genome[cid] = r.get("genome_id") or ""
    if family_labels and os.path.isfile(family_labels):
        for r in _load_tsv(family_labels):
            cid = r.get("cds_id") or ""
            if cid:
                family[cid] = (
                    r.get("primary_family_label") or r.get("family_label") or family.get(cid, "")
                )
    return broad, family, genome


def majority_vote(labels: list[str]) -> tuple[str, float, int]:
    labs = [x for x in labels if x and x not in NON_EVAL]
    if not labs:
        return "", 0.0, 0
    lab, n = Counter(labs).most_common(1)[0]
    return lab, n / len(labs), len(labs)


def _nbr_ids(row: dict[str, str], topk: int = TOPK) -> list[str]:
    raw = (row.get("topk_neighbor_cds_ids") or "").strip()
    return [x for x in raw.split(";") if x][:topk]


def _pick_col(row: dict[str, str], names: list[str]) -> str:
    for n in names:
        if n in row and row[n] not in (None, ""):
            return row[n]
    return ""


def success_from_mv(
    qid: str,
    nbr_ids: list[str],
    label_map: dict[str, str],
    true_map: dict[str, str],
    topk: int = TOPK,
) -> tuple[bool | None, dict]:
    true = true_map.get(qid, "")
    if not true or true in NON_EVAL:
        return None, {"reason": "non_eval_true", "abstain": True}
    labels = [label_map.get(n, "") for n in nbr_ids]
    pred, purity, n_lab = majority_vote(labels)
    abstain = n_lab < topk or not pred
    if abstain:
        return False, {"pred": pred, "purity": purity, "n_labeled": n_lab, "abstain": True}
    return pred == true, {
        "pred": pred, "purity": purity, "n_labeled": n_lab, "abstain": False,
    }


_HIT_COLS = [
    "hit_at_10",
    "hit_at_10_broad",
    "retrieval_at_10",
    "retrieval_at_10_broad",
]
_PREC_COLS = [
    "precision_at_10",
    "precision_at_10_broad",
    "precision_at_10_label",
]


def success_hit_prec(row: dict[str, str], *, kind: str) -> tuple[bool | None, dict]:
    if kind == "hit":
        raw = _pick_col(row, _HIT_COLS)
        if raw == "":
            return None, {"reason": "missing_hit_col"}
        try:
            return float(raw) >= 0.5, {"raw": raw}
        except ValueError:
            return str(raw).strip().lower() in {"1", "true"}, {"raw": raw}
    if kind == "prec_ge":
        raw = _pick_col(row, _PREC_COLS)
        if raw == "":
            return None, {"reason": "missing_prec_col"}
        try:
            v = float(raw)
        except ValueError:
            return None, {"reason": "bad_prec", "raw": raw}
        return v >= 0.5, {"precision_at_10": v}
    if kind == "prec_cont":
        raw = _pick_col(row, _PREC_COLS)
        if raw == "":
            return None, {"reason": "missing_prec_col"}
        try:
            return True, {"precision_at_10": float(raw)}
        except ValueError:
            return None, {"reason": "bad_prec", "raw": raw}
    return None, {"reason": "unknown_kind"}


def index_per_query(rows: list[dict[str, str]], feature_view: str = "") -> dict[str, dict]:
    out = {}
    for r in rows:
        if feature_view and r.get("feature_view", "") not in {"", feature_view}:
            # allow empty feature_view on baselines
            if r.get("feature_view") and r.get("feature_view") != feature_view:
                if r.get("method") not in {"baseline", "aa", "composition"}:
                    continue
        qid = (r.get("query_cds_id") or r.get("cds_id") or "").strip()
        if qid:
            out[qid] = r
    return out


def index_predictions(rows: list[dict[str, str]], method: str) -> dict[str, dict]:
    out = {}
    for r in rows:
        if r.get("method") != method:
            continue
        if str(r.get("is_gap", "")).lower() not in {"1", "true", "yes", ""}:
            # sealed file is gap-only; allow missing is_gap
            if r.get("is_gap") not in (None, ""):
                continue
        qid = (r.get("query_cds_id") or r.get("cds_id") or "").strip()
        if qid:
            out[qid] = r
    return out


def sealed_broad_correct(row: dict[str, str]) -> bool | None:
    tb = row.get("true_broad_label", "")
    pb = row.get("predicted_broad_label", "")
    if not tb or tb in NON_EVAL:
        return None
    if str(row.get("abstain", "")).lower() in {"1", "true", "yes"}:
        return False
    if not pb:
        return False
    return pb == tb


def genome_clustered_delta(
    moe_ok: dict[str, bool],
    bc3_ok: dict[str, bool],
    genomes: dict[str, str],
) -> dict:
    shared = sorted(set(moe_ok) & set(bc3_ok))
    by_g: dict[str, list[float]] = defaultdict(list)
    for qid in shared:
        g = genomes.get(qid) or "unknown"
        by_g[g].append(float(moe_ok[qid]) - float(bc3_ok[qid]))
    means = [sum(v) / len(v) for v in by_g.values() if v]
    n_genomes = len(means)
    if n_genomes == 0:
        return {
            "beats_bc3": False, "ci_lo": None, "ci_hi": None,
            "genome_mean_delta": None, "n_gap": 0, "n_genomes": 0, "status": "incomplete",
        }
    mean = sum(means) / n_genomes
    if n_genomes == 1:
        ci_lo = ci_hi = None
    else:
        var = sum((x - mean) ** 2 for x in means) / (n_genomes - 1)
        se = math.sqrt(var / n_genomes)
        ci_lo = mean - 1.96 * se
        ci_hi = mean + 1.96 * se
    beats = mean > 0 and ci_lo is not None and ci_lo > 0
    return {
        "beats_bc3": bool(beats),
        "ci_lo": None if ci_lo is None else float(ci_lo),
        "ci_hi": None if ci_hi is None else float(ci_hi),
        "genome_mean_delta": float(mean),
        "n_gap": sum(len(v) for v in by_g.values()),
        "n_genomes": n_genomes,
        "status": "ok",
        "wording": "beats_bc3" if beats else "does_not_beat_bc3",
    }


def strata_counts(moe_ok: dict[str, bool], bc3_ok: dict[str, bool]) -> dict:
    counts = {"both": 0, "moe_only": 0, "comp_only": 0, "neither": 0}
    moe_only_ids = []
    for qid in set(moe_ok) & set(bc3_ok):
        m, c = moe_ok[qid], bc3_ok[qid]
        if m and c:
            counts["both"] += 1
        elif m and not c:
            counts["moe_only"] += 1
            moe_only_ids.append(qid)
        elif c and not m:
            counts["comp_only"] += 1
        else:
            counts["neither"] += 1
    return counts, moe_only_ids


def jaccard(a: set[str], b: set[str]) -> float | None:
    if not a and not b:
        return None
    u = a | b
    return len(a & b) / len(u) if u else None


def analyze_definition(
    name: str,
    moe_ok: dict[str, bool],
    bc3_ok: dict[str, bool],
    genomes: dict[str, str],
    extra: dict | None = None,
) -> dict:
    shared = set(moe_ok) & set(bc3_ok)
    # Drop None-equivalent: only bools in dicts
    gate = genome_clustered_delta(moe_ok, bc3_ok, genomes)
    counts, moe_only_ids = strata_counts(moe_ok, bc3_ok)
    n_moe = sum(1 for q in shared if moe_ok[q])
    n_bc3 = sum(1 for q in shared if bc3_ok[q])
    n = len(shared)
    out = {
        "definition_id": name,
        "n_evaluable": n,
        "n_moe_correct": n_moe,
        "n_bc3_correct": n_bc3,
        "moe_correct_rate": (n_moe / n) if n else None,
        "bc3_correct_rate": (n_bc3 / n) if n else None,
        "counts": counts,
        "moe_only_ids_sha256": hashlib.sha256(
            ("\n".join(sorted(moe_only_ids))).encode()
        ).hexdigest() if moe_only_ids else None,
        "n_moe_only": len(moe_only_ids),
        "gate": gate,
        "status": "ok" if n and gate.get("status") == "ok" else "incomplete",
    }
    if extra:
        out.update(extra)
    out["_moe_only_set"] = set(moe_only_ids)  # stripped before JSON
    return out


def run(
    *,
    gap_ids_path: str,
    sealed_predictions: str,
    moe_per_query: str,
    bc3_per_query: str,
    metadata: str,
    family_labels: str | None,
    family_mode: str,
    moe_family_per_query: str | None,
    bc3_family_per_query: str | None,
    moe_view: str,
    bc3_view: str,
) -> dict:
    gap_ids = set(_gap_ids(gap_ids_path))
    broad_map, fam_map, genome_map = _meta_maps(metadata, family_labels)
    sealed = _load_tsv(sealed_predictions)
    moe_pred = index_predictions(sealed, "MoE_gap")
    bc3_pred = index_predictions(sealed, "BC3_aa")

    moe_pq = index_per_query(_load_tsv(moe_per_query), moe_view)
    bc3_pq = index_per_query(_load_tsv(bc3_per_query), bc3_view)

    # --- broad_mv from sealed + replicate from neighbors ---
    moe_broad, bc3_broad = {}, {}
    n_rep_agree = n_rep_disagree = n_rep_missing = 0
    for qid in gap_ids:
        if qid in moe_pred and qid in bc3_pred:
            m = sealed_broad_correct(moe_pred[qid])
            c = sealed_broad_correct(bc3_pred[qid])
            if m is not None and c is not None:
                moe_broad[qid] = m
                bc3_broad[qid] = c
        # replicate from neighbors when possible
        if qid in moe_pq and qid in bc3_pq:
            m2, _ = success_from_mv(qid, _nbr_ids(moe_pq[qid]), broad_map, broad_map)
            c2, _ = success_from_mv(qid, _nbr_ids(bc3_pq[qid]), broad_map, broad_map)
            if qid in moe_broad and m2 is not None:
                if m2 == moe_broad[qid]:
                    n_rep_agree += 1
                else:
                    n_rep_disagree += 1
            else:
                n_rep_missing += 1

    defs = {}
    defs["broad_mv_k10"] = analyze_definition(
        "broad_mv_k10", moe_broad, bc3_broad, genome_map,
        extra={"label_field": "broad", "source": "sealed_predictions"},
    )

    # --- hit@10 / precision@10 (broad columns) ---
    moe_hit, bc3_hit = {}, {}
    moe_prec, bc3_prec = {}, {}
    prec_vals_moe, prec_vals_bc3 = [], []
    missing_hit = missing_prec = 0
    for qid in gap_ids:
        if qid not in moe_pq or qid not in bc3_pq:
            continue
        mh, minfo = success_hit_prec(moe_pq[qid], kind="hit")
        ch, cinfo = success_hit_prec(bc3_pq[qid], kind="hit")
        if mh is None or ch is None:
            missing_hit += 1
        else:
            moe_hit[qid] = mh
            bc3_hit[qid] = ch
        mp, mpinfo = success_hit_prec(moe_pq[qid], kind="prec_ge")
        cp, cpinfo = success_hit_prec(bc3_pq[qid], kind="prec_ge")
        if mp is None or cp is None:
            missing_prec += 1
        else:
            moe_prec[qid] = mp
            bc3_prec[qid] = cp
        _, mcont = success_hit_prec(moe_pq[qid], kind="prec_cont")
        _, ccont = success_hit_prec(bc3_pq[qid], kind="prec_cont")
        if "precision_at_10" in mcont:
            prec_vals_moe.append(mcont["precision_at_10"])
        if "precision_at_10" in ccont:
            prec_vals_bc3.append(ccont["precision_at_10"])

    defs["hit_at_10"] = analyze_definition(
        "hit_at_10", moe_hit, bc3_hit, genome_map,
        extra={
            "label_field": "broad",
            "source": "per_query_broad",
            "n_missing_column_pairs": missing_hit,
        },
    )
    defs["precision_at_10_ge_0.5"] = analyze_definition(
        "precision_at_10_ge_0.5", moe_prec, bc3_prec, genome_map,
        extra={
            "label_field": "broad",
            "source": "per_query_broad",
            "n_missing_column_pairs": missing_prec,
            "continuous_mean_moe": (
                sum(prec_vals_moe) / len(prec_vals_moe) if prec_vals_moe else None
            ),
            "continuous_mean_bc3": (
                sum(prec_vals_bc3) / len(prec_vals_bc3) if prec_vals_bc3 else None
            ),
        },
    )

    # --- family ---
    family_status = "ok"
    family_def_id = None
    moe_fam, bc3_fam = {}, {}
    if family_mode == "family_retrieval":
        family_def_id = "family_mv_k10"
        if not moe_family_per_query or not bc3_family_per_query:
            family_status = "family_per_query_missing"
        elif not any(fam_map.values()):
            family_status = "family_labels_missing"
        else:
            mf = index_per_query(_load_tsv(moe_family_per_query), "")
            cf = index_per_query(_load_tsv(bc3_family_per_query), "")
            for qid in gap_ids:
                if qid not in mf or qid not in cf:
                    continue
                m_ok, _ = success_from_mv(qid, _nbr_ids(mf[qid]), fam_map, fam_map)
                c_ok, _ = success_from_mv(qid, _nbr_ids(cf[qid]), fam_map, fam_map)
                if m_ok is not None and c_ok is not None:
                    moe_fam[qid] = m_ok
                    bc3_fam[qid] = c_ok
            if len(set(moe_fam) & set(bc3_fam)) < 1:
                family_status = "family_per_query_missing"
    elif family_mode == "on_broad_neighbors":
        family_def_id = "family_mv_k10_on_broad_neighbors"
        if not any(fam_map.values()):
            family_status = "family_labels_missing"
        else:
            for qid in gap_ids:
                if qid not in moe_pq or qid not in bc3_pq:
                    continue
                m_ok, _ = success_from_mv(qid, _nbr_ids(moe_pq[qid]), fam_map, fam_map)
                c_ok, _ = success_from_mv(qid, _nbr_ids(bc3_pq[qid]), fam_map, fam_map)
                if m_ok is not None and c_ok is not None:
                    moe_fam[qid] = m_ok
                    bc3_fam[qid] = c_ok
            if len(set(moe_fam) & set(bc3_fam)) < 1:
                family_status = "family_labels_missing"
    else:
        family_status = "invalid_family_mode"

    if family_def_id and family_status == "ok":
        defs[family_def_id] = analyze_definition(
            family_def_id, moe_fam, bc3_fam, genome_map,
            extra={
                "label_field": "family",
                "family_mode": family_mode,
                "claim_language": (
                    "family retrieval / family MV"
                    if family_mode == "family_retrieval"
                    else "family MV on broad neighbors only — not family retrieval"
                ),
            },
        )
        # Multi-metric family (mode b): hit@10 + precision@10 from family per-query
        if family_mode == "family_retrieval" and moe_family_per_query and bc3_family_per_query:
            mf = index_per_query(_load_tsv(moe_family_per_query), "")
            cf = index_per_query(_load_tsv(bc3_family_per_query), "")
            moe_fhit, bc3_fhit = {}, {}
            moe_fprec, bc3_fprec = {}, {}
            miss_fh = miss_fp = 0
            for qid in gap_ids:
                if qid not in mf or qid not in cf:
                    continue
                mh, _ = success_hit_prec(mf[qid], kind="hit")
                ch, _ = success_hit_prec(cf[qid], kind="hit")
                if mh is None or ch is None:
                    miss_fh += 1
                else:
                    moe_fhit[qid] = mh
                    bc3_fhit[qid] = ch
                mp, _ = success_hit_prec(mf[qid], kind="prec_ge")
                cp, _ = success_hit_prec(cf[qid], kind="prec_ge")
                if mp is None or cp is None:
                    miss_fp += 1
                else:
                    moe_fprec[qid] = mp
                    bc3_fprec[qid] = cp
            defs["family_hit_at_10"] = analyze_definition(
                "family_hit_at_10", moe_fhit, bc3_fhit, genome_map,
                extra={
                    "label_field": "family",
                    "family_mode": family_mode,
                    "source": "family_per_query",
                    "n_missing_column_pairs": miss_fh,
                },
            )
            defs["family_precision_at_10_ge_0.5"] = analyze_definition(
                "family_precision_at_10_ge_0.5", moe_fprec, bc3_fprec, genome_map,
                extra={
                    "label_field": "family",
                    "family_mode": family_mode,
                    "source": "family_per_query",
                    "n_missing_column_pairs": miss_fp,
                },
            )
    elif family_def_id:
        defs[family_def_id] = {
            "definition_id": family_def_id,
            "status": "incomplete",
            "reason": family_status,
            "family_mode": family_mode,
            "n_evaluable": 0,
            "gate": {"beats_bc3": False, "status": "incomplete"},
            "_moe_only_set": set(),
        }
        if family_mode == "family_retrieval":
            for fid in ("family_hit_at_10", "family_precision_at_10_ge_0.5"):
                defs[fid] = {
                    "definition_id": fid,
                    "status": "incomplete",
                    "reason": family_status,
                    "family_mode": family_mode,
                    "n_evaluable": 0,
                    "gate": {"beats_bc3": False, "status": "incomplete"},
                    "_moe_only_set": set(),
                }

    # Jaccard vs broad
    broad_set = defs["broad_mv_k10"].get("_moe_only_set") or set()
    overlap = {}
    for name, block in defs.items():
        if name == "broad_mv_k10":
            continue
        s = block.get("_moe_only_set") or set()
        j = jaccard(broad_set, s)
        overlap[f"broad_mv_k10_vs_{name}"] = {
            "jaccard": j,
            "broad_conditional_niche_language": (
                j is not None and j < JACCARD_BROAD_CONDITIONAL
            ),
        }

    # Completeness: mandatory defs for mode (b)
    mandatory = ["broad_mv_k10", "hit_at_10", "precision_at_10_ge_0.5"]
    if family_mode == "family_retrieval":
        mandatory.extend([
            "family_mv_k10",
            "family_hit_at_10",
            "family_precision_at_10_ge_0.5",
        ])
    elif family_mode == "on_broad_neighbors":
        mandatory.append("family_mv_k10_on_broad_neighbors")

    incomplete_reasons = []
    for m in mandatory:
        b = defs.get(m) or {}
        if b.get("status") != "ok" or not b.get("n_evaluable"):
            incomplete_reasons.append(m)

    # Unequal evaluable warning
    eval_ns = {k: (defs[k].get("n_evaluable") or 0) for k in mandatory if k in defs}
    if len(set(eval_ns.values())) > 1:
        incomplete_reasons.append("unequal_n_evaluable_across_defs")

    status = "ok" if not incomplete_reasons else "incomplete"
    # Strip private sets; collect moe_only for overlap already done
    public_defs = {}
    for k, v in defs.items():
        vv = dict(v)
        vv.pop("_moe_only_set", None)
        public_defs[k] = vv

    # Strengthen Fail only if complete AND no definition beats BC3
    any_beats = any(
        (public_defs.get(m) or {}).get("gate", {}).get("beats_bc3") for m in mandatory
    )
    strengthen_fail = status == "ok" and not any_beats

    return {
        "generated_at": _utc_now(),
        "code_commit": _git_head(),
        "status": status,
        "incomplete_reasons": incomplete_reasons,
        "strengthen_sealed_fail_allowed": strengthen_fail,
        "family_mode": family_mode,
        "k": TOPK,
        "gap_n": len(gap_ids),
        "beats_rule": "genome_mean_delta > 0 AND ci_lo > 0 (54_attach_gap_gate)",
        "provenance": {
            "gap_ids_sha256": _sha256(gap_ids_path),
            "sealed_predictions_sha256": _sha256(sealed_predictions),
            "moe_per_query_sha256": _sha256(moe_per_query),
            "bc3_per_query_sha256": _sha256(bc3_per_query),
            "metadata_sha256": _sha256(metadata),
            "family_labels_sha256": _sha256(family_labels) if family_labels else None,
            "moe_family_per_query_sha256": _sha256(moe_family_per_query)
            if moe_family_per_query else None,
            "bc3_family_per_query_sha256": _sha256(bc3_family_per_query)
            if bc3_family_per_query else None,
        },
        "replicate_check_broad_mv": {
            "n_agree": n_rep_agree,
            "n_disagree": n_rep_disagree,
            "n_missing_neighbor_replicate": n_rep_missing,
            "status": "ok" if n_rep_disagree == 0 and n_rep_agree > 0 else "review",
        },
        "definitions": public_defs,
        "rescue_overlap": overlap,
        "claim_boundary": (
            "Supporting sensitivity only. Primary product endpoint remains broad "
            "precision–coverage. No MoE Pass from A. Incomplete runs must not "
            "strengthen the sealed MoE-gap Fail."
        ),
    }


def render_md(payload: dict) -> str:
    lines = [
        "# Gap metric / label sensitivity (Workstream A)",
        "",
        f"**Generated:** {payload.get('generated_at')}",
        f"**Status:** **{payload.get('status')}**",
        f"**Family mode:** {payload.get('family_mode')}",
        f"**Strengthen sealed Fail allowed:** {payload.get('strengthen_sealed_fail_allowed')}",
        "",
        payload.get("claim_boundary", ""),
        "",
    ]
    if payload.get("incomplete_reasons"):
        lines.append("## Incomplete reasons")
        for r in payload["incomplete_reasons"]:
            lines.append(f"- `{r}`")
        lines.append("")
    lines.extend(["## Per-definition gates (does MoE beat BC3?)", ""])
    for name, block in (payload.get("definitions") or {}).items():
        g = block.get("gate") or {}
        lines.append(
            f"- **{name}**: status={block.get('status')} n={block.get('n_evaluable')} "
            f"moe_rate={block.get('moe_correct_rate')} bc3_rate={block.get('bc3_correct_rate')} "
            f"Δ={g.get('genome_mean_delta')} CI=[{g.get('ci_lo')}, {g.get('ci_hi')}] "
            f"**{g.get('wording', g.get('beats_bc3'))}** "
            f"counts={block.get('counts')}"
        )
    lines.extend(["", "## MoE-only overlap vs broad_mv_k10", ""])
    for k, v in (payload.get("rescue_overlap") or {}).items():
        lines.append(
            f"- {k}: jaccard={v.get('jaccard')} "
            f"broad_conditional={v.get('broad_conditional_niche_language')}"
        )
    lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument(
        "--gap-ids",
        default="phase0/diamond_phase2/confirm/gap_query_ids.tsv",
    )
    p.add_argument(
        "--sealed-broad-predictions",
        default="phase0/retrieval_phase2/gap_confirm/gap_moe_vs_bc3_predictions.tsv",
    )
    p.add_argument(
        "--moe-per-query",
        default="phase0/retrieval_phase2/gap_confirm/MoE_gap_per_query.tsv",
        help="Broad-label retrieval per-query for MoE view",
    )
    p.add_argument(
        "--bc3-per-query",
        default="phase0/retrieval_phase2/gap_confirm/BC3_aa_per_query.tsv",
    )
    p.add_argument("--moe-view", default="F7_pca20")
    p.add_argument("--bc3-view", default="BC3_aa")
    p.add_argument("--metadata", default="phase0/cds_phase2/cds_metadata.tsv")
    p.add_argument(
        "--family-labels",
        default="",
        help="Optional TSV with cds_id,primary_family_label (else metadata column)",
    )
    p.add_argument(
        "--family-mode",
        choices=("family_retrieval", "on_broad_neighbors"),
        default="family_retrieval",
        help="(b) family_retrieval preferred; (a) on_broad_neighbors rename-only",
    )
    p.add_argument("--moe-family-per-query", default="")
    p.add_argument("--bc3-family-per-query", default="")
    p.add_argument("--out-json", default="phase0/reports/gap_metric_sensitivity.json")
    p.add_argument("--out-md", default="phase0/reports/gap_metric_sensitivity.md")
    p.add_argument("--sync-team-reviews", default="team_reviews/artifacts")
    args = p.parse_args(argv)

    required = [
        args.gap_ids, args.sealed_broad_predictions,
        args.moe_per_query, args.bc3_per_query, args.metadata,
    ]
    missing = [x for x in required if not os.path.isfile(x)]
    if missing:
        payload = {
            "generated_at": _utc_now(),
            "status": "missing_inputs",
            "missing": missing,
            "claim_boundary": "No analysis; fix paths on LRC.",
            "strengthen_sealed_fail_allowed": False,
        }
        os.makedirs(os.path.dirname(args.out_json) or ".", exist_ok=True)
        with open(args.out_json, "w") as f:
            json.dump(payload, f, indent=2, sort_keys=True)
            f.write("\n")
        with open(args.out_md, "w") as f:
            f.write(render_md(payload))
        print("missing_inputs", missing)
        return 1

    # Column preflight for broad hit/precision
    moe_sample = _load_tsv(args.moe_per_query)[:1]
    if moe_sample:
        row = moe_sample[0]
        if not _pick_col(row, _HIT_COLS):
            print("ERROR: MoE per-query missing hit@10 / retrieval_at_10 (broad) column", flush=True)
            return 1
        if not _pick_col(row, _PREC_COLS):
            print("ERROR: MoE per-query missing precision_at_10 (broad) column", flush=True)
            return 1
        if "topk_neighbor_cds_ids" not in row:
            print("ERROR: MoE per-query missing topk_neighbor_cds_ids", flush=True)
            return 1

    payload = run(
        gap_ids_path=args.gap_ids,
        sealed_predictions=args.sealed_broad_predictions,
        moe_per_query=args.moe_per_query,
        bc3_per_query=args.bc3_per_query,
        metadata=args.metadata,
        family_labels=args.family_labels or None,
        family_mode=args.family_mode,
        moe_family_per_query=args.moe_family_per_query or None,
        bc3_family_per_query=args.bc3_family_per_query or None,
        moe_view=args.moe_view,
        bc3_view=args.bc3_view,
    )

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
            (args.out_json, "gap_metric_sensitivity.json"),
            (args.out_md, "gap_metric_sensitivity.md"),
        ):
            dst = os.path.join(sync, name)
            with open(src) as fi, open(dst, "w") as fo:
                fo.write(fi.read())

    print("wrote", args.out_json)
    print("status", payload["status"])
    print("strengthen_sealed_fail_allowed", payload["strengthen_sealed_fail_allowed"])
    return 0 if payload["status"] in {"ok", "incomplete"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
