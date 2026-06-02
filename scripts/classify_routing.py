#!/usr/bin/env python3
"""
Classify genomic tokens by functional class using MoE routing fingerprints.

Uses the full 8-expert softmax probability vector concatenated across 12 layers
(96-dim feature vector per token) to predict functional class labels
(intergenic, CDS, ncRNA, tRNA, rRNA).

Experimental design:
  - Leave-one-genome-out cross-validation (5 folds)
  - Logistic regression and random forest with balanced class weights
  - Per-class precision/recall/F1, macro F1, confusion matrix
  - Per-layer importance analysis (single-layer classifiers)
  - Within-gene routing consistency analysis

Usage:
    python scripts/classify_routing.py \
        --model moe_upcycled \
        --results-dir experiments/results/main/specialization \
        --output-dir experiments/results/main/specialization/analysis
"""

import argparse
import json
import logging
import os
from pathlib import Path

import numpy as np
import xgboost as xgb
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    classification_report,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)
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


def load_genome_data(npz_path: str) -> dict:
    """Load per-token NPZ and build the 96-dim routing feature matrix."""
    d = np.load(npz_path, allow_pickle=True)
    labels = d["labels"]
    full_probs = d["full_probs"]  # (12, N, 8)

    # Filter out boundary tokens
    kept = labels != BOUNDARY_ID
    labels = labels[kept]
    # Reshape full_probs: (12, N, 8) -> (N, 96) for kept tokens
    fp = full_probs[:, kept, :]  # (12, kept, 8)
    features = fp.transpose(1, 0, 2).reshape(int(kept.sum()), -1)  # (kept, 96)
    features = features.astype(np.float32)

    return {
        "features": features,
        "labels": labels,
        "bp_coords": d["bp_coords"][kept] if "bp_coords" in d.files else None,
        "contig_ids": d["contig_ids"][kept] if "contig_ids" in d.files else None,
        "full_probs_by_layer": fp,  # (12, kept, 8) — for per-layer analysis
    }


def leave_one_genome_out_cv(
    genome_data: dict[str, dict],
    clf_factory,
    clf_name: str,
    use_sample_weight: bool = False,
) -> dict:
    """
    Run leave-one-genome-out CV. Returns per-fold and aggregate metrics.

    Args:
        use_sample_weight: If True, compute balanced sample weights and pass
            to clf.fit() via sample_weight kwarg (for XGBoost).
    """
    genome_names = list(genome_data.keys())
    all_y_true = []
    all_y_pred = []
    fold_results = {}

    for test_genome in genome_names:
        train_genomes = [g for g in genome_names if g != test_genome]

        X_train = np.concatenate([genome_data[g]["features"] for g in train_genomes])
        y_train = np.concatenate([genome_data[g]["labels"] for g in train_genomes])
        X_test = genome_data[test_genome]["features"]
        y_test = genome_data[test_genome]["labels"]

        # Standardize features
        scaler = StandardScaler()
        X_train = scaler.fit_transform(X_train)
        X_test = scaler.transform(X_test)

        clf = clf_factory()
        fit_kwargs = {}
        if use_sample_weight:
            fit_kwargs["sample_weight"] = compute_sample_weight("balanced", y_train)
        clf.fit(X_train, y_train, **fit_kwargs)
        y_pred = clf.predict(X_test)

        prec, rec, f1, sup = precision_recall_fscore_support(
            y_test, y_pred, labels=list(range(5)), zero_division=0
        )
        macro_f1 = float(f1_score(y_test, y_pred, average="macro", zero_division=0))
        cm = confusion_matrix(y_test, y_pred, labels=list(range(5)))

        fold_results[test_genome] = {
            "per_class": {
                CLASS_NAMES[c]: {
                    "precision": float(prec[c]),
                    "recall": float(rec[c]),
                    "f1": float(f1[c]),
                    "support": int(sup[c]),
                }
                for c in range(5)
            },
            "macro_f1": macro_f1,
            "confusion_matrix": cm.tolist(),
            "n_train": len(y_train),
            "n_test": len(y_test),
        }

        all_y_true.append(y_test)
        all_y_pred.append(y_pred)

        logging.info(
            "  %s fold: macro_f1=%.3f, n_test=%d",
            test_genome, macro_f1, len(y_test),
        )

    # Aggregate across folds
    y_true_all = np.concatenate(all_y_true)
    y_pred_all = np.concatenate(all_y_pred)
    prec, rec, f1, sup = precision_recall_fscore_support(
        y_true_all, y_pred_all, labels=list(range(5)), zero_division=0
    )
    macro_f1 = float(f1_score(y_true_all, y_pred_all, average="macro", zero_division=0))
    cm = confusion_matrix(y_true_all, y_pred_all, labels=list(range(5)))

    return {
        "classifier": clf_name,
        "folds": fold_results,
        "aggregate": {
            "per_class": {
                CLASS_NAMES[c]: {
                    "precision": float(prec[c]),
                    "recall": float(rec[c]),
                    "f1": float(f1[c]),
                    "support": int(sup[c]),
                }
                for c in range(5)
            },
            "macro_f1": macro_f1,
            "confusion_matrix": cm.tolist(),
        },
    }


def per_layer_importance(
    genome_data: dict[str, dict],
) -> dict:
    """
    Train a logistic regression on each layer's 8-dim vector alone.
    Returns per-layer macro F1 to show which layers matter.
    """
    genome_names = list(genome_data.keys())
    num_layers = 12
    layer_scores = {}

    for layer_idx in range(num_layers):
        all_y_true = []
        all_y_pred = []

        for test_genome in genome_names:
            train_genomes = [g for g in genome_names if g != test_genome]

            X_train = np.concatenate([
                genome_data[g]["full_probs_by_layer"][layer_idx]
                for g in train_genomes
            ]).astype(np.float32)
            y_train = np.concatenate([genome_data[g]["labels"] for g in train_genomes])
            X_test = genome_data[test_genome]["full_probs_by_layer"][layer_idx].astype(np.float32)
            y_test = genome_data[test_genome]["labels"]

            scaler = StandardScaler()
            X_train = scaler.fit_transform(X_train)
            X_test = scaler.transform(X_test)

            clf = LogisticRegression(
                max_iter=2000, class_weight="balanced", solver="lbfgs", n_jobs=4,
            )
            clf.fit(X_train, y_train)
            y_pred = clf.predict(X_test)

            all_y_true.append(y_test)
            all_y_pred.append(y_pred)

        y_true_cat = np.concatenate(all_y_true)
        y_pred_cat = np.concatenate(all_y_pred)
        macro_f1 = float(f1_score(y_true_cat, y_pred_cat, average="macro", zero_division=0))

        prec, rec, f1, sup = precision_recall_fscore_support(
            y_true_cat, y_pred_cat, labels=list(range(5)), zero_division=0
        )
        layer_scores[f"layer_{layer_idx}"] = {
            "macro_f1": macro_f1,
            "per_class_f1": {CLASS_NAMES[c]: float(f1[c]) for c in range(5)},
        }
        logging.info("  Layer %2d: macro_f1=%.3f", layer_idx, macro_f1)

    return layer_scores


def within_gene_consistency(genome_data: dict[str, dict]) -> dict:
    """
    Measure routing consistency within functional elements.

    For each genome, group consecutive tokens with the same label and contig
    into 'genes' (contiguous runs). Compute mean pairwise cosine similarity
    of 96-dim routing vectors within each gene, then average across genes
    per class. Compare to between-gene similarity (random pairs of same class).
    """
    results = {}

    for genome_name, gdata in genome_data.items():
        features = gdata["features"]  # (N, 96)
        labels = gdata["labels"]
        contig_ids = gdata["contig_ids"]

        if contig_ids is None:
            logging.warning("No contig_ids for %s, skipping consistency", genome_name)
            continue

        # Identify contiguous runs (genes) by label + contig
        n = len(labels)
        gene_boundaries = [0]
        for i in range(1, n):
            if labels[i] != labels[i - 1] or contig_ids[i] != contig_ids[i - 1]:
                gene_boundaries.append(i)
        gene_boundaries.append(n)

        # Compute within-gene cosine similarity for each class
        class_within_sims = {c: [] for c in range(5)}
        class_gene_sizes = {c: [] for c in range(5)}

        for gi in range(len(gene_boundaries) - 1):
            start = gene_boundaries[gi]
            end = gene_boundaries[gi + 1]
            gene_len = end - start
            c = int(labels[start])

            if gene_len < 2:
                continue

            # Sample if gene is very large (CDS can be thousands of tokens)
            if gene_len > 50:
                idx = np.random.RandomState(gi).choice(gene_len, 50, replace=False)
                vecs = features[start + idx]
            else:
                vecs = features[start:end]

            # Cosine similarity matrix
            norms = np.linalg.norm(vecs, axis=1, keepdims=True).clip(min=1e-8)
            vecs_normed = vecs / norms
            cos_sim = vecs_normed @ vecs_normed.T
            # Upper triangle (exclude diagonal)
            triu_idx = np.triu_indices(len(vecs), k=1)
            mean_sim = float(cos_sim[triu_idx].mean())

            class_within_sims[c].append(mean_sim)
            class_gene_sizes[c].append(gene_len)

        # Between-gene similarity: random pairs of tokens from same class
        class_between_sims = {}
        rng = np.random.RandomState(42)
        for c in range(5):
            c_mask = labels == c
            c_count = int(c_mask.sum())
            if c_count < 10:
                class_between_sims[c] = None
                continue
            c_idx = np.where(c_mask)[0]
            n_pairs = min(5000, c_count * (c_count - 1) // 2)
            pairs_a = rng.choice(c_idx, n_pairs)
            pairs_b = rng.choice(c_idx, n_pairs)
            va = features[pairs_a]
            vb = features[pairs_b]
            na = np.linalg.norm(va, axis=1, keepdims=True).clip(min=1e-8)
            nb = np.linalg.norm(vb, axis=1, keepdims=True).clip(min=1e-8)
            cos = ((va / na) * (vb / nb)).sum(axis=1)
            class_between_sims[c] = float(cos.mean())

        results[genome_name] = {
            CLASS_NAMES[c]: {
                "within_gene_cosine_mean": float(np.mean(class_within_sims[c]))
                if class_within_sims[c] else None,
                "within_gene_cosine_std": float(np.std(class_within_sims[c]))
                if class_within_sims[c] else None,
                "between_gene_cosine_mean": class_between_sims.get(c),
                "n_genes": len(class_within_sims[c]),
                "mean_gene_size_tokens": float(np.mean(class_gene_sizes[c]))
                if class_gene_sizes[c] else None,
            }
            for c in range(5)
        }

    return results


def main():
    parser = argparse.ArgumentParser(description="Classify tokens by MoE routing fingerprint")
    parser.add_argument("--model", required=True, help="Model label (moe_upcycled or moe_scratch)")
    parser.add_argument(
        "--results-dir", required=True,
        help="Base specialization results dir (e.g. experiments/results/main/specialization)",
    )
    parser.add_argument(
        "--output-dir", required=True,
        help="Output directory for classification results",
    )
    args = parser.parse_args()

    annotation_dir = os.path.join(args.results_dir, args.model, "annotation")
    os.makedirs(args.output_dir, exist_ok=True)

    # Load all genomes
    logging.info("Loading per-token routing data for %s...", args.model)
    genome_data = {}
    for genome in GENOMES:
        npz_path = os.path.join(annotation_dir, f"{genome}_per_token.npz")
        if not os.path.exists(npz_path):
            logging.warning("Missing %s, skipping", npz_path)
            continue
        genome_data[genome] = load_genome_data(npz_path)
        n = len(genome_data[genome]["labels"])
        logging.info("  %s: %d kept tokens", genome, n)

    if len(genome_data) < 2:
        logging.error("Need at least 2 genomes for cross-validation")
        return

    # --- 1. Leave-one-genome-out classification ---
    logging.info("=== Logistic Regression (leave-one-genome-out) ===")
    lr_results = leave_one_genome_out_cv(
        genome_data,
        lambda: LogisticRegression(
            max_iter=3000, class_weight="balanced", solver="lbfgs", n_jobs=4,
        ),
        "logistic_regression",
    )
    logging.info("LR aggregate macro_f1: %.3f", lr_results["aggregate"]["macro_f1"])

    logging.info("=== XGBoost (leave-one-genome-out) ===")
    xgb_results = leave_one_genome_out_cv(
        genome_data,
        lambda: xgb.XGBClassifier(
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
        ),
        "xgboost",
        use_sample_weight=True,
    )
    logging.info("XGBoost aggregate macro_f1: %.3f", xgb_results["aggregate"]["macro_f1"])

    # --- 2. Per-layer importance ---
    logging.info("=== Per-layer importance (LR on each layer's 8-dim vector) ===")
    layer_importance = per_layer_importance(genome_data)

    # --- 3. Within-gene routing consistency ---
    logging.info("=== Within-gene routing consistency ===")
    consistency = within_gene_consistency(genome_data)

    # --- Save results ---
    output = {
        "model": args.model,
        "genomes": list(genome_data.keys()),
        "feature_dim": 96,
        "n_layers": 12,
        "n_experts": 8,
        "class_names": CLASS_NAMES,
        "classification": {
            "logistic_regression": lr_results,
            "xgboost": xgb_results,
        },
        "per_layer_importance": layer_importance,
        "within_gene_consistency": consistency,
    }

    out_path = os.path.join(args.output_dir, f"classify_routing_{args.model}.json")
    with open(out_path, "w") as f:
        json.dump(output, f, indent=2)
    logging.info("Results saved to %s", out_path)

    # --- Print summary ---
    print("\n" + "=" * 70)
    print(f"Routing Classification Summary — {args.model}")
    print("=" * 70)

    for clf_name in ["logistic_regression", "xgboost"]:
        agg = output["classification"][clf_name]["aggregate"]
        print(f"\n{clf_name} (aggregate across 5 folds):")
        print(f"  Macro F1: {agg['macro_f1']:.3f}")
        print(f"  {'Class':>12s}  {'Prec':>6s}  {'Rec':>6s}  {'F1':>6s}  {'Support':>8s}")
        for c in CLASS_NAMES:
            m = agg["per_class"][c]
            print(f"  {c:>12s}  {m['precision']:6.3f}  {m['recall']:6.3f}  {m['f1']:6.3f}  {m['support']:8d}")

    print(f"\nPer-layer importance (macro F1 using single layer):")
    for l in range(12):
        s = layer_importance[f"layer_{l}"]
        print(f"  Layer {l:2d}: {s['macro_f1']:.3f}")

    print(f"\nWithin-gene consistency (mean cosine similarity):")
    for genome in genome_data:
        print(f"  {genome}:")
        for c in CLASS_NAMES:
            m = consistency.get(genome, {}).get(c, {})
            within = m.get("within_gene_cosine_mean")
            between = m.get("between_gene_cosine_mean")
            n_genes = m.get("n_genes", 0)
            if within is not None:
                gap = (within - between) if between is not None else None
                gap_str = f"  gap={gap:+.3f}" if gap is not None else ""
                btwn_str = f"{between:.3f}" if between is not None else "N/A"
                print(f"    {c:>12s}: within={within:.3f}  between={btwn_str:>5s}  n_genes={n_genes}{gap_str}")


if __name__ == "__main__":
    main()
