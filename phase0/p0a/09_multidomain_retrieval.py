#!/usr/bin/env python3
"""Multi-domain retrieval evaluation (G-PART-07 / product differentiation).

Scores query CDS with HMMER-confirmed ``multi_distinct`` architecture and ≥2
distinct Pfam accessions against the atlas. Primary metric: **Pfam component
recall@k** — fraction of true Pfam components recovered in the union of top-k
neighbor architectures.

Secondary: full component hit@k (recall=1), broad composite exact match@k.

Requires numpy. Compare MoE views vs BC3_aa on ``leave_genus|hard``.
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

from lib.multidomain_labels import (  # noqa: E402
    component_recall,
    parse_component_labels,
)
from lib.moe_feature_store import MoEFeatures  # noqa: E402
from lib.provenance import git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("multidomain_retrieval")

SPLIT_COLUMNS = {
    "random": "split_random",
    "leave_genome": "split_leave_genome",
    "leave_genus": "split_leave_genus",
}

DEFAULT_VIEWS = ("F7", "F7_tertile", "F7_slide_max", "BC3_aa")


def _load_retrieval_module():
    path = _HERE / "08_retrieval.py"
    spec = importlib.util.spec_from_file_location("retrieval08", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_rows(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def load_label_map(path: Path) -> dict[str, dict[str, str]]:
    if not path.is_file():
        return {}
    return {r["cds_id"]: r for r in load_rows(path) if r.get("cds_id")}


def load_member_ids(path: Path) -> list[str]:
    return [ln.strip() for ln in path.read_text().splitlines() if ln.strip()]


def eval_multidomain_query(
    sim: np.ndarray,
    excluded: np.ndarray,
    atlas_label_rows: list[dict[str, str]],
    query_rec: dict[str, str],
    k: int,
) -> dict[str, float | int | str]:
    ret = _load_retrieval_module()
    # Primary components = distinct Pfam accessions (broad YAML is too sparse).
    q_components = parse_component_labels(query_rec.get("component_pfam", ""))
    if not q_components:
        q_components = parse_component_labels(query_rec.get("component_broad_labels", ""))
    q_composite = query_rec.get("composite_broad_label", "")

    idx, n_used = ret.topk_neighbor_indices(sim, excluded, k)
    neighbor_components: set[str] = set()
    neighbor_composites: set[str] = set()
    n_md_neighbors = 0
    for j in idx:
        rec = atlas_label_rows[j]
        n_comps = parse_component_labels(rec.get("component_pfam", ""))
        if not n_comps:
            n_comps = parse_component_labels(rec.get("component_broad_labels", ""))
        neighbor_components |= n_comps
        comp = rec.get("composite_broad_label", "")
        if comp:
            neighbor_composites.add(comp)
        if rec.get("is_multidomain") == "True":
            n_md_neighbors += 1

    recall = component_recall(q_components, neighbor_components)
    full_hit = int(recall == 1.0 and bool(q_components))
    composite_hit = int(q_composite in neighbor_composites) if q_composite else 0
    md_neighbor = int(n_md_neighbors > 0)

    return {
        "component_recall": recall,
        "full_component_hit": full_hit,
        "composite_hit": composite_hit,
        "multidomain_neighbor_hit": md_neighbor,
        "n_neighbors_used": n_used,
        "n_query_components": len(q_components),
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument(
        "--multidomain-labels", type=Path,
        default=Path("phase0/labels/multidomain_labels.tsv"),
    )
    p.add_argument(
        "--atlas-members", type=Path,
        default=Path("phase0/atlas/atlas_A1_leave_genus_members.tsv"),
    )
    p.add_argument("--vectors", type=Path, default=Path("phase0/cds/cds_vectors.npz"))
    p.add_argument("--f1", type=Path, default=Path("phase0/features/F1.npy"))
    p.add_argument("--f2", type=Path, default=Path("phase0/features/F2.npy"))
    p.add_argument("--features-dir", type=Path, default=Path("phase0/features"))
    p.add_argument("--split-policy", choices=sorted(SPLIT_COLUMNS), default="leave_genus")
    p.add_argument("--query-split", default="query")
    p.add_argument("--identity", default="hard")
    p.add_argument("--topk", type=int, default=10)
    p.add_argument("--views", default=",".join(DEFAULT_VIEWS))
    p.add_argument(
        "--label-tier", choices=("gff", "hmmer"), default="hmmer",
        help="hmmer: require label_source=hmmer + evaluation_eligible",
    )
    p.add_argument("--output", type=Path, default=Path("phase0/retrieval/multidomain_metrics.tsv"))
    p.add_argument(
        "--per-query-output", type=Path,
        default=Path("phase0/retrieval/multidomain_per_query.tsv"),
    )
    p.add_argument("--fresh", action="store_true")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ret = _load_retrieval_module()

    if not args.multidomain_labels.is_file():
        LOG.error("missing %s — run 04b_assign_multidomain_labels.py", args.multidomain_labels)
        return 1

    rows = load_rows(args.metadata)
    md_map = load_label_map(args.multidomain_labels)
    cds_to_i = {r["cds_id"]: i for i, r in enumerate(rows)}
    split_col = SPLIT_COLUMNS[args.split_policy]

    member_ids = load_member_ids(args.atlas_members)
    atlas_idx = [cds_to_i[cid] for cid in member_ids if cid in cds_to_i]
    atlas_idx = [i for i in atlas_idx if rows[i].get("eligible") == "True"]

    query_idx: list[int] = []
    for i, row in enumerate(rows):
        if row.get("eligible") != "True":
            continue
        if row.get(split_col) != args.query_split:
            continue
        rec = md_map.get(row["cds_id"])
        if not rec:
            continue
        if args.label_tier == "hmmer":
            if rec.get("label_source") != "hmmer":
                continue
            if rec.get("evaluation_eligible") != "True":
                continue
        else:
            if rec.get("is_multidomain") != "True":
                continue
            if len(parse_component_labels(rec.get("component_pfam", ""))) < 2:
                continue
        query_idx.append(i)

    if not atlas_idx or not query_idx:
        LOG.error("empty atlas (%d) or multidomain queries (%d)", len(atlas_idx), len(query_idx))
        return 1

    moe = MoEFeatures.load(args.features_dir, n_rows=len(rows))
    f2 = np.load(args.f2)
    if moe.f2.shape[0] != len(rows) or f2.shape[0] != len(rows):
        LOG.error("feature/metadata row mismatch: F2=%s moe.f2=%s n_meta=%d",
                  f2.shape, moe.f2.shape, len(rows))
        return 1
    moe.f2 = f2
    vectors = np.load(args.vectors, allow_pickle=False)
    view_names = [v.strip() for v in args.views.split(",") if v.strip()]

    atlas_rows = [rows[i] for i in atlas_idx]
    atlas_cds = [r["cds_id"] for r in atlas_rows]
    atlas_md = [md_map.get(cid, {}) for cid in atlas_cds]

    LOG.info(
        "multidomain eval: atlas=%d queries=%d tier=%s identity=%s topk=%d",
        len(atlas_idx), len(query_idx), args.label_tier, args.identity, args.topk,
    )

    out_cols = [
        "feature_view", "method", "baseline_name", "identity_setting",
        "split_policy", "label_tier", "regime", "metric_name", "value",
        "n_queries", "n_scored", "computed_utc", "code_commit",
    ]
    per_query_rows: list[dict[str, str]] = []
    metric_rows: list[dict[str, str]] = []
    now = utc_now()
    commit = git_head_sha(_HERE.parents[1]) or ""

    for view in view_names:
        try:
            feats = ret.build_feature_matrix(view, moe, vectors)
        except (ValueError, KeyError, FileNotFoundError) as exc:
            LOG.error("cannot build view %s: %s", view, exc)
            return 1

        view_atlas = ret.finite_indices(feats, atlas_idx)
        view_query = ret.finite_indices(feats, query_idx)
        if not view_atlas or not view_query:
            LOG.warning("skip %s: finite atlas=%d query=%d", view, len(view_atlas), len(view_query))
            continue

        a_mat = feats[view_atlas]
        q_mat = feats[view_query]
        a_std, q_std = ret.standardize_fit_transform(a_mat, q_mat)
        a_norm = ret.l2_normalize(a_std)
        q_norm = ret.l2_normalize(q_std)

        sums = {
            "component_recall_at_10": 0.0,
            "full_component_hit_at_10": 0,
            "composite_hit_at_10": 0,
            "multidomain_neighbor_at_10": 0,
        }
        n_scored = 0
        atlas_rows_v = [rows[i] for i in view_atlas]
        atlas_cds_v = [r["cds_id"] for r in atlas_rows_v]
        atlas_md_v = [md_map.get(cid, {}) for cid in atlas_cds_v]

        for qi, q_row_idx in enumerate(view_query):
            q_row = rows[q_row_idx]
            q_rec = md_map[q_row["cds_id"]]
            sim = q_norm[qi] @ a_norm.T
            excluded = ret.atlas_exclusion_mask(
                args.identity, q_row, atlas_rows_v, atlas_cds_v,
            )
            stats = eval_multidomain_query(
                sim, excluded, atlas_md_v, q_rec, args.topk,
            )
            if stats["n_neighbors_used"] == 0:
                continue
            n_scored += 1
            sums["component_recall_at_10"] += float(stats["component_recall"])
            sums["full_component_hit_at_10"] += int(stats["full_component_hit"])
            sums["composite_hit_at_10"] += int(stats["composite_hit"])
            sums["multidomain_neighbor_at_10"] += int(stats["multidomain_neighbor_hit"])

            method = "baseline" if view in ret.BASELINE_VIEWS else "moe"
            per_query_rows.append({
                "query_cds_id": q_row["cds_id"],
                "composite_broad_label": q_rec.get("composite_broad_label", ""),
                "component_broad_labels": q_rec.get("component_broad_labels", ""),
                "component_recall": f"{stats['component_recall']:.6f}",
                "full_component_hit": str(stats["full_component_hit"]),
                "composite_hit": str(stats["composite_hit"]),
                "multidomain_neighbor_hit": str(stats["multidomain_neighbor_hit"]),
                "feature_view": view if method == "moe" else "",
                "baseline_name": view if method == "baseline" else "",
                "method": method,
                "split_policy": args.split_policy,
                "identity_setting": args.identity,
                "label_tier": args.label_tier,
                "regime": "multi_domain",
            })

        if n_scored == 0:
            LOG.warning("view %s: zero scored queries", view)
            continue

        method = "baseline" if view in ret.BASELINE_VIEWS else "moe"
        for metric_name, total in sums.items():
            val = total / n_scored
            metric_rows.append({
                "feature_view": view if method == "moe" else "",
                "method": method,
                "baseline_name": view if method == "baseline" else "",
                "identity_setting": args.identity,
                "split_policy": args.split_policy,
                "label_tier": args.label_tier,
                "regime": "multi_domain",
                "metric_name": metric_name,
                "value": f"{val:.6f}",
                "n_queries": str(len(view_query)),
                "n_scored": str(n_scored),
                "computed_utc": now,
                "code_commit": commit,
            })
        LOG.info("view %s: n_scored=%d mean_component_recall=%.4f",
                 view, n_scored, sums["component_recall_at_10"] / n_scored)

    if not metric_rows:
        LOG.error("no metrics written — check feature views / labels")
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_mode = "w" if args.fresh or not args.output.exists() else "a"
    write_header = args.fresh or not args.output.exists() or args.output.stat().st_size == 0
    with open(args.output, write_mode, newline="") as f:
        w = csv.DictWriter(f, fieldnames=out_cols, delimiter="\t")
        if write_header:
            w.writeheader()
        w.writerows(metric_rows)

    if per_query_rows:
        args.per_query_output.parent.mkdir(parents=True, exist_ok=True)
        pq_mode = "w" if args.fresh or not args.per_query_output.exists() else "a"
        pq_header = args.fresh or not args.per_query_output.exists()
        fields = sorted({k for r in per_query_rows for k in r.keys()})
        with open(args.per_query_output, pq_mode, newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
            if pq_header:
                w.writeheader()
            w.writerows(per_query_rows)

    LOG.info("wrote %s (%d rows)", args.output, len(metric_rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
