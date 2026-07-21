#!/usr/bin/env python3
"""kNN retrieval evaluation: MoE F1/F2 vs composition baselines.

Scores queries (default: split_random=query, eligible, finite features) against
an atlas member list using standardized cosine distance. Primary metrics:
same-label retrieval@k for ``--label-field genus`` or ``broad``.

Requires numpy.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import logging
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.broad_rules import NON_EVAL_LABELS  # noqa: E402
from lib.moe_feature_store import MoEFeatures  # noqa: E402
from lib.phase1c_geometry_config import preprocessing_for_view  # noqa: E402
from lib.provenance import git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("retrieval")

SPLIT_COLUMNS = {
    "random": "split_random",
    "leave_genome": "split_leave_genome",
    "leave_genus": "split_leave_genus",
}

CLUSTER_COL = {
    "easy": None,
    "medium": "cluster_90",
    "hard": "cluster_70",
    "very_hard": "cluster_50",
}

BASELINE_VIEWS: dict[str, str] = {
    "BC2_codon": "baseline",
    "BC3_aa": "baseline",
    "BC4_tetra": "baseline",
}

MOE_VIEWS: dict[str, str] = {
    "F1": "moe",
    "F2": "moe",
    "F3": "moe",
    "F4": "moe",
    "F5": "moe",
    "F7": "moe",
    "F7_max": "moe",
    "F7_meanmax": "moe",
    "F7_tertile": "moe",
    "F7_slide_max": "moe",
    "F7_entropy_weighted": "moe",
    "F9": "moe",
    "F9_300": "moe",
    "F9_600": "moe",
    "F9_900": "moe",
}

LABEL_FIELD_CONFIG: dict[str, tuple[str, frozenset[str]]] = {
    "genus": ("genus", frozenset()),
    "broad": ("broad_label", NON_EVAL_LABELS),
    "family": ("primary_family_label", frozenset()),
    "pfam_clan": ("pfam_clan", frozenset()),
}

ALL_VIEW_NAMES = frozenset(list(MOE_VIEWS) + list(BASELINE_VIEWS))

def load_rows(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def load_family_label_map(path: Path) -> dict[str, dict[str, str]]:
    if not path.is_file():
        return {}
    with open(path) as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    return {r["cds_id"]: r for r in rows if r.get("cds_id")}


def label_for_row(
    row: dict[str, str],
    label_field: str,
    family_map: dict[str, dict[str, str]],
) -> str:
    """Resolve label from family_labels join (preferred) or metadata column."""
    cid = row.get("cds_id", "")
    if label_field == "pfam_clan":
        rec = family_map.get(cid, {})
        return rec.get("pfam_clan", "") or row.get("pfam_clan", "") or ""
    if label_field == "family":
        rec = family_map.get(cid, {})
        return (
            rec.get("primary_family_label", "")
            or row.get("primary_family_label", "")
            or ""
        )
    meta_col, _ = LABEL_FIELD_CONFIG[label_field]
    return row.get(meta_col, "") or ""


def filter_atlas_by_label_count(
    atlas_idx: list[int],
    rows: list[dict[str, str]],
    label_field: str,
    family_map: dict[str, dict[str, str]],
    min_count: int,
) -> list[int]:
    if label_field not in ("family", "pfam_clan"):
        return atlas_idx
    counts: dict[str, int] = {}
    for i in atlas_idx:
        lbl = label_for_row(rows[i], label_field, family_map)
        if lbl:
            counts[lbl] = counts.get(lbl, 0) + 1
    return [
        i for i in atlas_idx
        if counts.get(label_for_row(rows[i], label_field, family_map), 0) >= min_count
    ]


def load_member_ids(path: Path) -> list[str]:
    return [ln.strip() for ln in path.read_text().splitlines() if ln.strip()]


def _id_set_sha256(ids: list[str]) -> str:
    return hashlib.sha256(("\n".join(sorted(ids)) + "\n").encode()).hexdigest()


def load_query_id_set(path: Path) -> set[str]:
    """Load cds_id set from a TSV (cds_id column) or one-id-per-line file."""
    text = path.read_text()
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return set()
    header_fields = lines[0].split("\t")
    if "cds_id" in header_fields:
        rows = csv.DictReader(io.StringIO(text), delimiter="\t")
        return {r["cds_id"].strip() for r in rows if r.get("cds_id", "").strip()}
    out: set[str] = set()
    for ln in lines:
        tok = ln.strip().split()[0]
        if tok and tok != "cds_id":
            out.add(tok)
    return out


def standardize_fit_transform(
    atlas_mat: np.ndarray, query_mat: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    mean = np.nanmean(atlas_mat, axis=0, dtype=np.float64)
    std = np.nanstd(atlas_mat, axis=0, dtype=np.float64)
    std = np.where(std < 1e-8, 1.0, std)
    a = ((atlas_mat - mean) / std).astype(np.float32)
    q = ((query_mat - mean) / std).astype(np.float32)
    a[~np.isfinite(a)] = 0.0
    q[~np.isfinite(q)] = 0.0
    return a, q


def l2_normalize(mat: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms = np.where(norms < 1e-8, 1.0, norms)
    return mat / norms


def finite_indices(feats: np.ndarray, indices: list[int]) -> list[int]:
    return [i for i in indices if np.isfinite(feats[i]).all()]


def build_feature_matrix(
    name: str,
    moe: MoEFeatures,
    vectors: np.lib.npyio.NpzFile,
) -> np.ndarray:
    if name in BASELINE_VIEWS:
        if name == "BC2_codon":
            return np.asarray(vectors["codon_usage"], dtype=np.float32)
        if name == "BC3_aa":
            return np.asarray(vectors["aa_composition"], dtype=np.float32)
        if name == "BC4_tetra":
            return np.asarray(vectors["tetranucleotide"], dtype=np.float32)
        raise ValueError(name)
    # MoE + Phase 1C geometry/ablation views live in MoEFeatures (incl. extra/*.npy).
    try:
        return moe.matrix(name)
    except ValueError as exc:
        raise ValueError(f"unknown feature view {name!r}") from exc


def atlas_exclusion_mask(
    identity: str,
    query_row: dict[str, str],
    atlas_rows: list[dict[str, str]],
    atlas_cds_ids: list[str],
    *,
    exclude_same_genus: bool = False,
) -> np.ndarray:
    n = len(atlas_cds_ids)
    mask = np.zeros(n, dtype=bool)
    q_cid = query_row["cds_id"]
    q_genus = query_row.get("genus", "") if exclude_same_genus else ""
    cluster_col = CLUSTER_COL[identity]
    q_cluster = query_row.get(cluster_col, "") if cluster_col else ""

    for j in range(n):
        if atlas_cds_ids[j] == q_cid:
            mask[j] = True
            continue
        if (
            exclude_same_genus
            and q_genus
            and atlas_rows[j].get("genus", "") == q_genus
        ):
            mask[j] = True
            continue
        if cluster_col and q_cluster and atlas_rows[j].get(cluster_col, "") == q_cluster:
            mask[j] = True
    return mask


def retrieval_at_k(
    sim: np.ndarray,
    excluded: np.ndarray,
    atlas_labels: list[str],
    query_label: str,
    k: int,
) -> tuple[bool, bool, int]:
    """Return (same_label_hit@k, cross_label_in_topk, n_neighbors_used)."""
    sim = sim.copy()
    sim[excluded] = -np.inf
    n_avail = int(np.isfinite(sim).sum())
    if n_avail == 0 or not query_label:
        return False, False, 0
    kk = min(k, n_avail)
    idx = np.argpartition(-sim, kk - 1)[:kk]
    idx = idx[np.argsort(-sim[idx])]
    same = any(atlas_labels[j] == query_label for j in idx)
    cross = any(atlas_labels[j] != query_label for j in idx)
    return same, cross, kk


def precision_at_k(
    sim: np.ndarray,
    excluded: np.ndarray,
    atlas_labels: list[str],
    query_label: str,
    k: int,
) -> tuple[float, int]:
    """Fraction of top-k neighbors with the same label; also n_neighbors_used."""
    sim = sim.copy()
    sim[excluded] = -np.inf
    n_avail = int(np.isfinite(sim).sum())
    if n_avail == 0 or not query_label:
        return float("nan"), 0
    kk = min(k, n_avail)
    idx = np.argpartition(-sim, kk - 1)[:kk]
    idx = idx[np.argsort(-sim[idx])]
    n_same = sum(1 for j in idx if atlas_labels[j] == query_label)
    # Fixed-denominator precision@k: unavailable slots contribute zero.
    return n_same / float(k), kk


def ndcg_at_k(
    sim: np.ndarray,
    excluded: np.ndarray,
    atlas_labels: list[str],
    query_label: str,
    k: int,
    relevant_available: int | None = None,
) -> tuple[float, int, int]:
    """Binary-label nDCG@k and post-mask availability diagnostics."""
    masked = sim.copy()
    masked[excluded] = -np.inf
    valid = np.isfinite(masked)
    n_avail = int(valid.sum())
    if n_avail == 0 or not query_label:
        return float("nan"), n_avail, 0
    kk = min(k, n_avail)
    idx = np.argpartition(-masked, kk - 1)[:kk]
    idx = idx[np.argsort(-masked[idx])]
    relevance = np.asarray(
        [atlas_labels[j] == query_label for j in idx], dtype=np.float64,
    )
    discounts = 1.0 / np.log2(np.arange(2, kk + 2, dtype=np.float64))
    dcg = float((relevance * discounts).sum())
    if relevant_available is None:
        relevant_available = sum(
            atlas_labels[j] == query_label for j in np.flatnonzero(valid)
        )
    if relevant_available == 0:
        return float("nan"), n_avail, relevant_available
    ideal_n = min(relevant_available, kk)
    idcg = float(discounts[:ideal_n].sum()) if ideal_n else 0.0
    return (dcg / idcg if idcg > 0 else 0.0), n_avail, relevant_available


def first_hit_rank(
    sim: np.ndarray,
    excluded: np.ndarray,
    atlas_labels: list[str],
    query_label: str,
) -> tuple[int | None, int]:
    """Return (1-based rank of first same-label neighbor, n_available)."""
    sim = sim.copy()
    sim[excluded] = -np.inf
    finite = np.isfinite(sim)
    n_avail = int(finite.sum())
    if n_avail == 0 or not query_label:
        return None, 0
    idx = np.argsort(-sim)
    rank = 0
    for j in idx:
        if not np.isfinite(sim[j]):
            break
        rank += 1
        if atlas_labels[j] == query_label:
            return rank, n_avail
    return None, n_avail


def topk_neighbor_indices(
    sim: np.ndarray,
    excluded: np.ndarray,
    k: int,
) -> tuple[np.ndarray, int]:
    """Return (atlas column indices of top-k by similarity, n_neighbors_used)."""
    sim = sim.copy()
    sim[excluded] = -np.inf
    n_avail = int(np.isfinite(sim).sum())
    if n_avail == 0:
        return np.array([], dtype=np.int64), 0
    kk = min(k, n_avail)
    idx = np.argpartition(-sim, kk - 1)[:kk]
    return idx[np.argsort(-sim[idx])], kk


def intersect_indices(
    feats_list: list[np.ndarray],
    atlas_idx: list[int],
    query_idx: list[int],
) -> tuple[list[int], list[int]]:
    a_set = set(atlas_idx)
    q_set = set(query_idx)
    for feats in feats_list:
        a_set &= set(finite_indices(feats, list(a_set)))
        q_set &= set(finite_indices(feats, list(q_set)))
    return sorted(a_set), sorted(q_set)


def fused_similarity_matrix(
    view_names: list[str],
    moe: MoEFeatures,
    vectors: np.lib.npyio.NpzFile,
    atlas_idx: list[int],
    query_idx: list[int],
) -> tuple[np.ndarray, list[int], list[int]]:
    """Mean standardized cosine similarity across views."""
    feat_mats = [
        build_feature_matrix(v, moe, vectors) for v in view_names
    ]
    atlas_idx, query_idx = intersect_indices(feat_mats, atlas_idx, query_idx)
    if not atlas_idx or not query_idx:
        return np.zeros((0, 0), dtype=np.float32), atlas_idx, query_idx

    sims: list[np.ndarray] = []
    for feats in feat_mats:
        a_mat = feats[atlas_idx]
        q_mat = feats[query_idx]
        a_std, q_std = standardize_fit_transform(a_mat, q_mat)
        a_norm = l2_normalize(a_std)
        q_norm = l2_normalize(q_std)
        sims.append(q_norm @ a_norm.T)
    fused = np.mean(sims, axis=0).astype(np.float32)
    return fused, atlas_idx, query_idx


def available_views(moe: MoEFeatures, *, include_baselines: bool = True) -> set[str]:
    views = set(moe.available_moe_views())
    if include_baselines:
        views |= set(BASELINE_VIEWS)
    return views


def evaluate_view(
    feats: np.ndarray,
    rows: list[dict[str, str]],
    atlas_idx: list[int],
    query_idx: list[int],
    atlas_rows: list[dict[str, str]],
    atlas_cds_ids: list[str],
    atlas_labels: list[str],
    label_field: str,
    family_map: dict[str, dict[str, str]],
    score_label: str,
    identity: str,
    ks: list[int],
    query_chunk: int,
    preprocessing: str = "standardize",
    export_topk_neighbors: bool = False,
    exclude_same_genus: bool = False,
) -> tuple[dict[str, float | int], list[dict[str, str]]]:
    a_mat = feats[atlas_idx]
    q_mat = feats[query_idx]
    if preprocessing in {"standardize", "atlas_pc_standardize"}:
        a_std, q_std = standardize_fit_transform(a_mat, q_mat)
    elif preprocessing == "variance_preserving":
        a_std = np.asarray(a_mat, dtype=np.float32)
        q_std = np.asarray(q_mat, dtype=np.float32)
    else:
        raise ValueError(f"unknown retrieval preprocessing {preprocessing!r}")
    a_norm = l2_normalize(a_std)
    q_norm = l2_normalize(q_std)

    max_k = max(ks)
    hits = {k: 0 for k in ks}
    cross_hits = {k: 0 for k in ks}
    prec_sums = {k: 0.0 for k in ks}
    n_scored = 0
    n_zero_neighbors = 0
    n_one_to_k_minus_one = 0
    n_at_least_k = 0
    ndcg_sum = 0.0
    n_ndcg_scored = 0
    rr_sum = 0.0
    rank_sum = 0.0
    rank_count = 0
    n_queries = len(query_idx)
    per_query: list[dict[str, str]] = []
    label_lists: dict[str, list[int]] = {}
    for i, label in enumerate(atlas_labels):
        label_lists.setdefault(label, []).append(i)
    label_indices = {
        label: np.asarray(indices, dtype=int)
        for label, indices in label_lists.items()
    }
    empty_idx = np.asarray([], dtype=int)
    atlas_id_array = np.asarray(atlas_cds_ids)
    atlas_genus_array = (
        np.asarray([row.get("genus", "") for row in atlas_rows])
        if exclude_same_genus else None
    )
    cluster_col = CLUSTER_COL[identity]
    atlas_cluster_array = (
        np.asarray([row.get(cluster_col, "") for row in atlas_rows])
        if cluster_col else None
    )

    for start in range(0, n_queries, query_chunk):
        end = min(start + query_chunk, n_queries)
        sim_block = q_norm[start:end] @ a_norm.T
        for bi in range(end - start):
            qi = query_idx[start + bi]
            q_row = rows[qi]
            q_label = label_for_row(q_row, label_field, family_map)
            if not q_label:
                continue
            excluded = atlas_id_array == q_row["cds_id"]
            if exclude_same_genus and atlas_genus_array is not None:
                q_genus = q_row.get("genus", "")
                if q_genus:
                    excluded = excluded | (atlas_genus_array == q_genus)
            if cluster_col:
                q_cluster = q_row.get(cluster_col, "")
                if q_cluster:
                    excluded = excluded | (atlas_cluster_array == q_cluster)
            sim_vec = sim_block[bi]
            same10, cross10, nn = retrieval_at_k(
                sim_vec, excluded, atlas_labels, q_label, max_k,
            )
            same_label_idx = label_indices.get(q_label, empty_idx)
            n_relevant_available = int(
                len(same_label_idx) - excluded[same_label_idx].sum()
            )
            ndcg, n_avail, n_relevant = ndcg_at_k(
                sim_vec, excluded, atlas_labels, q_label, max_k,
                relevant_available=n_relevant_available,
            )
            neighbor_ids = ""
            if export_topk_neighbors:
                nbr_idx, _ = topk_neighbor_indices(sim_vec, excluded, max_k)
                neighbor_ids = ";".join(atlas_cds_ids[j] for j in nbr_idx)
            if nn == 0:
                n_zero_neighbors += 1
                zero_row = {
                    "query_cds_id": q_row["cds_id"],
                    "identity_setting": identity,
                    "label_field": score_label,
                    "query_label": q_label,
                    "scored": "0",
                    "n_postmask_available": str(n_avail),
                    "n_relevant_available": str(n_relevant),
                    "retrieval_preprocessing": preprocessing,
                }
                if export_topk_neighbors:
                    zero_row["topk_neighbor_cds_ids"] = neighbor_ids
                per_query.append(zero_row)
                continue
            n_scored += 1
            if n_avail < max_k:
                n_one_to_k_minus_one += 1
            else:
                n_at_least_k += 1
            if np.isfinite(ndcg):
                ndcg_sum += float(ndcg)
                n_ndcg_scored += 1
            hit_flags: dict[int, bool] = {}
            prec_vals: dict[int, float] = {}
            for k in ks:
                same, cross, _ = retrieval_at_k(sim_vec, excluded, atlas_labels, q_label, k)
                prec, _ = precision_at_k(sim_vec, excluded, atlas_labels, q_label, k)
                hit_flags[k] = same
                prec_vals[k] = prec
                if same:
                    hits[k] += 1
                if cross:
                    cross_hits[k] += 1
                if np.isfinite(prec):
                    prec_sums[k] += float(prec)

            rank, _ = first_hit_rank(sim_vec, excluded, atlas_labels, q_label)
            if rank is not None:
                rr_sum += 1.0 / rank
                rank_sum += float(rank)
                rank_count += 1
            row = {
                "query_cds_id": q_row["cds_id"],
                "identity_setting": identity,
                "label_field": score_label,
                "query_label": q_label,
                "rank_first_hit": "" if rank is None else str(rank),
                "rr_first_hit": f"{(1.0 / rank):.6f}" if rank is not None else "0",
                f"ndcg_at_{max_k}": f"{ndcg:.6f}" if np.isfinite(ndcg) else "",
                "scored": "1",
                "n_postmask_available": str(n_avail),
                "n_relevant_available": str(n_relevant),
                "retrieval_preprocessing": preprocessing,
            }
            if export_topk_neighbors:
                row["topk_neighbor_cds_ids"] = neighbor_ids
            for k in ks:
                row[f"hit_at_{k}"] = "1" if hit_flags[k] else "0"
                row[f"precision_at_{k}"] = (
                    f"{prec_vals[k]:.6f}" if np.isfinite(prec_vals[k]) else ""
                )
            per_query.append(row)

    mrr_global = rr_sum / n_scored if n_scored else float("nan")
    out = {
        "n_queries": n_queries,
        "n_scored": n_scored,
        # Legacy key retained for existing downstream contracts. This value is
        # global first-relevant reciprocal rank, not truncated at max_k.
        f"mrr_at_{max_k}_{score_label}": mrr_global,
        f"mrr_global_{score_label}": mrr_global,
        f"mean_rank_{score_label}": rank_sum / rank_count if rank_count else float("nan"),
        f"ndcg_at_{max_k}_{score_label}": (
            ndcg_sum / n_ndcg_scored if n_ndcg_scored else float("nan")
        ),
        "n_ndcg_scored": n_ndcg_scored,
        "n_zero_neighbors": n_zero_neighbors,
        f"n_1_to_{max_k - 1}_neighbors": n_one_to_k_minus_one,
        f"n_at_least_{max_k}_neighbors": n_at_least_k,
    }
    for k in ks:
        out[f"retrieval_at_{k}_{score_label}"] = hits[k] / n_scored if n_scored else float("nan")
        out[f"cross_{score_label}_at_{k}"] = cross_hits[k] / n_scored if n_scored else float("nan")
        out[f"precision_at_{k}_{score_label}"] = (
            prec_sums[k] / n_scored if n_scored else float("nan")
        )
    return out, per_query


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--vectors", type=Path, default=Path("phase0/cds/cds_vectors.npz"))
    p.add_argument("--f2", type=Path, default=Path("phase0/features/F2.npy"))
    p.add_argument("--features-dir", type=Path, default=Path("phase0/features"),
                   help="Directory with F1–F7 .npy arrays aligned to metadata.")
    p.add_argument("--f1", type=Path, default=Path("phase0/features/F1.npy"),
                   help="MoE F1 routing matrix (optional; skipped if missing).")
    p.add_argument("--moe-only", action="store_true",
                   help="Evaluate MoE-native views only (F1–F7); skip composition baselines.")
    p.add_argument("--atlas-members", type=Path,
                   default=Path("phase0/atlas/atlas_A1_members.tsv"))
    p.add_argument("--atlas-id", default="A1")
    p.add_argument("--split-policy", choices=sorted(SPLIT_COLUMNS), default="random")
    p.add_argument("--query-split", default="query")
    p.add_argument("--identity", action="append", default=[])
    p.add_argument("--topk", type=int, default=10)
    p.add_argument("--ks", default="1,5,10",
                   help="Comma-separated retrieval@k values to emit (default: 1,5,10)")
    p.add_argument("--label-field", choices=tuple(LABEL_FIELD_CONFIG), default="broad",
                   help="Metadata column for same-label retrieval@k.")
    p.add_argument("--family-labels", type=Path,
                   default=Path("phase0/labels/family_labels.tsv"),
                   help="Join pfam_clan when --label-field pfam_clan.")
    p.add_argument("--min-family-atlas", type=int, default=5,
                   help="Min atlas members per family label (family/pfam_clan only).")
    p.add_argument("--query-chunk", type=int, default=512)
    p.add_argument("--fuse-views", default="",
                   help="Comma-separated views for hybrid retrieval "
                        "(e.g. F2,BC3_aa). Runs an extra fused eval pass.")
    p.add_argument("--skip-single-views", action="store_true",
                   help="Skip per-view eval; only run --fuse-views (must be set).")
    p.add_argument("--output", type=Path,
                   default=Path("phase0/retrieval/retrieval_metrics.tsv"))
    p.add_argument("--per-query-output", type=Path, default=None,
                   help="Optional TSV for per-query paired diagnostics.")
    p.add_argument("--query-ids-file", type=Path, default=None,
                   help="Optional TSV/list of cds_id to restrict queries (header optional; "
                        "uses cds_id column if present). Composition-weak regime slices.")
    p.add_argument("--regime", default="",
                   help="Optional tag written into per-query rows (e.g. remote_family).")
    p.add_argument("--fresh", action="store_true",
                   help="Overwrite output instead of appending.")
    p.add_argument("--views", default="",
                   help="Comma-separated view subset (e.g. F7,F2,BC3_aa). Default: all available.")
    p.add_argument("--paired-common-pool", action="store_true",
                   help="Intersect finite atlas/query rows across requested views.")
    p.add_argument(
        "--export-topk-neighbors", action="store_true",
        help="Add topk_neighbor_cds_ids (semicolon-separated) to --per-query-output "
             "for MoE win/harm case studies. Increases per-query TSV size.",
    )
    p.add_argument(
        "--exclude-same-genus", action="store_true",
        help="Post-mask atlas neighbors from the same genus as the query "
             "(mirror DIAMOND-dev leave_genus). Off by default.",
    )
    args = p.parse_args(argv)

    if args.skip_single_views and not args.fuse_views.strip():
        LOG.error("--skip-single-views requires --fuse-views")
        return 1

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if not args.identity:
        args.identity = ["easy", "medium"]
    ks = sorted({int(k.strip()) for k in args.ks.split(",") if k.strip()})
    if not ks:
        LOG.error("no valid --ks values")
        return 1
    if any(k <= 0 for k in ks):
        LOG.error("--ks must be positive integers")
        return 1

    split_col = SPLIT_COLUMNS[args.split_policy]
    meta_col, skip_labels = LABEL_FIELD_CONFIG[args.label_field]
    rows = load_rows(args.metadata)
    family_map = load_family_label_map(args.family_labels)
    cds_to_row = {r["cds_id"]: i for i, r in enumerate(rows)}

    member_ids = load_member_ids(args.atlas_members)
    atlas_idx = [cds_to_row[cid] for cid in member_ids if cid in cds_to_row]
    if args.label_field == "broad":
        atlas_idx = [
            i for i in atlas_idx
            if rows[i].get("broad_label", "")
            and rows[i]["broad_label"] not in NON_EVAL_LABELS
        ]
    elif args.label_field in ("family", "pfam_clan"):
        atlas_idx = [
            i for i in atlas_idx
            if label_for_row(rows[i], args.label_field, family_map)
        ]
    if len(atlas_idx) != len(member_ids):
        if args.label_field == "broad":
            LOG.info(
                "atlas: %d members in file, %d evaluable for broad_label",
                len(member_ids), len(atlas_idx),
            )
        else:
            LOG.warning(
                "atlas: %d members in list, %d found in metadata",
                len(member_ids), len(atlas_idx),
            )

    f2 = np.load(args.f2)
    vectors = np.load(args.vectors)
    if f2.shape[0] != len(rows):
        LOG.error("F2 rows %d != metadata %d", f2.shape[0], len(rows))
        return 1

    requested_views = None
    if args.views.strip() or args.fuse_views.strip():
        requested_views = {
            v.strip()
            for spec in (args.views, args.fuse_views)
            for v in spec.split(",")
            if v.strip()
        }
    moe = MoEFeatures.load(
        args.features_dir, n_rows=len(rows), requested_views=requested_views,
    )
    if moe.f2.shape != f2.shape:
        LOG.error("--f2 path shape %s != features-dir F2 %s", f2.shape, moe.f2.shape)
        return 1
    moe.f2 = f2  # prefer explicit --f2 path

    moe_views = moe.available_moe_views()
    LOG.info("MoE views available: %s", ", ".join(sorted(moe_views)) or "(none)")
    if args.moe_only:
        feature_views = {v: "moe" for v in sorted(moe_views)}
    elif moe_views:
        feature_views = {**{v: "moe" for v in moe_views}, **BASELINE_VIEWS}
    else:
        LOG.warning("no MoE views — eval will use F2 + baselines only")
        feature_views = {"F2": "moe", **BASELINE_VIEWS}

    if args.views.strip():
        subset = {v.strip() for v in args.views.split(",") if v.strip()}
        available_before = dict(feature_views)
        feature_views = {k: v for k, v in feature_views.items() if k in subset}
        missing = sorted(subset - set(feature_views))
        if missing:
            LOG.error(
                "requested --views unavailable: %s (available: %s)",
                ", ".join(missing),
                ", ".join(sorted(available_before)) or "(none)",
            )
            return 1
        if not feature_views:
            LOG.error("no views match --views %r (available: %s)",
                      args.views, ", ".join(sorted(available_before)))
            return 1
        LOG.info("view subset: %s", ", ".join(sorted(feature_views)))

    # Explicit --query-ids-file defines the query population (eligible + labeled),
    # ignoring split_policy — needed for Phase 2 DIAMOND-gap arms where gap CDS
    # are not the Phase 0 split_leave_genus "query" set.
    allowed_q: set[str] | None = None
    if args.query_ids_file is not None:
        if not args.query_ids_file.is_file():
            LOG.error("--query-ids-file missing: %s", args.query_ids_file)
            return 1
        allowed_q = load_query_id_set(args.query_ids_file)
        LOG.info(
            "query-ids-file %s: %d ids (split filter disabled)",
            args.query_ids_file, len(allowed_q),
        )

    query_idx: list[int] = []
    for i, row in enumerate(rows):
        if row.get("eligible") != "True":
            continue
        if allowed_q is not None:
            if row["cds_id"] not in allowed_q:
                continue
        elif row.get(split_col) != args.query_split:
            continue
        if not np.isfinite(f2[i]).all():
            continue
        lbl = label_for_row(row, args.label_field, family_map)
        if not lbl:
            continue
        if lbl in skip_labels:
            continue
        query_idx.append(i)
    if allowed_q is not None:
        LOG.info("query-ids-file matched %d eligible labeled queries", len(query_idx))

    if not atlas_idx or not query_idx:
        LOG.error("empty atlas (%d) or queries (%d)", len(atlas_idx), len(query_idx))
        return 1

    if args.paired_common_pool:
        matrices = [
            build_feature_matrix(view, moe, vectors) for view in feature_views
        ]
        atlas_idx, query_idx = intersect_indices(matrices, atlas_idx, query_idx)
        if not atlas_idx or not query_idx:
            LOG.error("empty paired common atlas/query pool")
            return 1
        LOG.info(
            "paired common pool across %d views: atlas=%d queries=%d",
            len(feature_views), len(atlas_idx), len(query_idx),
        )
    if args.label_field in ("family", "pfam_clan"):
        support_counts: dict[str, int] = {}
        for i in atlas_idx:
            label = label_for_row(rows[i], args.label_field, family_map)
            support_counts[label] = support_counts.get(label, 0) + 1
        supported_labels = {
            label for label, count in support_counts.items()
            if label and count >= args.min_family_atlas
        }
        query_idx = [
            i for i in query_idx
            if label_for_row(rows[i], args.label_field, family_map) in supported_labels
        ]
        if not atlas_idx or not query_idx:
            LOG.error("empty family-supported paired atlas/query pool")
            return 1

    atlas_rows = [rows[i] for i in atlas_idx]
    atlas_cds_ids = [r["cds_id"] for r in atlas_rows]
    atlas_labels = [label_for_row(r, args.label_field, family_map) for r in atlas_rows]

    LOG.info("atlas=%d queries=%d topk=%d label=%s identities=%s",
             len(atlas_idx), len(query_idx), args.topk,
             args.label_field, args.identity)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    out_cols = [
        "feature_view", "method", "baseline_name", "identity_setting",
        "atlas_id", "split_policy", "query_split", "topk",
        "label_field", "preprocessing", "metric_name", "value",
        "n_queries", "n_scored",
        "atlas_set_sha256", "panel_fingerprint_sha256",
        "computed_utc", "code_commit",
    ]
    write_mode = "w" if args.fresh else "a"
    write_header = args.fresh or not args.output.exists() or args.output.stat().st_size == 0
    now = utc_now()
    commit = git_head_sha(_HERE.parents[1]) or ""
    panel_fingerprint = hashlib.sha256(args.metadata.read_bytes()).hexdigest()
    paired_atlas_path = (
        args.per_query_output.with_name(
            args.per_query_output.stem + "_atlas_ids.tsv"
        )
        if args.per_query_output is not None and args.paired_common_pool else None
    )
    allowed = available_views(moe, include_baselines=not args.moe_only)
    n_rows_written = 0
    per_query_rows: list[dict[str, str]] = []
    if write_mode == "a" and args.output.exists():
        with open(args.output) as existing:
            existing_fields = existing.readline().rstrip("\n").split("\t")
        if existing_fields != out_cols:
            LOG.error(
                "existing metrics schema differs; rerun with --fresh: %s",
                args.output,
            )
            return 1

    with open(args.output, write_mode, newline="") as fout:
        w = csv.DictWriter(fout, fieldnames=out_cols, delimiter="\t")
        if write_header:
            w.writeheader()

        if not args.skip_single_views:
            for view in feature_views:
                LOG.info("view %s", view)
                feats = build_feature_matrix(view, moe, vectors)
                preprocessing = preprocessing_for_view(view)
                # MoE + geometry/ablation extras need finite-row filtering;
                # composition baselines are dense. Do not key off static MOE_VIEWS
                # alone — F7_pca* / F7_no_* live in MoEFeatures.extra.
                if view not in BASELINE_VIEWS:
                    view_atlas_idx = (
                        atlas_idx if args.paired_common_pool
                        else finite_indices(feats, atlas_idx)
                    )
                    view_query_idx = (
                        query_idx if args.paired_common_pool
                        else finite_indices(feats, query_idx)
                    )
                    view_atlas_rows = [rows[i] for i in view_atlas_idx]
                    view_atlas_cds = [r["cds_id"] for r in view_atlas_rows]
                    view_atlas_labels = [
                        label_for_row(r, args.label_field, family_map) for r in view_atlas_rows
                    ]
                else:
                    view_atlas_idx = atlas_idx
                    view_query_idx = query_idx
                    view_atlas_rows = atlas_rows
                    view_atlas_cds = atlas_cds_ids
                    view_atlas_labels = atlas_labels

                if not view_atlas_idx or not view_query_idx:
                    LOG.warning("  skip %s: empty atlas (%d) or queries (%d)",
                                view, len(view_atlas_idx), len(view_query_idx))
                    continue
                atlas_set_sha256 = _id_set_sha256(view_atlas_cds)

                for identity in args.identity:
                    if identity not in CLUSTER_COL:
                        LOG.error("unknown identity %s", identity)
                        return 1
                    stats, per_q = evaluate_view(
                        feats, rows, view_atlas_idx, view_query_idx,
                        view_atlas_rows, view_atlas_cds, view_atlas_labels,
                        args.label_field, family_map, args.label_field,
                        identity, ks, args.query_chunk, preprocessing,
                        export_topk_neighbors=args.export_topk_neighbors,
                        exclude_same_genus=args.exclude_same_genus,
                    )
                    for r in per_q:
                        r.update({
                            "feature_view": view,
                            "method": feature_views[view],
                            "split_policy": args.split_policy,
                            "preprocessing": preprocessing,
                            "atlas_set_sha256": atlas_set_sha256,
                            "atlas_ids_path": (
                                str(paired_atlas_path) if paired_atlas_path else ""
                            ),
                            "panel_fingerprint_sha256": panel_fingerprint,
                            "computed_utc": now,
                            "code_commit": commit,
                        })
                        if args.regime:
                            r["regime"] = args.regime
                    per_query_rows.extend(per_q)
                    method = feature_views[view]
                    baseline = view if method == "baseline" else ""
                    metric_names = (
                        [f"retrieval_at_{k}_{args.label_field}" for k in ks]
                        + [f"cross_{args.label_field}_at_{k}" for k in ks]
                        + [f"precision_at_{k}_{args.label_field}" for k in ks]
                        + [
                            f"ndcg_at_{max(ks)}_{args.label_field}",
                            "n_ndcg_scored",
                            f"mrr_at_{max(ks)}_{args.label_field}",
                            f"mrr_global_{args.label_field}",
                            f"mean_rank_{args.label_field}",
                            "n_zero_neighbors",
                            f"n_1_to_{max(ks) - 1}_neighbors",
                            f"n_at_least_{max(ks)}_neighbors",
                        ]
                    )
                    for metric_name in metric_names:
                        w.writerow({
                            "feature_view": view if method == "moe" else "",
                            "method": method,
                            "baseline_name": baseline if method == "baseline" else "",
                            "identity_setting": identity,
                            "atlas_id": args.atlas_id,
                            "split_policy": args.split_policy,
                            "query_split": args.query_split,
                            "topk": max(ks),
                            "label_field": args.label_field,
                            "preprocessing": preprocessing,
                            "metric_name": metric_name,
                            "value": f"{stats[metric_name]:.6f}",
                            "n_queries": stats["n_queries"],
                            "n_scored": stats["n_scored"],
                            "atlas_set_sha256": atlas_set_sha256,
                            "panel_fingerprint_sha256": panel_fingerprint,
                            "computed_utc": now,
                            "code_commit": commit,
                        })
                        n_rows_written += 1
                    LOG.info(
                        "  %s %s: %s@%s=%.4f n=%d",
                        view, identity, args.label_field, max(ks),
                        stats[f"retrieval_at_{max(ks)}_{args.label_field}"],
                        stats["n_scored"],
                    )

        if args.fuse_views.strip():
            fuse_names = [v.strip() for v in args.fuse_views.split(",") if v.strip()]
            missing_fuse = [v for v in fuse_names if v not in allowed]
            if missing_fuse:
                LOG.warning(
                    "skip fused view %s — unavailable: %s (available: %s)",
                    ",".join(fuse_names),
                    ",".join(missing_fuse),
                    ", ".join(sorted(allowed)),
                )
            else:
                fuse_label = "HYBRID_" + "_".join(fuse_names)
                LOG.info("fused view %s from %s", fuse_label, fuse_names)
                sim_all, fuse_atlas_idx, fuse_query_idx = fused_similarity_matrix(
                    fuse_names, moe, vectors, atlas_idx, query_idx,
                )
                if sim_all.size == 0:
                    LOG.warning("skip fused view: empty atlas or queries after intersection")
                else:
                    fuse_atlas_rows = [rows[i] for i in fuse_atlas_idx]
                    fuse_atlas_cds = [r["cds_id"] for r in fuse_atlas_rows]
                    fuse_atlas_labels = [
                        label_for_row(r, args.label_field, family_map) for r in fuse_atlas_rows
                    ]
                    fuse_atlas_sha256 = _id_set_sha256(fuse_atlas_cds)
                    max_k = max(ks)
                    for identity in args.identity:
                        hits = {k: 0 for k in ks}
                        cross_hits = {k: 0 for k in ks}
                        n_scored = 0
                        rr_sum = 0.0
                        rank_sum = 0.0
                        rank_count = 0
                        for qi, q_row_idx in enumerate(fuse_query_idx):
                            q_row = rows[q_row_idx]
                            q_label = label_for_row(q_row, args.label_field, family_map)
                            if not q_label:
                                continue
                            excluded = atlas_exclusion_mask(
                                identity, q_row, fuse_atlas_rows, fuse_atlas_cds,
                                exclude_same_genus=args.exclude_same_genus,
                            )
                            same, cross, nn = retrieval_at_k(
                                sim_all[qi], excluded, fuse_atlas_labels,
                                q_label, max_k,
                            )
                            if nn == 0:
                                continue
                            n_scored += 1
                            for k in ks:
                                s, c, _ = retrieval_at_k(
                                    sim_all[qi], excluded, fuse_atlas_labels, q_label, k,
                                )
                                if s:
                                    hits[k] += 1
                                if c:
                                    cross_hits[k] += 1
                            rank, _ = first_hit_rank(
                                sim_all[qi], excluded, fuse_atlas_labels, q_label,
                            )
                            if rank is not None:
                                rr_sum += 1.0 / rank
                                rank_sum += float(rank)
                                rank_count += 1
                            per_q_row = {
                                "query_cds_id": q_row["cds_id"],
                                "identity_setting": identity,
                                "label_field": args.label_field,
                                "query_label": q_label,
                                "rank_first_hit": "" if rank is None else str(rank),
                                "feature_view": fuse_label,
                                "method": "hybrid",
                                "split_policy": args.split_policy,
                                "preprocessing": "standardize",
                                "scored": "1",
                                "atlas_set_sha256": fuse_atlas_sha256,
                                "atlas_ids_path": "",
                                "panel_fingerprint_sha256": panel_fingerprint,
                                "computed_utc": now,
                                "code_commit": commit,
                            }
                            for k in ks:
                                s, _, _ = retrieval_at_k(
                                    sim_all[qi], excluded, fuse_atlas_labels, q_label, k,
                                )
                                per_q_row[f"hit_at_{k}"] = "1" if s else "0"
                            per_query_rows.append(per_q_row)
                        ret_key = f"retrieval_at_{max(ks)}_{args.label_field}"
                        cross_key = f"cross_{args.label_field}_at_{max(ks)}"
                        stats = {
                            "n_queries": len(fuse_query_idx),
                            "n_scored": n_scored,
                            ret_key: hits[max(ks)] / n_scored if n_scored else float("nan"),
                            cross_key: cross_hits[max(ks)] / n_scored if n_scored else float("nan"),
                            f"mrr_at_{max(ks)}_{args.label_field}": rr_sum / n_scored if n_scored else float("nan"),
                            f"mean_rank_{args.label_field}": rank_sum / rank_count if rank_count else float("nan"),
                        }
                        for k in ks:
                            stats[f"retrieval_at_{k}_{args.label_field}"] = (
                                hits[k] / n_scored if n_scored else float("nan")
                            )
                            stats[f"cross_{args.label_field}_at_{k}"] = (
                                cross_hits[k] / n_scored if n_scored else float("nan")
                            )
                        for metric_name in (
                            *[f"retrieval_at_{k}_{args.label_field}" for k in ks],
                            *[f"cross_{args.label_field}_at_{k}" for k in ks],
                            f"mrr_at_{max(ks)}_{args.label_field}",
                            f"mean_rank_{args.label_field}",
                        ):
                            w.writerow({
                                "feature_view": fuse_label,
                                "method": "hybrid",
                                "baseline_name": args.fuse_views,
                                "identity_setting": identity,
                                "atlas_id": args.atlas_id,
                                "split_policy": args.split_policy,
                                "query_split": args.query_split,
                                "topk": max(ks),
                                "label_field": args.label_field,
                                "preprocessing": "standardize",
                                "metric_name": metric_name,
                                "value": f"{stats[metric_name]:.6f}",
                                "n_queries": stats["n_queries"],
                                "n_scored": stats["n_scored"],
                                "atlas_set_sha256": fuse_atlas_sha256,
                                "panel_fingerprint_sha256": panel_fingerprint,
                                "computed_utc": now,
                                "code_commit": commit,
                            })
                            n_rows_written += 1
                        LOG.info(
                            "  %s %s: %s@%d=%.4f n=%d",
                            fuse_label, identity, args.label_field, max_k,
                            stats[ret_key], stats["n_scored"],
                        )

    if n_rows_written == 0:
        LOG.error("no metrics written (check --fuse-views / filters)")
        return 1

    if args.per_query_output is not None and per_query_rows:
        args.per_query_output.parent.mkdir(parents=True, exist_ok=True)
        write_mode = "w" if args.fresh or not args.per_query_output.exists() else "a"
        if write_mode == "a":
            with open(args.per_query_output) as rf:
                fields = rf.readline().strip().split("\t")
            expected_fields = sorted({k for r in per_query_rows for k in r.keys()})
            if fields != expected_fields:
                LOG.error(
                    "existing per-query schema differs; rerun with --fresh: %s",
                    args.per_query_output,
                )
                return 1
        else:
            fields = sorted({k for r in per_query_rows for k in r.keys()})
        with open(args.per_query_output, write_mode, newline="") as f:
            dw = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
            if write_mode == "w":
                dw.writeheader()
            dw.writerows(per_query_rows)
        LOG.info("wrote per-query diagnostics: %s", args.per_query_output)
        if paired_atlas_path is not None:
            paired_atlas_path.parent.mkdir(parents=True, exist_ok=True)
            with open(paired_atlas_path, "w") as f:
                f.write("cds_id\n")
                f.writelines(f"{cid}\n" for cid in atlas_cds_ids)
            LOG.info("wrote paired atlas IDs: %s", paired_atlas_path)

    LOG.info("wrote %s", args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
