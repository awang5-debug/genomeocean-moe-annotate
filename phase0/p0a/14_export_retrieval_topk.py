#!/usr/bin/env python3
"""Export per-query top-k atlas neighbors for qualitative review.

Writes a long-format TSV: one row per (query, rank) with neighbor id, similarity,
and neighbor labels. Supports single views and fused views (``fuse:F2,BC3_aa``).
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import logging
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.broad_rules import NON_EVAL_LABELS  # noqa: E402
from lib.moe_feature_store import MoEFeatures  # noqa: E402
from lib.provenance import git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("export_topk")


def _load_retrieval():
    path = _HERE / "08_retrieval.py"
    spec = importlib.util.spec_from_file_location("retrieval_eval", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _build_similarity(
    rev,
    feature_view: str,
    moe: MoEFeatures,
    vectors: np.lib.npyio.NpzFile,
    atlas_idx: list[int],
    query_idx: list[int],
) -> tuple[np.ndarray, list[int], list[int]]:
    if feature_view.startswith("fuse:"):
        names = [v.strip() for v in feature_view[5:].split(",") if v.strip()]
        allowed = rev.available_views(moe, include_baselines=True)
        for v in names:
            if v not in allowed:
                raise ValueError(f"unavailable fuse view {v!r}")
        sim, atlas_idx, query_idx = rev.fused_similarity_matrix(
            names, moe, vectors, atlas_idx, query_idx,
        )
        if sim.size == 0:
            raise ValueError("empty fused similarity matrix")
        return sim, atlas_idx, query_idx

    allowed = rev.available_views(moe, include_baselines=True)
    if feature_view not in allowed:
        raise ValueError(f"unavailable view {feature_view!r}")
    feats = rev.build_feature_matrix(feature_view, moe, vectors)
    if feature_view in rev.MOE_VIEWS:
        atlas_idx = rev.finite_indices(feats, atlas_idx)
        query_idx = rev.finite_indices(feats, query_idx)
    if not atlas_idx or not query_idx:
        raise ValueError("empty atlas or queries after finite filter")
    a_mat = feats[atlas_idx]
    q_mat = feats[query_idx]
    a_std, q_std = rev.standardize_fit_transform(a_mat, q_mat)
    sim = rev.l2_normalize(q_std) @ rev.l2_normalize(a_std).T
    return sim, atlas_idx, query_idx


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--vectors", type=Path, default=Path("phase0/cds/cds_vectors.npz"))
    p.add_argument("--f2", type=Path, default=Path("phase0/features/F2.npy"))
    p.add_argument("--features-dir", type=Path, default=Path("phase0/features"))
    p.add_argument("--atlas-members", type=Path,
                   default=Path("phase0/atlas/atlas_A1_members.tsv"))
    p.add_argument("--feature-view", default="F2")
    p.add_argument("--split-policy", choices=("random", "leave_genome", "leave_genus"),
                   default="random")
    p.add_argument("--query-split", default="query")
    p.add_argument("--identity", default="medium")
    p.add_argument("--topk", type=int, default=10)
    p.add_argument("--max-queries", type=int, default=0,
                   help="Cap queries exported (0 = all).")
    p.add_argument("--output", type=Path,
                   default=Path("phase0/retrieval/retrieval_topk.tsv"))
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    rev = _load_retrieval()

    if not args.atlas_members.is_file():
        LOG.error("missing %s", args.atlas_members)
        return 1

    split_col = rev.SPLIT_COLUMNS[args.split_policy]
    rows = rev.load_rows(args.metadata)
    cds_to_row = {r["cds_id"]: i for i, r in enumerate(rows)}

    member_ids = rev.load_member_ids(args.atlas_members)
    atlas_idx = [cds_to_row[cid] for cid in member_ids if cid in cds_to_row]
    atlas_idx = [
        i for i in atlas_idx
        if rows[i].get("broad_label", "")
        and rows[i]["broad_label"] not in NON_EVAL_LABELS
    ]

    f2 = np.load(args.f2)
    vectors = np.load(args.vectors)
    moe = MoEFeatures.load(args.features_dir, n_rows=len(rows))
    moe.f2 = f2

    query_idx: list[int] = []
    for i, row in enumerate(rows):
        if row.get("eligible") != "True":
            continue
        if row.get(split_col) != args.query_split:
            continue
        if not np.isfinite(f2[i]).all():
            continue
        query_idx.append(i)

    if not atlas_idx or not query_idx:
        LOG.error("empty atlas (%d) or queries (%d)", len(atlas_idx), len(query_idx))
        return 1

    if args.max_queries > 0:
        query_idx = sorted(query_idx, key=lambda i: rows[i]["cds_id"])[: args.max_queries]

    try:
        sim_all, atlas_idx, query_idx = _build_similarity(
            rev, args.feature_view, moe, vectors, atlas_idx, query_idx,
        )
    except ValueError as exc:
        LOG.error("%s", exc)
        return 1

    atlas_rows = [rows[i] for i in atlas_idx]
    atlas_cds = [r["cds_id"] for r in atlas_rows]
    atlas_broad = [r.get("broad_label", "") for r in atlas_rows]
    atlas_genus = [r.get("genus", "") for r in atlas_rows]

    label = args.feature_view
    if label.startswith("fuse:"):
        names = [v.strip() for v in label[5:].split(",") if v.strip()]
        label = "HYBRID_" + "_".join(names)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    cols = [
        "query_cds_id", "rank", "similarity", "neighbor_cds_id",
        "neighbor_broad_label", "neighbor_genus",
        "feature_view", "identity_setting", "split_policy", "topk",
        "computed_utc", "code_commit",
    ]
    now = utc_now()
    commit = git_head_sha(_HERE.parents[1]) or ""
    n_rows = 0

    with open(args.output, "w", newline="") as fout:
        w = csv.DictWriter(fout, fieldnames=cols, delimiter="\t")
        w.writeheader()
        for qi, q_row_idx in enumerate(query_idx):
            q_row = rows[q_row_idx]
            excluded = rev.atlas_exclusion_mask(
                args.identity, q_row, atlas_rows, atlas_cds,
            )
            sim = sim_all[qi].copy()
            sim[excluded] = -np.inf
            top_idx, nn = rev.topk_neighbor_indices(sim, excluded, args.topk)
            if nn == 0:
                continue
            for rank, j in enumerate(top_idx, start=1):
                w.writerow({
                    "query_cds_id": q_row["cds_id"],
                    "rank": rank,
                    "similarity": f"{float(sim[j]):.6f}",
                    "neighbor_cds_id": atlas_cds[j],
                    "neighbor_broad_label": atlas_broad[j],
                    "neighbor_genus": atlas_genus[j],
                    "feature_view": label,
                    "identity_setting": args.identity,
                    "split_policy": args.split_policy,
                    "topk": args.topk,
                    "computed_utc": now,
                    "code_commit": commit,
                })
                n_rows += 1

    if n_rows == 0:
        LOG.error("no neighbor rows written")
        return 1

    LOG.info("wrote %s (%d rows, %d queries)", args.output, n_rows, len(query_idx))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
