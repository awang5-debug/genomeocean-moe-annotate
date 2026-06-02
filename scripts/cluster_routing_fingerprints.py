#!/usr/bin/env python3
"""
Unsupervised clustering of per-gene routing fingerprints.

Loads fingerprints + metadata produced by eval/eval_routing_fingerprint.py,
runs HDBSCAN, k-means, and/or Leiden community detection on a UMAP-preprocessed
embedding, generates UMAP visualizations, and saves cluster assignments.

Tier 1 (per-method options):
    --transform {none,hellinger,clr,mean_subtract}  fingerprint preprocessing
    --hdbscan-method {eom,leaf}                     HDBSCAN cluster selection

Tier 2 (alternative method):
    --method {hdbscan,leiden,both}
    --leiden-resolutions 0.2,0.5,1.0,2.0,5.0

Runs on CPU (no GPU needed). Use on lr7 via SLURM.

Usage:
    python scripts/cluster_routing_fingerprints.py \
        --fingerprints experiments/results/lr_match/routing_fingerprints/moe_upcycled_fingerprints.npz \
        --metadata experiments/results/lr_match/routing_fingerprints/moe_upcycled_metadata.json \
        --output-dir experiments/results/lr_match/routing_clusters
"""

import argparse
import json
import logging
import os
import sys

import numpy as np

# user-local packages (umap, leidenalg, igraph) live here
_USER_LIB = "/global/scratch/users/junhohong2028/genomeocean_moe/.local/lib"
if os.path.isdir(_USER_LIB) and _USER_LIB not in sys.path:
    sys.path.insert(0, _USER_LIB)

from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


# --------------------------------------------------------------------------- #
# Tier 1: fingerprint transforms (compositional / residual)
# --------------------------------------------------------------------------- #
def transform_fingerprints(
    fp: np.ndarray, method: str, n_layers: int = 12, n_experts: int = 8
) -> np.ndarray:
    """Apply Tier 1 preprocessing transforms.

    Fingerprints are 96-dim = (n_layers x n_experts) softmax probability means.
    Each layer block is an 8-simplex (sums to ~1 across experts).
    """
    if method == "none":
        return fp.copy()

    if method == "hellinger":
        # sqrt(p) maps simplex into a sphere; Euclidean here = Hellinger distance
        return np.sqrt(np.clip(fp, 0.0, 1.0))

    if method == "mean_subtract":
        # DeepSeekMoE-style "routing residual": subtract global mean
        return fp - fp.mean(axis=0, keepdims=True)

    if method == "clr":
        # Aitchison CLR per layer block; pseudocount avoids log(0)
        eps = 1e-6
        out = np.zeros_like(fp)
        for L in range(n_layers):
            block = fp[:, L * n_experts : (L + 1) * n_experts] + eps
            log_block = np.log(block)
            out[:, L * n_experts : (L + 1) * n_experts] = (
                log_block - log_block.mean(axis=1, keepdims=True)
            )
        return out

    raise ValueError(f"Unknown transform: {method}")


# --------------------------------------------------------------------------- #
# UMAP and HDBSCAN (existing)
# --------------------------------------------------------------------------- #
def compute_umap(
    X: np.ndarray, n_components: int = 2, n_neighbors: int = 30, min_dist: float = 0.3
) -> np.ndarray:
    try:
        from umap import UMAP

        reducer = UMAP(
            n_components=n_components,
            n_neighbors=n_neighbors,
            min_dist=min_dist,
            random_state=42,
        )
        return reducer.fit_transform(X)
    except ImportError:
        logging.warning("umap-learn not installed, falling back to PCA")
        from sklearn.decomposition import PCA

        return PCA(n_components=n_components, random_state=42).fit_transform(X)


def run_hdbscan(
    X: np.ndarray, min_cluster_size: int = 50, selection: str = "eom"
) -> tuple[np.ndarray, dict]:
    """Run HDBSCAN. selection in {'eom', 'leaf'}.

    Also exposes per-cluster persistence (HDBSCAN's `cluster_persistence_`)
    when available — the sum-of-lifetime score across density thresholds.
    """
    persistence = None
    try:
        from hdbscan import HDBSCAN
    except ImportError:
        from sklearn.cluster import HDBSCAN

    clusterer = HDBSCAN(
        min_cluster_size=min_cluster_size,
        min_samples=10,
        cluster_selection_method=selection,
    )
    labels = clusterer.fit_predict(X)
    if hasattr(clusterer, "cluster_persistence_"):
        persistence = clusterer.cluster_persistence_.tolist()

    n_clusters = len(set(labels)) - (1 if -1 in labels else 0)
    n_noise = int((labels == -1).sum())
    stats = {
        "n_clusters": n_clusters,
        "n_noise": n_noise,
        "noise_frac": round(n_noise / len(labels), 4),
        "selection": selection,
        "min_cluster_size": min_cluster_size,
    }
    if persistence is not None:
        stats["cluster_persistence"] = persistence
    return labels, stats


def run_kmeans_sweep(X: np.ndarray, k_range: range) -> dict:
    results = {}
    best_k, best_score = 2, -1
    for k in k_range:
        km = KMeans(n_clusters=k, n_init=10, random_state=42, max_iter=300)
        labels = km.fit_predict(X)
        sil = silhouette_score(X, labels, sample_size=min(10000, len(X)))
        results[k] = {"silhouette": float(sil), "inertia": float(km.inertia_)}
        logging.info("  k=%d  silhouette=%.4f  inertia=%.0f", k, sil, km.inertia_)
        if sil > best_score:
            best_score = sil
            best_k = k
    return {"sweep": results, "best_k": best_k, "best_silhouette": best_score}


# --------------------------------------------------------------------------- #
# Tier 2: Leiden on KNN graph
# --------------------------------------------------------------------------- #
def build_knn_graph(X: np.ndarray, k: int = 30, metric: str = "euclidean"):
    """Build a symmetric KNN graph as a python-igraph Graph (unweighted)."""
    import igraph as ig

    nn = NearestNeighbors(n_neighbors=k + 1, metric=metric, n_jobs=-1)
    nn.fit(X)
    _, idx = nn.kneighbors(X)
    n = X.shape[0]

    # Edges (i, j) for j in neighbors(i), j != i; deduplicate via undirected graph
    edges = set()
    for i in range(n):
        for j in idx[i, 1:]:  # skip self
            a, b = (i, int(j)) if i < j else (int(j), i)
            edges.add((a, b))

    g = ig.Graph(n=n, edges=list(edges), directed=False)
    return g


def run_leiden(
    X: np.ndarray, resolutions: list[float], knn_k: int = 30, seed: int = 42
) -> dict[float, np.ndarray]:
    """Run Leiden community detection at multiple resolutions on KNN graph.

    Returns: dict mapping resolution -> cluster labels (numpy int array).
    """
    import leidenalg as la

    logging.info("Building KNN graph (k=%d)...", knn_k)
    g = build_knn_graph(X, k=knn_k)
    logging.info("  graph: |V|=%d, |E|=%d", g.vcount(), g.ecount())

    out = {}
    for res in resolutions:
        logging.info("Running Leiden at resolution=%.2f...", res)
        part = la.find_partition(
            g,
            la.RBConfigurationVertexPartition,
            resolution_parameter=res,
            seed=seed,
        )
        labels = np.array(part.membership, dtype=int)
        n_clusters = len(set(labels))
        sizes = np.bincount(labels)
        max_frac = sizes.max() / len(labels)
        logging.info(
            "  Leiden res=%.2f -> %d clusters, largest=%.1f%% of genes",
            res,
            n_clusters,
            max_frac * 100,
        )
        out[res] = labels
    return out


# --------------------------------------------------------------------------- #
# Plotting (unchanged)
# --------------------------------------------------------------------------- #
def plot_clusters(embedding: np.ndarray, labels: np.ndarray, title: str, out_path: str):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(1, 1, figsize=(10, 8))
    unique_labels = sorted(set(labels))
    noise_mask = labels == -1
    if noise_mask.any():
        ax.scatter(
            embedding[noise_mask, 0],
            embedding[noise_mask, 1],
            c="lightgray",
            s=1,
            alpha=0.3,
            label="noise",
        )
    cmap = plt.cm.get_cmap("tab20", max(len(unique_labels), 1))
    for i, lab in enumerate(unique_labels):
        if lab == -1:
            continue
        mask = labels == lab
        ax.scatter(
            embedding[mask, 0],
            embedding[mask, 1],
            c=[cmap(i)],
            s=3,
            alpha=0.5,
            label=f"C{lab}",
        )
    ax.set_title(title)
    ax.set_xlabel("UMAP 1")
    ax.set_ylabel("UMAP 2")
    if len(unique_labels) <= 25:
        ax.legend(markerscale=3, fontsize=7, loc="best")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    logging.info("Saved %s", out_path)


def plot_by_feature_type(embedding: np.ndarray, metadata: list[dict], out_path: str):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    feature_types = [m["feature_type"] for m in metadata]
    unique_ft = sorted(set(feature_types))
    ft_to_idx = {ft: i for i, ft in enumerate(unique_ft)}
    ft_labels = np.array([ft_to_idx[ft] for ft in feature_types])
    colors = {
        "CDS": "steelblue",
        "rRNA": "red",
        "tRNA": "green",
        "ncRNA": "orange",
        "tmRNA": "purple",
    }
    fig, ax = plt.subplots(1, 1, figsize=(10, 8))
    for ft in unique_ft:
        mask = ft_labels == ft_to_idx[ft]
        ax.scatter(
            embedding[mask, 0],
            embedding[mask, 1],
            c=colors.get(ft, "gray"),
            s=3,
            alpha=0.4,
            label=f"{ft} ({mask.sum()})",
        )
    ax.set_title("Routing fingerprints by feature type")
    ax.set_xlabel("UMAP 1")
    ax.set_ylabel("UMAP 2")
    ax.legend(markerscale=3, fontsize=9)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    logging.info("Saved %s", out_path)


def plot_by_genome(embedding: np.ndarray, metadata: list[dict], out_path: str):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    genomes = [m["genome"] for m in metadata]
    unique_g = sorted(set(genomes))
    g_to_idx = {g: i for i, g in enumerate(unique_g)}
    g_labels = np.array([g_to_idx[g] for g in genomes])
    fig, ax = plt.subplots(1, 1, figsize=(12, 8))
    cmap = plt.cm.get_cmap("tab20", len(unique_g))
    for i, g in enumerate(unique_g):
        mask = g_labels == i
        ax.scatter(
            embedding[mask, 0],
            embedding[mask, 1],
            c=[cmap(i)],
            s=3,
            alpha=0.4,
            label=f"{g} ({mask.sum()})",
        )
    ax.set_title("Routing fingerprints by genome")
    ax.set_xlabel("UMAP 1")
    ax.set_ylabel("UMAP 2")
    ax.legend(markerscale=3, fontsize=6, loc="best", ncol=2)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    logging.info("Saved %s", out_path)


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main():
    parser = argparse.ArgumentParser(description="Cluster routing fingerprints")
    parser.add_argument("--fingerprints", required=True)
    parser.add_argument("--metadata", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--umap-dim", type=int, default=15)
    parser.add_argument(
        "--transform",
        choices=["none", "hellinger", "clr", "mean_subtract"],
        default="none",
        help="Tier 1: fingerprint preprocessing before standardize+UMAP",
    )
    parser.add_argument(
        "--method",
        choices=["hdbscan", "leiden", "both"],
        default="hdbscan",
    )
    parser.add_argument("--hdbscan-min-cluster", type=int, default=50)
    parser.add_argument(
        "--hdbscan-method",
        choices=["eom", "leaf"],
        default="eom",
        help="HDBSCAN cluster_selection_method",
    )
    parser.add_argument(
        "--leiden-resolutions",
        type=str,
        default="0.5,1.0,2.0",
        help="Comma-separated Leiden resolutions",
    )
    parser.add_argument("--leiden-knn", type=int, default=30)
    parser.add_argument("--no-kmeans", action="store_true", help="Skip k-means sweep")
    parser.add_argument("--k-min", type=int, default=3)
    parser.add_argument("--k-max", type=int, default=30)
    parser.add_argument(
        "--filter-feature-type",
        type=str,
        default=None,
        help="Comma-separated feature_type values to KEEP (e.g. 'CDS' or 'CDS,rRNA'). "
        "Default: keep all entries.",
    )
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    # Load
    fingerprints = np.load(args.fingerprints)["fingerprints"]
    with open(args.metadata) as f:
        metadata = json.load(f)
    logging.info(
        "Loaded %d fingerprints, dim=%d", fingerprints.shape[0], fingerprints.shape[1]
    )
    assert len(metadata) == fingerprints.shape[0]

    # Optional filter by feature_type
    if args.filter_feature_type:
        keep_types = {ft.strip() for ft in args.filter_feature_type.split(",") if ft.strip()}
        keep_mask = np.array(
            [m.get("feature_type") in keep_types for m in metadata], dtype=bool
        )
        n_before = len(metadata)
        fingerprints = fingerprints[keep_mask]
        metadata = [m for m, k in zip(metadata, keep_mask) if k]
        logging.info(
            "Filtered to feature_type %s: %d -> %d entries",
            sorted(keep_types), n_before, len(metadata),
        )
        assert len(metadata) == fingerprints.shape[0]
        if len(metadata) == 0:
            raise ValueError(
                f"No entries left after filtering to {sorted(keep_types)}"
            )

    # Tier 1 transform
    logging.info("Applying transform: %s", args.transform)
    fingerprints_t = transform_fingerprints(fingerprints, args.transform)

    # Standardize then UMAP-preprocess to clustering space
    X = StandardScaler().fit_transform(fingerprints_t)
    logging.info(
        "Computing UMAP preprocessing (96D -> %dD for clustering)...", args.umap_dim
    )
    X_umap = compute_umap(X, n_components=args.umap_dim, n_neighbors=30, min_dist=0.0)

    logging.info("Computing 2D UMAP for visualization...")
    embedding = compute_umap(X, n_components=2, n_neighbors=30, min_dist=0.3)
    np.save(os.path.join(args.output_dir, "umap_embedding.npy"), embedding)

    results: dict = {
        "n_genes": len(metadata),
        "fingerprint_dim": int(fingerprints.shape[1]),
        "transform": args.transform,
        "umap_dim": args.umap_dim,
    }

    # HDBSCAN
    if args.method in ("hdbscan", "both"):
        logging.info(
            "Running HDBSCAN on %dD UMAP space (min_cluster_size=%d, selection=%s)...",
            args.umap_dim,
            args.hdbscan_min_cluster,
            args.hdbscan_method,
        )
        hdb_labels, hdb_stats = run_hdbscan(
            X_umap,
            min_cluster_size=args.hdbscan_min_cluster,
            selection=args.hdbscan_method,
        )
        logging.info(
            "  HDBSCAN: %d clusters, %d noise (%.1f%%)",
            hdb_stats["n_clusters"],
            hdb_stats["n_noise"],
            hdb_stats["noise_frac"] * 100,
        )
        plot_clusters(
            embedding,
            hdb_labels,
            f"HDBSCAN-{args.hdbscan_method} ({hdb_stats['n_clusters']} clusters)",
            os.path.join(args.output_dir, "umap_hdbscan.png"),
        )
        results["hdbscan"] = hdb_stats
        for i, m in enumerate(metadata):
            m["cluster_hdbscan"] = int(hdb_labels[i])

    # Leiden
    if args.method in ("leiden", "both"):
        resolutions = [float(r) for r in args.leiden_resolutions.split(",") if r]
        leiden_labels = run_leiden(X_umap, resolutions, knn_k=args.leiden_knn)
        leiden_stats = {}
        for res, labels in leiden_labels.items():
            sizes = np.bincount(labels).tolist()
            stats = {
                "n_clusters": int(len(set(labels))),
                "largest_frac": round(max(sizes) / len(labels), 4),
                "sizes_top10": sorted(sizes, reverse=True)[:10],
            }
            leiden_stats[f"res_{res:.2f}"] = stats
            plot_clusters(
                embedding,
                labels,
                f"Leiden res={res:.2f} ({stats['n_clusters']} clusters, max={stats['largest_frac']*100:.1f}%)",
                os.path.join(args.output_dir, f"umap_leiden_res{res:.2f}.png"),
            )
            for i, m in enumerate(metadata):
                m[f"cluster_leiden_res{res:.2f}"] = int(labels[i])
        results["leiden"] = leiden_stats

    # K-means
    if not args.no_kmeans and args.method == "hdbscan":
        logging.info(
            "Running k-means sweep (k=%d..%d) on %dD UMAP space...",
            args.k_min,
            args.k_max,
            args.umap_dim,
        )
        km_results = run_kmeans_sweep(X_umap, range(args.k_min, args.k_max + 1))
        best_k = km_results["best_k"]
        logging.info(
            "  Best k=%d (silhouette=%.4f)", best_k, km_results["best_silhouette"]
        )
        km = KMeans(n_clusters=best_k, n_init=10, random_state=42)
        km_labels = km.fit_predict(X_umap)
        plot_clusters(
            embedding,
            km_labels,
            f"K-means (k={best_k})",
            os.path.join(args.output_dir, "umap_kmeans_best.png"),
        )
        results["kmeans"] = km_results
        for i, m in enumerate(metadata):
            m["cluster_kmeans"] = int(km_labels[i])

    plot_by_feature_type(
        embedding, metadata, os.path.join(args.output_dir, "umap_feature_type.png")
    )
    plot_by_genome(
        embedding, metadata, os.path.join(args.output_dir, "umap_genome.png")
    )

    with open(os.path.join(args.output_dir, "cluster_results.json"), "w") as f:
        json.dump(results, f, indent=2)
    with open(os.path.join(args.output_dir, "gene_clusters.json"), "w") as f:
        json.dump(metadata, f, indent=2)
    logging.info("Results saved to %s", args.output_dir)


if __name__ == "__main__":
    main()
