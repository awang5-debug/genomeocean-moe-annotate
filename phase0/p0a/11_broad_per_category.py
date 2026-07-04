#!/usr/bin/env python3
"""Per-category broad-function retrieval@k (medium identity, random split).

Breaks down same-broad@10 for the largest evaluable broad_label categories
so presentation slides can show where MoE F1/F2 wins or loses vs baselines.
"""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.broad_rules import NON_EVAL_LABELS  # noqa: E402
from lib.moe_feature_store import MoEFeatures  # noqa: E402
from lib.provenance import git_head_sha, utc_now  # noqa: E402

# Reuse retrieval helpers from 08_retrieval.py (same module path).
LOG = logging.getLogger("broad_per_category")

VIEWS_BASELINE = ("BC2_codon", "BC3_aa", "BC4_tetra")
VIEWS_MOE = ("F1", "F2")
TOP_K_CATEGORIES = 8
MIN_QUERIES = 50


def _import_retrieval():
    import importlib.util
    path = _HERE / "08_retrieval.py"
    spec = importlib.util.spec_from_file_location("retrieval_eval", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--vectors", type=Path, default=Path("phase0/cds/cds_vectors.npz"))
    p.add_argument("--f2", type=Path, default=Path("phase0/features/F2.npy"))
    p.add_argument("--features-dir", type=Path, default=Path("phase0/features"))
    p.add_argument("--atlas-members", type=Path,
                   default=Path("phase0/atlas/atlas_A1_members.tsv"))
    p.add_argument("--topk", type=int, default=10)
    p.add_argument("--top-categories", type=int, default=TOP_K_CATEGORIES)
    p.add_argument("--min-queries", type=int, default=MIN_QUERIES)
    p.add_argument("--output", type=Path,
                   default=Path("phase0/retrieval/broad_per_category.tsv"))
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    rev = _import_retrieval()

    rows = rev.load_rows(args.metadata)
    cds_to_row = {r["cds_id"]: i for i, r in enumerate(rows)}
    member_ids = rev.load_member_ids(args.atlas_members)
    atlas_idx = [
        cds_to_row[cid] for cid in member_ids if cid in cds_to_row
    ]
    atlas_idx = [
        i for i in atlas_idx
        if rows[i].get("broad_label", "")
        and rows[i]["broad_label"] not in NON_EVAL_LABELS
    ]

    f2 = np.load(args.f2)
    vectors = np.load(args.vectors)
    moe = MoEFeatures.load(args.features_dir, n_rows=len(rows))
    moe.f2 = f2
    moe_available = sorted(moe.available_moe_views())
    views: tuple[str, ...] = tuple(moe_available) + VIEWS_BASELINE if moe_available else ("F2",) + VIEWS_BASELINE

    query_idx: list[int] = []
    for i, row in enumerate(rows):
        if row.get("eligible") != "True":
            continue
        if row.get("split_random") != "query":
            continue
        if not np.isfinite(f2[i]).all():
            continue
        lbl = row.get("broad_label", "")
        if not lbl or lbl in NON_EVAL_LABELS:
            continue
        query_idx.append(i)

    cat_counts = Counter(rows[i]["broad_label"] for i in query_idx)
    top_cats = [
        c for c, n in cat_counts.most_common(args.top_categories)
        if n >= args.min_queries
    ]
    LOG.info("%d queries, %d atlas, reporting %d categories",
             len(query_idx), len(atlas_idx), len(top_cats))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    out_cols = [
        "broad_label", "feature_view", "identity_setting", "topk",
        "n_queries", "n_scored", "retrieval_at_k", "computed_utc", "code_commit",
    ]
    now = utc_now()
    commit = git_head_sha(_HERE.parents[1]) or ""

    with open(args.output, "w", newline="") as fout:
        w = csv.DictWriter(fout, fieldnames=out_cols, delimiter="\t")
        w.writeheader()

        for view in views:
            feats = rev.build_feature_matrix(view, moe, vectors)
            if view in rev.MOE_VIEWS:
                v_atlas = rev.finite_indices(feats, atlas_idx)
                v_query = rev.finite_indices(feats, query_idx)
            else:
                v_atlas = atlas_idx
                v_query = query_idx
            if not v_atlas or not v_query:
                LOG.warning("skip %s: empty atlas or queries", view)
                continue
            a_mat = feats[v_atlas]
            q_mat = feats[v_query]
            v_atlas_rows = [rows[i] for i in v_atlas]
            v_atlas_cds = [r["cds_id"] for r in v_atlas_rows]
            v_atlas_labels = [r["broad_label"] for r in v_atlas_rows]
            a_std, q_std = rev.standardize_fit_transform(a_mat, q_mat)
            a_norm = rev.l2_normalize(a_std)
            q_norm = rev.l2_normalize(q_std)
            sim_all = q_norm @ a_norm.T

            per_cat_hits: dict[str, int] = defaultdict(int)
            per_cat_scored: dict[str, int] = defaultdict(int)
            per_cat_total: dict[str, int] = defaultdict(int)

            for qi, q_row_idx in enumerate(v_query):
                q_row = rows[q_row_idx]
                cat = q_row["broad_label"]
                if cat not in top_cats:
                    continue
                per_cat_total[cat] += 1
                excluded = rev.atlas_exclusion_mask(
                    "medium", q_row, v_atlas_rows, v_atlas_cds,
                )
                same, _, nn = rev.retrieval_at_k(
                    sim_all[qi], excluded, v_atlas_labels, cat, args.topk,
                )
                if nn == 0:
                    continue
                per_cat_scored[cat] += 1
                if same:
                    per_cat_hits[cat] += 1

            for cat in top_cats:
                n_q = per_cat_total.get(cat, 0)
                n_s = per_cat_scored.get(cat, 0)
                val = per_cat_hits[cat] / n_s if n_s else float("nan")
                w.writerow({
                    "broad_label": cat,
                    "feature_view": view,
                    "identity_setting": "medium",
                    "topk": args.topk,
                    "n_queries": n_q,
                    "n_scored": n_s,
                    "retrieval_at_k": f"{val:.6f}",
                    "computed_utc": now,
                    "code_commit": commit,
                })
                LOG.info("  %s %s: %.4f (n=%d)", view, cat, val, n_s)

    LOG.info("wrote %s", args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
