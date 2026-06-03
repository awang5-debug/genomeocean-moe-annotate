#!/usr/bin/env python3
"""
Generate the 3-panel channel-comparison figure for the clustering writeup:
MoE routing (γ=0.10, full feature) vs MoE hidden (γ=1.0) vs Dense GO-100M (γ=1.0),
each colored by source genome.

The headline contrast is: hidden and dense partition the dataset by ORGANISM
(genome AMI ≈ 0.80 hidden / 0.77 dense), routing does NOT (genome AMI 0.10). The visual is the
strongest single piece of evidence for the "routing is the function-aligned
channel" claim.
"""

import os
import sys
import json
from pathlib import Path
from collections import Counter

import numpy as np

_USER_LIB = "/global/scratch/users/junhohong2028/genomeocean_moe/.local/lib"
if os.path.isdir(_USER_LIB) and _USER_LIB not in sys.path:
    sys.path.insert(0, _USER_LIB)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

REPO = Path("/global/scratch/users/junhohong2028/genomeocean-moe")
PILOT4 = REPO / "experiments" / "results" / "lr_match"
OUT = REPO / "paper" / "cluster_figures"
OUT.mkdir(parents=True, exist_ok=True)

PIPELINES = [
    ("MoE routing (γ=0.10)",  "clusters_leiden_full_low",  "cluster_leiden_res0.10", "genome AMI 0.10"),
    ("MoE hidden (γ=1.00)",   "clusters_moe_upcycled_embed", "cluster_leiden_res1.00", "genome AMI 0.80"),
    ("Dense GO-100M (γ=1.00)","clusters_dense_go100m",     "cluster_leiden_res1.00", "genome AMI 0.77"),
]


def load_pipeline(dir_name):
    d = PILOT4 / dir_name
    emb = np.load(d / "umap_embedding.npy")
    with open(d / "gene_clusters.json") as f:
        meta = json.load(f)
    return emb, meta


def make_panel(ax, emb, meta, title, subtitle):
    genomes = sorted({m["genome"] for m in meta})
    g2i = {g: i for i, g in enumerate(genomes)}
    g_labels = np.array([g2i[m["genome"]] for m in meta])
    cmap = plt.cm.get_cmap("tab20", len(genomes))
    for i, g in enumerate(genomes):
        mask = g_labels == i
        ax.scatter(emb[mask, 0], emb[mask, 1],
                   c=[cmap(i)], s=1.5, alpha=0.5, linewidths=0, label=g)
    ax.set_title(f"{title}\n{subtitle}", fontsize=10)
    ax.set_xlabel("UMAP 1", fontsize=9)
    ax.set_ylabel("UMAP 2", fontsize=9)
    ax.tick_params(labelsize=8)


def main():
    fig, axes = plt.subplots(1, 3, figsize=(15, 5))
    for ax, (title, dir_name, _, sub) in zip(axes, PIPELINES):
        emb, meta = load_pipeline(dir_name)
        make_panel(ax, emb, meta, title, sub)

    # Single shared legend below
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=10,
               fontsize=7, markerscale=3, frameon=False,
               bbox_to_anchor=(0.5, -0.05))
    fig.suptitle("Channel comparison: same dataset, three representations, colored by organism",
                 fontsize=12, y=1.02)
    fig.tight_layout()
    out = OUT / "channel_comparison.png"
    fig.savefig(out, dpi=180, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
