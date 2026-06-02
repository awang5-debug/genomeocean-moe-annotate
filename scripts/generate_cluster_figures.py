#!/usr/bin/env python3
"""
Generate figures for the canonical Leiden gamma=0.10 partition on the full
feature set. Outputs go into experiments/figures/cluster_figures/
use.

Figures produced:
  1. composition_heatmap.png   — cluster x feature_type composition (24 x 5)
  2. biology_landings.png      — known markers vs dominant cluster %
  3. pfam_f1_bar.png           — per-cluster Pfam best-F1 sorted descending
  4. cog_f1_bar.png            — per-cluster COG best-F1 sorted descending
  5. kegg_f1_bar.png           — per-cluster KEGG best-F1 sorted descending
  6. silhouette_per_cluster.png — per-cluster silhouette in umap_15d, sorted

Also copies the three existing UMAPs from clusters_leiden_full_low/
(umap_leiden_res0.10.png, umap_feature_type.png, umap_genome.png) into the
output folder so the writeup's figures live in one place.

Run on lr7 via SLURM (CPU-only). Silhouette uses sklearn + a UMAP re-fit on
the same parameters as the clustering input — takes ~2 min on 70k points.
"""

import os
import sys
import json
import shutil
import logging
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import csv

_USER_LIB = "/global/scratch/users/junhohong2028/genomeocean_moe/.local/lib"
if os.path.isdir(_USER_LIB) and _USER_LIB not in sys.path:
    sys.path.insert(0, _USER_LIB)

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.metrics import silhouette_samples
from sklearn.preprocessing import StandardScaler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

REPO = Path("/global/scratch/users/junhohong2028/genomeocean-moe")
PILOT4 = REPO / "experiments" / "results" / "lr_match"
SRC = PILOT4 / "clusters_leiden_full_low"
OUT = REPO / "paper" / "cluster_figures"
OUT.mkdir(parents=True, exist_ok=True)

CLUSTER_COL = "cluster_leiden_res0.10"


# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #
def load_gene_clusters():
    with open(SRC / "gene_clusters.json") as f:
        return json.load(f)


def load_enrichment(ontology: str) -> dict[int, tuple[float, float, float, dict]]:
    """Return per-cluster best (F1, purity, recall, row) under hypergeometric
    q<0.05, log2>0, k>=5 filter."""
    path = PILOT4 / f"{ontology}_enrichment_leiden_full_low_res0.1" / "per_cluster_enrichment.tsv"
    best = defaultdict(list)
    with open(path) as f:
        for r in csv.DictReader(f, delimiter="\t"):
            k_in = int(r["k_in_cluster"])
            N    = int(r["N_cluster"])
            K    = int(r["K_universe"])
            log2 = float(r["log2_enrich"])
            q    = float(r["q_value"])
            if k_in >= 5 and q < 0.05 and log2 > 0 and N > 0 and K > 0:
                pur = k_in / N
                rec = k_in / K
                f1  = 2 * pur * rec / (pur + rec) if (pur + rec) > 0 else 0
                best[int(r["cluster"])].append((f1, pur, rec, r))
    out = {}
    for c, lst in best.items():
        lst.sort(key=lambda x: -x[0])
        out[c] = lst[0]
    return out


# --------------------------------------------------------------------------- #
# Figure 1 — composition heatmap
# --------------------------------------------------------------------------- #
def fig_composition_heatmap(meta):
    feature_types = ["CDS", "rRNA", "tRNA", "ncRNA", "tmRNA"]
    sizes = Counter(m[CLUSTER_COL] for m in meta)
    clusters_sorted = sorted(sizes.keys(), key=lambda c: -sizes[c])

    matrix = np.zeros((len(clusters_sorted), len(feature_types)))
    for ci, c in enumerate(clusters_sorted):
        members = [m for m in meta if m[CLUSTER_COL] == c]
        n = len(members)
        for fi, ft in enumerate(feature_types):
            matrix[ci, fi] = 100 * sum(1 for m in members if m["feature_type"] == ft) / n

    fig, ax = plt.subplots(figsize=(7, 9))
    im = ax.imshow(matrix, aspect="auto", cmap="viridis", vmin=0, vmax=100)
    cb = plt.colorbar(im, ax=ax, fraction=0.04)
    cb.set_label("% of cluster")

    ax.set_xticks(range(len(feature_types)))
    ax.set_xticklabels(feature_types)
    ax.set_yticks(range(len(clusters_sorted)))
    ax.set_yticklabels([f"C{c}  (n={sizes[c]})" for c in clusters_sorted], fontsize=8)
    ax.set_xlabel("Feature type")
    ax.set_title("Cluster × feature_type composition\nLeiden γ=0.10, full features (24 clusters)")

    for ci in range(len(clusters_sorted)):
        for fi in range(len(feature_types)):
            v = matrix[ci, fi]
            if v >= 1:
                ax.text(fi, ci, f"{v:.0f}", ha="center", va="center",
                        color="white" if v < 50 else "black", fontsize=7)

    fig.tight_layout()
    out = OUT / "composition_heatmap.png"
    fig.savefig(out, dpi=180, bbox_inches="tight")
    plt.close(fig)
    logging.info("Saved %s", out)


# --------------------------------------------------------------------------- #
# Figure 2 — biology landings
# --------------------------------------------------------------------------- #
def fig_biology_landings(meta):
    markers = [
        ("PE-PGRS",   "PE_PGRS",                          False),
        ("SusD",      "SusD",                             False),
        ("SusC",      "SusC",                             False),
        ("MFS",       "MFS transporter",                  False),
        ("ABC ATPase","ABC transporter ATP-binding",      False),
        ("DnaK",      "molecular chaperone DnaK",         False),
        ("GroEL",     "chaperonin GroEL",                 False),
        ("30S ribo",  "30S ribosomal",                    False),
        ("50S ribo",  "50S ribosomal",                    False),
        ("TonB-recv", "TonB-dependent receptor",          False),
    ]

    rows = []
    for label, sig, _ in markers:
        hits = Counter()
        for m in meta:
            if sig in (m.get("product","") + " " + m.get("gene","")):
                hits[m[CLUSTER_COL]] += 1
        total = sum(hits.values())
        if total == 0:
            continue
        top = hits.most_common(4)
        top_pct = 100 * top[0][1] / total
        next_pct = 100 * top[1][1] / total if len(top) > 1 else 0
        third_pct = 100 * top[2][1] / total if len(top) > 2 else 0
        rest_pct = 100 - top_pct - next_pct - third_pct
        rows.append((label, total, top[0][0], top_pct, next_pct, third_pct, rest_pct))

    labels = [f"{r[0]}\n(n={r[1]})" for r in rows]
    top_pcts  = np.array([r[3] for r in rows])
    next_pcts = np.array([r[4] for r in rows])
    third_pcts= np.array([r[5] for r in rows])
    rest_pcts = np.array([r[6] for r in rows])
    top_clusters = [r[2] for r in rows]

    fig, ax = plt.subplots(figsize=(9, 5.5))
    y = np.arange(len(rows))
    ax.barh(y, top_pcts,  color="#1f77b4", label="dominant cluster")
    ax.barh(y, next_pcts, left=top_pcts, color="#ff7f0e", label="2nd cluster")
    ax.barh(y, third_pcts, left=top_pcts+next_pcts, color="#2ca02c", label="3rd cluster")
    ax.barh(y, rest_pcts, left=top_pcts+next_pcts+third_pcts, color="lightgray", label="other clusters")

    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=9)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("% of marker proteins in cluster")
    ax.set_title("Where known biology lands\n(Leiden γ=0.10, 24 clusters)")
    for i, (pct, c) in enumerate(zip(top_pcts, top_clusters)):
        ax.text(pct + 1, i, f"→ C{c}", va="center", fontsize=8)
    ax.legend(loc="lower right", fontsize=8)
    fig.tight_layout()
    out = OUT / "biology_landings.png"
    fig.savefig(out, dpi=180, bbox_inches="tight")
    plt.close(fig)
    logging.info("Saved %s", out)


# --------------------------------------------------------------------------- #
# Figure 3-5 — per-cluster F1 bars
# --------------------------------------------------------------------------- #
def fig_f1_bar(ontology: str, name: str, filename: str, color: str):
    best = load_enrichment(ontology)
    items = sorted(best.items(), key=lambda kv: -kv[1][0])
    clusters = [c for c, _ in items]
    f1s = [v[0] for _, v in items]
    cats = [v[3]["category_name"] for _, v in items]

    fig, ax = plt.subplots(figsize=(9, max(4, 0.32 * len(items))))
    y = np.arange(len(items))
    ax.barh(y, f1s, color=color)
    ax.set_yticks(y)
    cat_labels = [f"C{c}  ({cat[:35]}{'…' if len(cat) > 35 else ''})" for c, cat in zip(clusters, cats)]
    ax.set_yticklabels(cat_labels, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("best F1 (2·purity·recall / (purity+recall))")
    ax.set_title(f"Per-cluster {name} best-F1, Leiden γ=0.10\n(k≥5, q<0.05, log₂ enrich > 0)")
    ax.axvline(0.3, color="gray", linestyle=":", alpha=0.6)
    ax.axvline(0.5, color="gray", linestyle="--", alpha=0.6)
    ax.text(0.301, len(items)-0.5, "F1>0.3", color="gray", fontsize=7)
    ax.text(0.501, len(items)-0.5, "F1>0.5", color="gray", fontsize=7)
    for i, v in enumerate(f1s):
        ax.text(v + 0.005, i, f"{v:.3f}", va="center", fontsize=7)
    ax.set_xlim(0, max(0.6, max(f1s) * 1.15))
    fig.tight_layout()
    out = OUT / filename
    fig.savefig(out, dpi=180, bbox_inches="tight")
    plt.close(fig)
    logging.info("Saved %s", out)


# --------------------------------------------------------------------------- #
# Figure 6 — per-cluster silhouette in umap_15d
# --------------------------------------------------------------------------- #
def clr(x, eps=1e-8):
    x = np.asarray(x, dtype=float) + eps
    logx = np.log(x)
    return logx - logx.mean(axis=1, keepdims=True)


def fig_silhouette_per_cluster(meta):
    fp = np.load(
        PILOT4 / "routing_fingerprints_strand_corrected" / "moe_upcycled_fingerprints.npz"
    )["fingerprints"]
    labels = np.array([m[CLUSTER_COL] for m in meta], dtype=int)
    assert len(fp) == len(labels)

    logging.info("Applying CLR + Standardize to %d x %d fingerprints...", *fp.shape)
    X = StandardScaler().fit_transform(clr(fp))

    logging.info("Computing UMAP-15D (Leiden input space)...")
    from umap import UMAP

    X_umap = UMAP(
        n_components=15, n_neighbors=30, min_dist=0.0,
        metric="euclidean", random_state=42,
    ).fit_transform(X)

    logging.info("Computing silhouette samples on 15k subsample...")
    rng = np.random.default_rng(0)
    idx = rng.choice(len(X_umap), size=min(15000, len(X_umap)), replace=False)
    Xs, ys = X_umap[idx], labels[idx]

    sample_sil = silhouette_samples(Xs, ys, metric="euclidean")

    per_cluster = {}
    sizes = Counter(labels.tolist())
    for c in sorted(sizes.keys()):
        mask = ys == c
        if mask.sum() < 2:
            per_cluster[c] = None
            continue
        per_cluster[c] = float(sample_sil[mask].mean())

    # Save per-cluster silhouette for re-use
    out_json = OUT / "per_cluster_silhouette.json"
    with open(out_json, "w") as f:
        json.dump({str(k): v for k, v in per_cluster.items()}, f, indent=2)
    logging.info("Saved %s", out_json)

    items = sorted(per_cluster.items(), key=lambda kv: -(kv[1] or -2))
    clusters = [c for c, v in items if v is not None]
    sils     = [v for c, v in items if v is not None]

    fig, ax = plt.subplots(figsize=(9, 6))
    y = np.arange(len(clusters))
    colors = ["#2ca02c" if v > 0 else "#d62728" for v in sils]
    ax.barh(y, sils, color=colors)
    ax.set_yticks(y)
    ax.set_yticklabels([f"C{c}  (n={sizes[c]})" for c in clusters], fontsize=8)
    ax.invert_yaxis()
    ax.axvline(0, color="black", linewidth=0.7)
    ax.axvline(0.1, color="gray", linestyle=":", alpha=0.5)
    ax.set_xlabel("per-cluster silhouette (UMAP-15D, the Leiden input space)")
    ax.set_title("Per-cluster silhouette, Leiden γ=0.10\n(positive = cluster is geometrically tight)")
    for i, v in enumerate(sils):
        ax.text(v + (0.01 if v > 0 else -0.01), i,
                f"{v:+.3f}", va="center",
                ha="left" if v > 0 else "right", fontsize=7)
    xmin = min(sils) - 0.1
    xmax = max(sils) + 0.1
    ax.set_xlim(xmin, xmax)
    fig.tight_layout()
    out = OUT / "silhouette_per_cluster.png"
    fig.savefig(out, dpi=180, bbox_inches="tight")
    plt.close(fig)
    logging.info("Saved %s", out)


# --------------------------------------------------------------------------- #
# Copy existing UMAPs
# --------------------------------------------------------------------------- #
def copy_existing_umaps():
    for fname in ["umap_leiden_res0.10.png", "umap_feature_type.png", "umap_genome.png"]:
        src = SRC / fname
        if src.exists():
            shutil.copy(src, OUT / fname)
            logging.info("Copied %s -> %s", src.name, OUT)


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main():
    logging.info("Loading gene_clusters.json...")
    meta = load_gene_clusters()
    logging.info("  %d entries, %d clusters", len(meta), len({m[CLUSTER_COL] for m in meta}))

    copy_existing_umaps()
    fig_composition_heatmap(meta)
    fig_biology_landings(meta)
    fig_f1_bar("pfam",         "Pfam",         "pfam_f1_bar.png", "#1f77b4")
    fig_f1_bar("cog",          "COG",          "cog_f1_bar.png",  "#ff7f0e")
    fig_f1_bar("kegg_pathway", "KEGG pathway", "kegg_f1_bar.png", "#2ca02c")
    fig_silhouette_per_cluster(meta)
    logging.info("Done. All figures in %s", OUT)


if __name__ == "__main__":
    main()
