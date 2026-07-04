#!/usr/bin/env python3
"""Per-category broad@10 for single views and fused hybrids (medium identity).

Identifies broad_label categories where MoE or hybrid fusion beats BC3_aa alone.
This is the key test for the MoE-upcycling hypothesis: overall averages may hide
category-specific wins.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import logging
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.broad_rules import NON_EVAL_LABELS  # noqa: E402
from lib.provenance import git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("per_cat_hybrid")
TOP_K_CATEGORIES = 8
MIN_QUERIES = 50

SINGLE_VIEWS = ("F1", "F2", "BC2_codon", "BC3_aa", "BC4_tetra")
HYBRID_VIEWS = (
    ("fuse:F2,BC3_aa", "F2,BC3_aa"),
    ("fuse:F2,BC2_codon", "F2,BC2_codon"),
)


def _load_retrieval():
    path = _HERE / "08_retrieval.py"
    spec = importlib.util.spec_from_file_location("retrieval_eval", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def eval_category(
    rev,
    sim_all: np.ndarray,
    query_idx: list[int],
    rows: list[dict[str, str]],
    atlas_rows: list[dict[str, str]],
    atlas_cds: list[str],
    atlas_labels: list[str],
    top_cats: list[str],
    topk: int,
) -> dict[str, tuple[int, int, int]]:
    """Return {category: (hits, scored, total_queries)}."""
    hits: dict[str, int] = defaultdict(int)
    scored: dict[str, int] = defaultdict(int)
    total: dict[str, int] = defaultdict(int)

    for qi, q_row_idx in enumerate(query_idx):
        q_row = rows[q_row_idx]
        cat = q_row.get("broad_label", "")
        if cat not in top_cats:
            continue
        total[cat] += 1
        excluded = rev.atlas_exclusion_mask("medium", q_row, atlas_rows, atlas_cds)
        same, _, nn = rev.retrieval_at_k(
            sim_all[qi], excluded, atlas_labels, cat, topk,
        )
        if nn == 0:
            continue
        scored[cat] += 1
        if same:
            hits[cat] += 1
    return {c: (hits[c], scored[c], total[c]) for c in top_cats}


def build_single_sim(rev, view, f1, f2, vectors, atlas_idx, query_idx):
    feats = rev.build_feature_matrix(view, f1, f2, vectors)
    if view in rev.MOE_VIEWS:
        atlas_idx = rev.finite_indices(feats, atlas_idx)
        query_idx = rev.finite_indices(feats, query_idx)
    if not atlas_idx or not query_idx:
        return None, atlas_idx, query_idx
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
    p.add_argument("--f1", type=Path, default=Path("phase0/features/F1.npy"))
    p.add_argument("--atlas-members", type=Path,
                   default=Path("phase0/atlas/atlas_A1_members.tsv"))
    p.add_argument("--topk", type=int, default=10)
    p.add_argument("--top-categories", type=int, default=TOP_K_CATEGORIES)
    p.add_argument("--min-queries", type=int, default=MIN_QUERIES)
    p.add_argument("--output", type=Path,
                   default=Path("phase0/retrieval/broad_per_category_hybrid.tsv"))
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    rev = _load_retrieval()

    for path, label in (
        (args.metadata, "metadata"),
        (args.vectors, "vectors"),
        (args.f2, "F2"),
        (args.atlas_members, "atlas members"),
    ):
        if not path.is_file():
            LOG.error("missing %s: %s", label, path)
            return 1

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
    f1 = np.load(args.f1) if args.f1.is_file() else None
    if f2.shape[0] != len(rows):
        LOG.error("F2 rows %d != metadata %d", f2.shape[0], len(rows))
        return 1
    if f1 is not None and f1.shape[0] != len(rows):
        LOG.error("F1 rows %d != metadata %d", f1.shape[0], len(rows))
        return 1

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
    LOG.info("%d queries, %d atlas, %d categories", len(query_idx), len(atlas_idx), len(top_cats))

    if not top_cats:
        LOG.error("no categories with >= %d queries", args.min_queries)
        return 1

    views: list[tuple[str, str]] = []
    for v in SINGLE_VIEWS:
        if v == "F1" and f1 is None:
            continue
        views.append((v, v))
    views.extend(HYBRID_VIEWS)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    out_cols = [
        "broad_label", "feature_view", "method", "identity_setting", "topk",
        "n_queries", "n_scored", "retrieval_at_k", "computed_utc", "code_commit",
    ]
    now = utc_now()
    commit = git_head_sha(_HERE.parents[1]) or ""

    with open(args.output, "w", newline="") as fout:
        w = csv.DictWriter(fout, fieldnames=out_cols, delimiter="\t")
        w.writeheader()

        for view_arg, view_label in views:
            if view_arg.startswith("fuse:"):
                names = [v.strip() for v in view_arg[5:].split(",") if v.strip()]
                sim, a_idx, q_idx = rev.fused_similarity_matrix(
                    names, f1, f2, vectors, atlas_idx, query_idx,
                )
                method = "hybrid"
            else:
                sim, a_idx, q_idx = build_single_sim(
                    rev, view_arg, f1, f2, vectors, list(atlas_idx), list(query_idx),
                )
                method = "moe" if view_arg in rev.MOE_VIEWS else "baseline"
            if sim is None or sim.size == 0 or not a_idx or not q_idx:
                LOG.warning("skip %s: empty sim", view_label)
                continue

            a_rows = [rows[i] for i in a_idx]
            a_cds = [r["cds_id"] for r in a_rows]
            a_labels = [r["broad_label"] for r in a_rows]
            stats = eval_category(
                rev, sim, q_idx, rows, a_rows, a_cds, a_labels, top_cats, args.topk,
            )
            for cat in top_cats:
                h, s, t = stats.get(cat, (0, 0, 0))
                val = h / s if s else float("nan")
                w.writerow({
                    "broad_label": cat,
                    "feature_view": view_label,
                    "method": method,
                    "identity_setting": "medium",
                    "topk": args.topk,
                    "n_queries": t,
                    "n_scored": s,
                    "retrieval_at_k": f"{val:.6f}",
                    "computed_utc": now,
                    "code_commit": commit,
                })
                LOG.info("  %s %s: %.4f (n=%d)", view_label, cat, val, s)

    LOG.info("wrote %s", args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
