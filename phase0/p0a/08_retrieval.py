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
import logging
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.broad_rules import NON_EVAL_LABELS  # noqa: E402
from lib.moe_feature_store import MoEFeatures  # noqa: E402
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
}

ALL_VIEW_NAMES = frozenset(list(MOE_VIEWS) + list(BASELINE_VIEWS))

def load_rows(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def load_member_ids(path: Path) -> list[str]:
    return [ln.strip() for ln in path.read_text().splitlines() if ln.strip()]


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
    if name in MOE_VIEWS:
        return moe.matrix(name)
    if name == "BC2_codon":
        return np.asarray(vectors["codon_usage"], dtype=np.float32)
    if name == "BC3_aa":
        return np.asarray(vectors["aa_composition"], dtype=np.float32)
    if name == "BC4_tetra":
        return np.asarray(vectors["tetranucleotide"], dtype=np.float32)
    raise ValueError(name)


def atlas_exclusion_mask(
    identity: str,
    query_row: dict[str, str],
    atlas_rows: list[dict[str, str]],
    atlas_cds_ids: list[str],
) -> np.ndarray:
    n = len(atlas_cds_ids)
    mask = np.zeros(n, dtype=bool)
    q_cid = query_row["cds_id"]
    cluster_col = CLUSTER_COL[identity]
    q_cluster = query_row.get(cluster_col, "") if cluster_col else ""

    for j in range(n):
        if atlas_cds_ids[j] == q_cid:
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
    meta_col: str,
    score_label: str,
    identity: str,
    topk: int,
    query_chunk: int,
) -> dict[str, float | int]:
    a_mat = feats[atlas_idx]
    q_mat = feats[query_idx]
    a_std, q_std = standardize_fit_transform(a_mat, q_mat)
    a_norm = l2_normalize(a_std)
    q_norm = l2_normalize(q_std)

    hits = 0
    cross_hits = 0
    n_scored = 0
    n_queries = len(query_idx)
    ret_key = f"retrieval_at_{topk}_{score_label}"
    cross_key = f"cross_{score_label}_at_{topk}"

    for start in range(0, n_queries, query_chunk):
        end = min(start + query_chunk, n_queries)
        sim_block = q_norm[start:end] @ a_norm.T
        for bi in range(end - start):
            qi = query_idx[start + bi]
            q_row = rows[qi]
            q_label = q_row.get(meta_col, "")
            if not q_label:
                continue
            excluded = atlas_exclusion_mask(
                identity, q_row, atlas_rows, atlas_cds_ids,
            )
            same, cross, nn = retrieval_at_k(
                sim_block[bi], excluded, atlas_labels, q_label, topk,
            )
            if nn == 0:
                continue
            n_scored += 1
            if same:
                hits += 1
            if cross:
                cross_hits += 1

    return {
        "n_queries": n_queries,
        "n_scored": n_scored,
        ret_key: hits / n_scored if n_scored else float("nan"),
        cross_key: cross_hits / n_scored if n_scored else float("nan"),
    }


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
    p.add_argument("--identity", action="append", default=["easy", "medium"])
    p.add_argument("--topk", type=int, default=10)
    p.add_argument("--label-field", choices=("genus", "broad"), default="broad",
                   help="Metadata column for same-label retrieval@k "
                        "(broad uses broad_label).")
    p.add_argument("--query-chunk", type=int, default=512)
    p.add_argument("--fuse-views", default="",
                   help="Comma-separated views for hybrid retrieval "
                        "(e.g. F2,BC3_aa). Runs an extra fused eval pass.")
    p.add_argument("--skip-single-views", action="store_true",
                   help="Skip per-view eval; only run --fuse-views (must be set).")
    p.add_argument("--output", type=Path,
                   default=Path("phase0/retrieval/retrieval_metrics.tsv"))
    p.add_argument("--fresh", action="store_true",
                   help="Overwrite output instead of appending.")
    p.add_argument("--views", default="",
                   help="Comma-separated view subset (e.g. F7,F2,BC3_aa). Default: all available.")
    args = p.parse_args(argv)

    if args.skip_single_views and not args.fuse_views.strip():
        LOG.error("--skip-single-views requires --fuse-views")
        return 1

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    split_col = SPLIT_COLUMNS[args.split_policy]
    meta_col = "broad_label" if args.label_field == "broad" else "genus"
    rows = load_rows(args.metadata)
    cds_to_row = {r["cds_id"]: i for i, r in enumerate(rows)}

    member_ids = load_member_ids(args.atlas_members)
    atlas_idx = [cds_to_row[cid] for cid in member_ids if cid in cds_to_row]
    if args.label_field == "broad":
        atlas_idx = [
            i for i in atlas_idx
            if rows[i].get("broad_label", "")
            and rows[i]["broad_label"] not in NON_EVAL_LABELS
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

    moe = MoEFeatures.load(args.features_dir, n_rows=len(rows))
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
        if not feature_views:
            LOG.error("no views match --views %r (available: %s)",
                      args.views, ", ".join(sorted(available_before)))
            return 1
        LOG.info("view subset: %s", ", ".join(sorted(feature_views)))

    query_idx: list[int] = []
    for i, row in enumerate(rows):
        if row.get("eligible") != "True":
            continue
        if row.get(split_col) != args.query_split:
            continue
        if not np.isfinite(f2[i]).all():
            continue
        lbl = row.get(meta_col, "")
        if not lbl:
            continue
        if args.label_field == "broad" and lbl in NON_EVAL_LABELS:
            continue
        query_idx.append(i)

    if not atlas_idx or not query_idx:
        LOG.error("empty atlas (%d) or queries (%d)", len(atlas_idx), len(query_idx))
        return 1

    atlas_rows = [rows[i] for i in atlas_idx]
    atlas_cds_ids = [r["cds_id"] for r in atlas_rows]
    atlas_labels = [r.get(meta_col, "") for r in atlas_rows]

    LOG.info("atlas=%d queries=%d topk=%d label=%s identities=%s",
             len(atlas_idx), len(query_idx), args.topk,
             args.label_field, args.identity)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    out_cols = [
        "feature_view", "method", "baseline_name", "identity_setting",
        "atlas_id", "split_policy", "query_split", "topk",
        "label_field", "metric_name", "value", "n_queries", "n_scored",
        "computed_utc", "code_commit",
    ]
    write_mode = "w" if args.fresh else "a"
    write_header = args.fresh or not args.output.exists() or args.output.stat().st_size == 0
    now = utc_now()
    commit = git_head_sha(_HERE.parents[1]) or ""
    allowed = available_views(moe, include_baselines=not args.moe_only)
    n_rows_written = 0

    with open(args.output, write_mode, newline="") as fout:
        w = csv.DictWriter(fout, fieldnames=out_cols, delimiter="\t")
        if write_header:
            w.writeheader()

        if not args.skip_single_views:
            for view in feature_views:
                LOG.info("view %s", view)
                feats = build_feature_matrix(view, moe, vectors)
                if view in MOE_VIEWS:
                    view_atlas_idx = finite_indices(feats, atlas_idx)
                    view_query_idx = finite_indices(feats, query_idx)
                    view_atlas_rows = [rows[i] for i in view_atlas_idx]
                    view_atlas_cds = [r["cds_id"] for r in view_atlas_rows]
                    view_atlas_labels = [r.get(meta_col, "") for r in view_atlas_rows]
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

                for identity in args.identity:
                    if identity not in CLUSTER_COL:
                        LOG.error("unknown identity %s", identity)
                        return 1
                    stats = evaluate_view(
                        feats, rows, view_atlas_idx, view_query_idx,
                        view_atlas_rows, view_atlas_cds, view_atlas_labels,
                        meta_col, args.label_field,
                        identity, args.topk, args.query_chunk,
                    )
                    method = feature_views[view]
                    baseline = view if method == "baseline" else ""
                    for metric_name in (
                        f"retrieval_at_{args.topk}_{args.label_field}",
                        f"cross_{args.label_field}_at_{args.topk}",
                    ):
                        w.writerow({
                            "feature_view": view if method == "moe" else "",
                            "method": method,
                            "baseline_name": baseline if method == "baseline" else "",
                            "identity_setting": identity,
                            "atlas_id": args.atlas_id,
                            "split_policy": args.split_policy,
                            "query_split": args.query_split,
                            "topk": args.topk,
                            "label_field": args.label_field,
                            "metric_name": metric_name,
                            "value": f"{stats[metric_name]:.6f}",
                            "n_queries": stats["n_queries"],
                            "n_scored": stats["n_scored"],
                            "computed_utc": now,
                            "code_commit": commit,
                        })
                        n_rows_written += 1
                    LOG.info(
                        "  %s %s: %s@%d=%.4f n=%d",
                        view, identity, args.label_field, args.topk,
                        stats[f"retrieval_at_{args.topk}_{args.label_field}"],
                        stats["n_scored"],
                    )

        fuse_names: list[str] = []
        if args.fuse_views.strip():
            fuse_names = [v.strip() for v in args.fuse_views.split(",") if v.strip()]
            for v in fuse_names:
                if v not in allowed:
                    LOG.error(
                        "unknown or unavailable fuse view %s (available: %s)",
                        v, ", ".join(sorted(allowed)),
                    )
                    return 1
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
                fuse_atlas_labels = [r.get(meta_col, "") for r in fuse_atlas_rows]
                for identity in args.identity:
                    hits = 0
                    cross_hits = 0
                    n_scored = 0
                    for qi, q_row_idx in enumerate(fuse_query_idx):
                        q_row = rows[q_row_idx]
                        q_label = q_row.get(meta_col, "")
                        if not q_label:
                            continue
                        excluded = atlas_exclusion_mask(
                            identity, q_row, fuse_atlas_rows, fuse_atlas_cds,
                        )
                        same, cross, nn = retrieval_at_k(
                            sim_all[qi], excluded, fuse_atlas_labels,
                            q_label, args.topk,
                        )
                        if nn == 0:
                            continue
                        n_scored += 1
                        if same:
                            hits += 1
                        if cross:
                            cross_hits += 1
                    ret_key = f"retrieval_at_{args.topk}_{args.label_field}"
                    cross_key = f"cross_{args.label_field}_at_{args.topk}"
                    stats = {
                        "n_queries": len(fuse_query_idx),
                        "n_scored": n_scored,
                        ret_key: hits / n_scored if n_scored else float("nan"),
                        cross_key: cross_hits / n_scored if n_scored else float("nan"),
                    }
                    for metric_name in (ret_key, cross_key):
                        w.writerow({
                            "feature_view": fuse_label,
                            "method": "hybrid",
                            "baseline_name": args.fuse_views,
                            "identity_setting": identity,
                            "atlas_id": args.atlas_id,
                            "split_policy": args.split_policy,
                            "query_split": args.query_split,
                            "topk": args.topk,
                            "label_field": args.label_field,
                            "metric_name": metric_name,
                            "value": f"{stats[metric_name]:.6f}",
                            "n_queries": stats["n_queries"],
                            "n_scored": stats["n_scored"],
                            "computed_utc": now,
                            "code_commit": commit,
                        })
                        n_rows_written += 1
                    LOG.info(
                        "  %s %s: %s@%d=%.4f n=%d",
                        fuse_label, identity, args.label_field, args.topk,
                        stats[ret_key], stats["n_scored"],
                    )

    if n_rows_written == 0:
        LOG.error("no metrics written (check --fuse-views / filters)")
        return 1

    LOG.info("wrote %s", args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
