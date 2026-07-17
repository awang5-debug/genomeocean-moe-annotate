#!/usr/bin/env python3
"""UMAP-15D/Leiden diagnostic for MoE versus BC3 (Phase 1C RQ-D).

Uses identical sampled CDS IDs for both views. Clustering is performed on a
symmetrized kNN graph in UMAP-15D; UMAP-2D is visualization only. Reports true
AMI and median cluster-best-Pfam F1 with a shuffled-Pfam null. Not a Pass gate.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
from lib.broad_rules import NON_EVAL_LABELS  # noqa: E402
from lib.provenance import git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("routing_umap_leiden")


def _requirements():
    try:
        import igraph
        import leidenalg
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import umap
        from sklearn.metrics import adjusted_mutual_info_score, silhouette_score
        from sklearn.neighbors import NearestNeighbors
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            "RQ-D requires umap-learn, scikit-learn, igraph, leidenalg, matplotlib"
        ) from exc
    return {
        "igraph": igraph,
        "leidenalg": leidenalg,
        "plt": plt,
        "umap": umap,
        "ami": adjusted_mutual_info_score,
        "silhouette": silhouette_score,
        "NearestNeighbors": NearestNeighbors,
    }


def _family_map(path: Path) -> dict[str, str]:
    with open(path) as f:
        return {
            r["cds_id"]: r.get("primary_family_label", "")
            for r in csv.DictReader(f, delimiter="\t") if r.get("cds_id")
        }


def _stratified_indices(
    candidate: list[int], labels: list[str], max_points: int, seed: int,
) -> np.ndarray:
    if len(candidate) <= max_points:
        return np.asarray(candidate, dtype=int)
    rng = np.random.default_rng(seed)
    groups: dict[str, list[int]] = {}
    for i, label in zip(candidate, labels):
        groups.setdefault(label, []).append(i)
    chosen: list[int] = []
    for label in sorted(groups):
        group = groups[label]
        quota = max(1, int(round(max_points * len(group) / len(candidate))))
        quota = min(quota, len(group))
        chosen.extend(rng.choice(group, size=quota, replace=False).tolist())
    if len(chosen) > max_points:
        chosen = rng.choice(chosen, size=max_points, replace=False).tolist()
    elif len(chosen) < max_points:
        remaining = sorted(set(candidate) - set(chosen))
        add = min(max_points - len(chosen), len(remaining))
        chosen.extend(rng.choice(remaining, size=add, replace=False).tolist())
    return np.asarray(sorted(chosen), dtype=int)


def _leiden(embedding: np.ndarray, req, *, n_neighbors: int,
            resolution: float, seed: int) -> np.ndarray:
    nn = req["NearestNeighbors"](n_neighbors=min(n_neighbors + 1, len(embedding)))
    nn.fit(embedding)
    dists, inds = nn.kneighbors(embedding)
    edge_weight: dict[tuple[int, int], float] = {}
    for i in range(len(embedding)):
        for dist, j in zip(dists[i, 1:], inds[i, 1:]):
            a, b = sorted((i, int(j)))
            if a == b:
                continue
            weight = float(1.0 / (float(dist) + 1e-6))
            edge_weight[(a, b)] = max(edge_weight.get((a, b), 0.0), weight)
    edges = sorted(edge_weight)
    graph = req["igraph"].Graph(n=len(embedding), edges=edges, directed=False)
    weights = [edge_weight[e] for e in edges]
    partition = req["leidenalg"].find_partition(
        graph,
        req["leidenalg"].RBConfigurationVertexPartition,
        weights=weights,
        resolution_parameter=resolution,
        seed=seed,
    )
    return np.asarray(partition.membership, dtype=int)


def cluster_best_family_f1(clusters: np.ndarray, families: np.ndarray) -> float:
    """Median across clusters of best binary F1 against any family label."""
    valid = np.asarray([bool(str(x)) for x in families])
    if not valid.any():
        return float("nan")
    _, cluster_code = np.unique(clusters[valid], return_inverse=True)
    _, family_code = np.unique(families[valid], return_inverse=True)
    n_clusters = int(cluster_code.max()) + 1
    n_families = int(family_code.max()) + 1
    contingency = np.bincount(
        cluster_code * n_families + family_code,
        minlength=n_clusters * n_families,
    ).reshape(n_clusters, n_families)
    cluster_size = contingency.sum(axis=1, keepdims=True)
    family_size = contingency.sum(axis=0, keepdims=True)
    denom = cluster_size + family_size
    f1 = np.divide(
        2.0 * contingency, denom,
        out=np.zeros_like(contingency, dtype=np.float64),
        where=denom > 0,
    )
    return float(np.median(f1.max(axis=1)))


def _pfam_shuffle_null(
    clusters: np.ndarray, families: np.ndarray, *, n_shuffle: int, seed: int,
) -> tuple[float, float, float]:
    observed = cluster_best_family_f1(clusters, families)
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n_shuffle):
        shuffled = families.copy()
        rng.shuffle(shuffled)
        vals.append(cluster_best_family_f1(clusters, shuffled))
    return observed, float(np.mean(vals)), float(np.std(vals))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--vectors", type=Path, default=Path("phase0/cds/cds_vectors.npz"))
    p.add_argument("--features-dir", type=Path, default=Path("phase0/features"))
    p.add_argument("--family-labels", type=Path,
                   default=Path("phase0/labels/family_labels_hmmer.tsv"))
    p.add_argument("--moe-view", default="F7_pca20")
    p.add_argument("--max-points", type=int, default=8000)
    p.add_argument("--n-neighbors", type=int, default=30)
    p.add_argument("--min-dist", type=float, default=0.1)
    p.add_argument("--resolution", type=float, default=1.0)
    p.add_argument("--n-shuffle", type=int, default=50)
    p.add_argument("--silhouette", action="store_true",
                   help="Compute optional O(n^2) silhouette in UMAP-15D.")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/geometry_umap_leiden.md"))
    p.add_argument("--embed-npz", type=Path, default=None)
    p.add_argument("--figure", type=Path, default=None)
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        req = _requirements()
    except RuntimeError as exc:
        LOG.error("%s", exc)
        return 2

    rows = list(csv.DictReader(open(args.metadata), delimiter="\t"))
    panel_fingerprint = hashlib.sha256(args.metadata.read_bytes()).hexdigest()
    code_commit = git_head_sha(_HERE.parents[1]) or ""
    bc3 = np.asarray(np.load(args.vectors)["aa_composition"], dtype=np.float32)
    moe = np.load(args.features_dir / f"{args.moe_view}.npy")
    families_by_id = _family_map(args.family_labels)
    candidate = [
        i for i, r in enumerate(rows)
        if r.get("eligible") == "True"
        and np.isfinite(bc3[i]).all()
        and np.isfinite(moe[i]).all()
        and r.get("genus")
        and r.get("broad_label")
        and r.get("broad_label") not in NON_EVAL_LABELS
        and families_by_id.get(r["cds_id"], "")
    ]
    broad_candidate = [rows[i]["broad_label"] for i in candidate]
    idx = _stratified_indices(candidate, broad_candidate, args.max_points, args.seed)
    if len(idx) < 100:
        LOG.error("too few diagnostic rows: %d", len(idx))
        return 1
    genus = np.asarray([rows[i]["genus"] for i in idx])
    broad = np.asarray([rows[i]["broad_label"] for i in idx])
    family = np.asarray([families_by_id[rows[i]["cds_id"]] for i in idx])

    blocks: dict[str, dict] = {}
    for name, raw in (("BC3_aa", bc3[idx]), (args.moe_view, moe[idx])):
        mean = raw.mean(axis=0)
        std = np.where(raw.std(axis=0) < 1e-8, 1.0, raw.std(axis=0))
        x = ((raw - mean) / std).astype(np.float32)
        common = dict(
            n_neighbors=args.n_neighbors,
            min_dist=args.min_dist,
            random_state=args.seed,
            metric="euclidean",
        )
        emb15 = req["umap"].UMAP(n_components=15, **common).fit_transform(x)
        emb2 = req["umap"].UMAP(n_components=2, **common).fit_transform(x)
        clusters = _leiden(
            emb15, req, n_neighbors=args.n_neighbors,
            resolution=args.resolution, seed=args.seed,
        )
        pfam, pfam_null, pfam_null_sd = _pfam_shuffle_null(
            clusters, family, n_shuffle=args.n_shuffle, seed=args.seed,
        )
        silhouette = (
            float(req["silhouette"](emb15, clusters))
            if args.silhouette
            and 1 < len(set(clusters.tolist())) < len(clusters) else None
        )
        blocks[name] = {
            "embedding_15d": emb15.astype(np.float32),
            "embedding_2d": emb2.astype(np.float32),
            "cluster": clusters,
            "n_clusters": len(set(clusters.tolist())),
            "ami_genus": float(req["ami"](genus, clusters)),
            "ami_broad": float(req["ami"](broad, clusters)),
            "median_cluster_best_pfam_f1": pfam,
            "pfam_shuffle_mean": pfam_null,
            "pfam_shuffle_sd": pfam_null_sd,
            "silhouette_15d": silhouette,
        }

    figure = args.figure or args.output.with_name(args.output.stem + ".png")
    figure.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = req["plt"].subplots(1, 2, figsize=(12, 5))
    for ax, (name, block) in zip(axes, blocks.items()):
        xy = block["embedding_2d"]
        ax.scatter(xy[:, 0], xy[:, 1], c=block["cluster"], s=3,
                   cmap="tab20", alpha=0.7, linewidths=0)
        ax.set_title(f"{name}: UMAP-2D colored by Leiden")
        ax.set_xticks([])
        ax.set_yticks([])
    fig.tight_layout()
    fig.savefig(figure, dpi=180)
    req["plt"].close(fig)

    embed_path = args.embed_npz or args.output.with_name(
        args.output.stem + "_embeddings.npz"
    )
    embed_path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        embed_path,
        cds_id=np.asarray([rows[i]["cds_id"] for i in idx]),
        genus=genus,
        broad=broad,
        family=family,
        **{f"{k}_umap15": v["embedding_15d"] for k, v in blocks.items()},
        **{f"{k}_umap2": v["embedding_2d"] for k, v in blocks.items()},
        **{f"{k}_cluster": v["cluster"] for k, v in blocks.items()},
    )

    lines = [
        "# UMAP-15D / Leiden routing diagnostic (Phase 1C RQ-D)",
        "",
        f"**Generated:** {utc_now()}",
        f"**code_commit:** `{code_commit}`",
        "",
        "> **Not a Pass metric.** The 2-D map is visualization only.",
        "",
        "Scope: family-labeled, broad-evaluable CDS only (shared broad-stratified "
        "sample); not all panel CDS and not non-coding RNA classes.",
        "",
        f"Parameters: n={len(idx)}, neighbors={args.n_neighbors}, "
        f"min_dist={args.min_dist}, Leiden resolution={args.resolution}, "
        f"seed={args.seed}, shuffles={args.n_shuffle}.",
        "",
        "| view | clusters | AMI genus | AMI broad | median best-Pfam F1 | "
        "shuffle mean ± sd | silhouette 15D |",
        "|------|---------:|----------:|----------:|--------------------:|"
        "------------------:|---------------:|",
    ]
    serial: dict[str, dict] = {}
    for name, block in blocks.items():
        sil = block["silhouette_15d"]
        sil_text = f"{sil:.4f}" if sil is not None else "—"
        lines.append(
            f"| `{name}` | {block['n_clusters']} | {block['ami_genus']:.4f} | "
            f"{block['ami_broad']:.4f} | "
            f"{block['median_cluster_best_pfam_f1']:.4f} | "
            f"{block['pfam_shuffle_mean']:.4f} ± {block['pfam_shuffle_sd']:.4f} | "
            f"{sil_text} |"
        )
        serial[name] = {
            k: v for k, v in block.items()
            if k not in {"embedding_15d", "embedding_2d", "cluster"}
        }
    lines.extend(["", f"Figure: `{figure}`", f"Embeddings: `{embed_path}`", ""])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    args.output.with_suffix(".json").write_text(json.dumps({
        "claim": "RQ-D_diagnostic",
        "not_a_pass_metric": True,
        "complete": True,
        "status": "diagnostic_complete",
        "sample_policy": "broad-stratified shared CDS IDs",
        "n": len(idx),
        "parameters": {
            "umap_cluster_dimensions": 15,
            "umap_plot_dimensions": 2,
            "n_neighbors": args.n_neighbors,
            "min_dist": args.min_dist,
            "leiden_resolution": args.resolution,
            "seed": args.seed,
            "n_shuffle": args.n_shuffle,
            "graph": "symmetrized deduplicated kNN",
        },
        "views": serial,
        "figure": str(figure),
        "embeddings": str(embed_path),
        "panel_fingerprint_sha256": panel_fingerprint,
        "generated_utc": utc_now(),
        "code_commit": code_commit,
    }, indent=2) + "\n")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
