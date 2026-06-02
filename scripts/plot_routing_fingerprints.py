#!/usr/bin/env python3
"""
Visualize MoE routing fingerprints:
  1. XGBoost feature importance heatmap (layer × expert)
  2. t-SNE of 96-dim routing fingerprints colored by functional class

Usage:
    python scripts/plot_routing_fingerprints.py \
        --model moe_upcycled \
        --results-dir experiments/results/main/specialization \
        --output-dir experiments/results/main/specialization/analysis
"""

import argparse
import json
import logging
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns
import xgboost as xgb
from sklearn.manifold import TSNE
from sklearn.preprocessing import StandardScaler
from sklearn.utils.class_weight import compute_sample_weight

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

CLASS_NAMES = ["intergenic", "CDS", "ncRNA", "tRNA", "rRNA"]
BOUNDARY_ID = 255
GENOMES = [
    "ecoli_k12",
    "bsubtilis_168",
    "mtb_h37rv",
    "paeruginosa_pao1",
    "saureus_nctc8325",
]
NUM_LAYERS = 12
NUM_EXPERTS = 8


def load_genome_data(npz_path: str) -> dict:
    """Load per-token NPZ and build the 96-dim routing feature matrix."""
    d = np.load(npz_path, allow_pickle=True)
    labels = d["labels"]
    full_probs = d["full_probs"]  # (12, N, 8)

    kept = labels != BOUNDARY_ID
    labels = labels[kept]
    fp = full_probs[:, kept, :]  # (12, kept, 8)
    features = fp.transpose(1, 0, 2).reshape(int(kept.sum()), -1).astype(np.float32)

    return {"features": features, "labels": labels}


def plot_feature_importance(genome_data: dict, model_name: str, output_dir: str):
    """
    Train XGBoost on all genomes, extract gain-based feature importance,
    and plot as a 12×8 (layer × expert) heatmap.
    """
    logging.info("Training XGBoost for feature importance...")
    X = np.concatenate([gd["features"] for gd in genome_data.values()])
    y = np.concatenate([gd["labels"] for gd in genome_data.values()])

    scaler = StandardScaler()
    X = scaler.fit_transform(X)

    clf = xgb.XGBClassifier(
        n_estimators=200,
        max_depth=8,
        learning_rate=0.1,
        tree_method="hist",
        device="cpu",
        objective="multi:softmax",
        num_class=5,
        n_jobs=8,
        random_state=42,
        eval_metric="mlogloss",
    )
    sw = compute_sample_weight("balanced", y)
    clf.fit(X, y, sample_weight=sw)

    # Feature importance (gain-based)
    imp = clf.feature_importances_  # (96,)
    imp_matrix = imp.reshape(NUM_LAYERS, NUM_EXPERTS)

    # Normalize to percentages
    imp_pct = imp_matrix / imp_matrix.sum() * 100

    fig, ax = plt.subplots(figsize=(7, 6))
    sns.heatmap(
        imp_pct,
        ax=ax,
        cmap="YlOrRd",
        annot=True,
        fmt=".1f",
        xticklabels=[f"E{i}" for i in range(NUM_EXPERTS)],
        yticklabels=[f"L{i}" for i in range(NUM_LAYERS)],
        cbar_kws={"label": "Feature importance (% of total gain)"},
    )
    ax.set_xlabel("Expert")
    ax.set_ylabel("Layer")
    ax.set_title(f"XGBoost Feature Importance — {model_name}")
    fig.tight_layout()

    out_path = os.path.join(output_dir, f"feature_importance_{model_name}.png")
    fig.savefig(out_path, dpi=200)
    plt.close(fig)
    logging.info("Saved feature importance heatmap to %s", out_path)

    # Also save as PDF for paper
    out_pdf = os.path.join(output_dir, f"feature_importance_{model_name}.pdf")
    fig2, ax2 = plt.subplots(figsize=(7, 6))
    sns.heatmap(
        imp_pct,
        ax=ax2,
        cmap="YlOrRd",
        annot=True,
        fmt=".1f",
        xticklabels=[f"E{i}" for i in range(NUM_EXPERTS)],
        yticklabels=[f"L{i}" for i in range(NUM_LAYERS)],
        cbar_kws={"label": "Feature importance (% of total gain)"},
    )
    ax2.set_xlabel("Expert")
    ax2.set_ylabel("Layer")
    ax2.set_title(f"XGBoost Feature Importance — {model_name}")
    fig2.tight_layout()
    fig2.savefig(out_pdf)
    plt.close(fig2)
    logging.info("Saved feature importance PDF to %s", out_pdf)

    # Save raw importance values
    result = {
        "model": model_name,
        "importance_matrix": imp_matrix.tolist(),
        "importance_pct_matrix": imp_pct.tolist(),
        "top_features": [],
    }
    flat_idx = np.argsort(imp)[::-1][:10]
    for idx in flat_idx:
        layer = idx // NUM_EXPERTS
        expert = idx % NUM_EXPERTS
        result["top_features"].append({
            "layer": int(layer),
            "expert": int(expert),
            "importance": float(imp[idx]),
            "importance_pct": float(imp_pct[layer, expert]),
        })

    return result


def plot_tsne(genome_data: dict, model_name: str, output_dir: str):
    """
    Run t-SNE on subsampled routing fingerprints, colored by functional class.
    """
    logging.info("Preparing t-SNE subsample...")
    rng = np.random.RandomState(42)

    # Subsample: balance classes for visualization
    # Take up to N tokens per class across all genomes
    max_per_class = 5000
    all_features = np.concatenate([gd["features"] for gd in genome_data.values()])
    all_labels = np.concatenate([gd["labels"] for gd in genome_data.values()])

    selected_idx = []
    for c in range(5):
        c_idx = np.where(all_labels == c)[0]
        n_take = min(max_per_class, len(c_idx))
        selected_idx.append(rng.choice(c_idx, n_take, replace=False))

    selected_idx = np.concatenate(selected_idx)
    rng.shuffle(selected_idx)

    X_sub = all_features[selected_idx]
    y_sub = all_labels[selected_idx]

    logging.info("Running t-SNE on %d tokens...", len(X_sub))
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_sub)

    tsne = TSNE(
        n_components=2,
        perplexity=50,
        learning_rate="auto",
        init="pca",
        random_state=42,
        n_jobs=4,
    )
    embedding = tsne.fit_transform(X_scaled)

    # Plot
    class_colors = {
        0: "#4477AA",  # intergenic - blue
        1: "#BBBBBB",  # CDS - gray
        2: "#EE6677",  # ncRNA - red
        3: "#228833",  # tRNA - green
        4: "#CCBB44",  # rRNA - yellow
    }

    fig, ax = plt.subplots(figsize=(8, 7))

    # Plot CDS first (background), then minority classes on top
    plot_order = [1, 0, 2, 4, 3]  # CDS, intergenic, ncRNA, rRNA, tRNA
    for c in plot_order:
        mask = y_sub == c
        n = mask.sum()
        size = 3 if c == 1 else 12  # smaller dots for CDS
        alpha = 0.3 if c == 1 else 0.8
        ax.scatter(
            embedding[mask, 0],
            embedding[mask, 1],
            c=class_colors[c],
            label=f"{CLASS_NAMES[c]} (n={n})",
            s=size,
            alpha=alpha,
            edgecolors="none",
        )

    ax.legend(markerscale=3, framealpha=0.9, fontsize=9)
    ax.set_xlabel("t-SNE 1")
    ax.set_ylabel("t-SNE 2")
    ax.set_title(f"Routing Fingerprint t-SNE — {model_name}")
    ax.set_xticks([])
    ax.set_yticks([])
    fig.tight_layout()

    out_path = os.path.join(output_dir, f"tsne_routing_{model_name}.png")
    fig.savefig(out_path, dpi=200)
    plt.close(fig)
    logging.info("Saved t-SNE plot to %s", out_path)

    out_pdf = os.path.join(output_dir, f"tsne_routing_{model_name}.pdf")
    fig2, ax2 = plt.subplots(figsize=(8, 7))
    for c in plot_order:
        mask = y_sub == c
        n = mask.sum()
        size = 3 if c == 1 else 12
        alpha = 0.3 if c == 1 else 0.8
        ax2.scatter(
            embedding[mask, 0],
            embedding[mask, 1],
            c=class_colors[c],
            label=f"{CLASS_NAMES[c]} (n={n})",
            s=size,
            alpha=alpha,
            edgecolors="none",
        )
    ax2.legend(markerscale=3, framealpha=0.9, fontsize=9)
    ax2.set_xlabel("t-SNE 1")
    ax2.set_ylabel("t-SNE 2")
    ax2.set_title(f"Routing Fingerprint t-SNE — {model_name}")
    ax2.set_xticks([])
    ax2.set_yticks([])
    fig2.tight_layout()
    fig2.savefig(out_pdf)
    plt.close(fig2)
    logging.info("Saved t-SNE PDF to %s", out_pdf)

    return {
        "n_samples": len(X_sub),
        "per_class_n": {CLASS_NAMES[c]: int((y_sub == c).sum()) for c in range(5)},
    }


def main():
    parser = argparse.ArgumentParser(description="Routing fingerprint visualizations")
    parser.add_argument("--model", required=True)
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()

    annotation_dir = os.path.join(args.results_dir, args.model, "annotation")
    os.makedirs(args.output_dir, exist_ok=True)

    # Load data
    genome_data = {}
    for genome in GENOMES:
        npz_path = os.path.join(annotation_dir, f"{genome}_per_token.npz")
        if not os.path.exists(npz_path):
            logging.warning("Missing %s, skipping", npz_path)
            continue
        genome_data[genome] = load_genome_data(npz_path)
        logging.info("  %s: %d tokens", genome, len(genome_data[genome]["labels"]))

    # 1. Feature importance
    fi_result = plot_feature_importance(genome_data, args.model, args.output_dir)

    # 2. t-SNE
    tsne_result = plot_tsne(genome_data, args.model, args.output_dir)

    # Save metadata
    out = {"feature_importance": fi_result, "tsne": tsne_result}
    out_path = os.path.join(args.output_dir, f"routing_viz_{args.model}.json")
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    logging.info("Metadata saved to %s", out_path)

    # Print top features
    print("\nTop 10 most important features:")
    print(f"  {'Rank':>4s}  {'Layer':>5s}  {'Expert':>6s}  {'Importance %':>12s}")
    for i, feat in enumerate(fi_result["top_features"]):
        print(f"  {i+1:4d}  L{feat['layer']:4d}  E{feat['expert']:5d}  {feat['importance_pct']:11.1f}%")


if __name__ == "__main__":
    main()
