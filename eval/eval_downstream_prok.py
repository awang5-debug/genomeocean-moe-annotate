#!/usr/bin/env python3
"""
Prokaryotic downstream evaluation via frozen embeddings + linear probes.

Uses the Prokaryotic Gener Tasks benchmark (GenerTeam/prokaryotic-gener-tasks)
for in-domain evaluation of prokaryotic genomic foundation models.

Tasks:
  - drug_resistance: Antibiotic resistance prediction (binary, CARD)
  - gene_classification: Bacterial gene type classification (multi-class)
  - taxonomic_random: Taxonomic classification from random fragments
  - fitness_LB20C: Gene fitness prediction under standard conditions (regression)

Protocol matches eval_downstream.py (GUE):
  1. Load model (dense HF or MoE NeMo) with frozen weights
  2. Tokenize, extract last-layer hidden states, mean-pool
  3. Train linear probe on train embeddings, evaluate on test set
  4. Report MCC/F1/accuracy (classification) or Spearman rho (regression)
"""

import argparse
import json
import logging
import os
import time

import numpy as np
import torch
from datasets import load_dataset
from scipy.stats import spearmanr
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import accuracy_score, f1_score, matthews_corrcoef
from sklearn.preprocessing import LabelEncoder, StandardScaler

from eval_downstream import (
    extract_embeddings_dense,
    extract_embeddings_moe,
    extract_features_moe,
    run_per_expert_probe,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

# ---------------------------------------------------------------------------
# Task definitions
# ---------------------------------------------------------------------------

TASKS = {
    "drug_resistance": {
        "dataset": "GenerTeam/prokaryotic-gener-tasks",
        "config": "drug_resistence_prediction",
        "task_type": "classification",
        "label_col": "label",
        "description": "Antibiotic resistance prediction (binary, CARD)",
    },
    "gene_classification": {
        "dataset": "GenerTeam/prokaryotic-gener-tasks",
        "config": "gene_classification_bacteria",
        "task_type": "classification",
        "label_col": "label",
        "description": "Bacterial gene type classification (multi-class)",
    },
    "taxonomic_random": {
        "dataset": "GenerTeam/prokaryotic-gener-tasks",
        "config": "taxonomic_classification_random_fragment",
        "task_type": "classification",
        "label_col": "label_1",
        "description": "Taxonomic classification from random fragments (broadest level)",
    },
    "fitness_LB20C": {
        "dataset": "GenerTeam/prokaryotic-gener-tasks",
        "config": "fitness_prediction_LB-20C",
        "task_type": "regression",
        "label_col": "label",
        "description": "Gene fitness prediction (LB 20C, regression)",
    },
}

DEFAULT_TASKS = ["drug_resistance", "gene_classification", "taxonomic_random"]

# ---------------------------------------------------------------------------
# Probing
# ---------------------------------------------------------------------------


def run_classification_probe(X_train, y_train, X_test, y_test):
    """Train logistic regression probe and evaluate."""
    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)
    X_test_s = scaler.transform(X_test)

    clf = LogisticRegression(max_iter=5000, solver="lbfgs", n_jobs=-1, C=1.0)
    clf.fit(X_train_s, y_train)
    y_pred = clf.predict(X_test_s)

    num_classes = len(set(y_test))
    mcc = matthews_corrcoef(y_test, y_pred)
    f1 = f1_score(y_test, y_pred, average="weighted")
    acc = accuracy_score(y_test, y_pred)

    return {
        "mcc": round(mcc, 4),
        "f1": round(f1, 4),
        "accuracy": round(acc, 4),
        "num_classes": num_classes,
    }


def run_regression_probe(X_train, y_train, X_test, y_test):
    """Train Ridge regression probe and evaluate with Spearman rho."""
    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)
    X_test_s = scaler.transform(X_test)

    reg = Ridge(alpha=1.0)
    reg.fit(X_train_s, y_train)
    y_pred = reg.predict(X_test_s)

    rho, pval = spearmanr(y_test, y_pred)

    return {
        "spearman_rho": round(float(rho), 4),
        "spearman_pval": float(pval),
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser(
        description="Prokaryotic downstream probing (Prokaryotic Gener Tasks)"
    )
    parser.add_argument("--model", type=str, help="HuggingFace model path (dense)")
    parser.add_argument("--checkpoint", type=str, help="MoE checkpoint path")
    parser.add_argument("--config", type=str, help="MoE YAML config path")
    parser.add_argument("--tokenizer", type=str, default="DOEJGI/GenomeOcean-4B")
    parser.add_argument(
        "--tasks",
        type=str,
        nargs="+",
        default=DEFAULT_TASKS,
        choices=list(TASKS.keys()),
        help="Tasks to evaluate (default: 3 classification tasks)",
    )
    parser.add_argument(
        "--probe-mode",
        type=str,
        default="embedding",
        choices=["embedding", "routing_concat", "routing_only", "per_expert"],
        help="Probe input features: embedding (default), routing_concat, routing_only, per_expert",
    )
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--seq-length", type=int, default=1024)
    parser.add_argument("--device", type=str, default="cuda")
    parser.add_argument("--output-dir", type=str, required=True)
    parser.add_argument("--model-name", type=str, default="model")

    args = parser.parse_args()
    os.makedirs(args.output_dir, exist_ok=True)

    # Load model
    if args.model:
        if args.probe_mode != "embedding":
            parser.error("--probe-mode routing_concat/routing_only/per_expert requires MoE model (--checkpoint)")
        logging.info("Loading dense model from %s", args.model)
        from eval_utils import load_dense_model

        model, tokenizer = load_dense_model(args)
        extract_fn = extract_embeddings_dense
        model_label = args.model_name or os.path.basename(args.model)
    elif args.checkpoint:
        if not args.config:
            parser.error("--config is required for MoE models")
        logging.info("Loading MoE model from %s", args.checkpoint)
        from eval_utils import init_distributed, init_parallel_state, load_moe_model

        init_distributed()
        init_parallel_state()
        model, tokenizer = load_moe_model(args)
        extract_fn = extract_embeddings_moe
        model_label = args.model_name or "moe"
    else:
        parser.error("Either --model (dense) or --checkpoint + --config (MoE) required")

    device = next(model.parameters()).device
    logging.info("Model loaded on %s (probe_mode=%s)", device, args.probe_mode)

    # Run evaluation for each task
    results = {}
    for task_name in args.tasks:
        task_info = TASKS[task_name]
        logging.info("=" * 60)
        logging.info("Task: %s — %s", task_name, task_info["description"])

        # Load dataset
        t0 = time.time()
        ds = load_dataset(
            task_info["dataset"], task_info["config"], trust_remote_code=True
        )

        label_col = task_info["label_col"]
        train_seqs = ds["train"]["sequence"]
        test_seqs = ds["test"]["sequence"]
        train_labels = np.array(ds["train"][label_col])
        test_labels = np.array(ds["test"][label_col])

        # Encode string labels to integers if needed
        if task_info["task_type"] == "classification" and train_labels.dtype.kind in (
            "U",
            "S",
            "O",
        ):
            le = LabelEncoder()
            le.fit(np.concatenate([train_labels, test_labels]))
            train_labels = le.transform(train_labels)
            test_labels = le.transform(test_labels)
            logging.info("  Encoded %d label classes", len(le.classes_))

        # Cast regression labels to float
        if task_info["task_type"] == "regression":
            train_labels = train_labels.astype(np.float64)
            test_labels = test_labels.astype(np.float64)

        logging.info(
            "  Loaded %d train, %d test sequences (%.1fs)",
            len(train_seqs),
            len(test_seqs),
            time.time() - t0,
        )

        # Check probe mode compatibility with task type
        if args.probe_mode == "per_expert" and task_info["task_type"] == "regression":
            logging.warning("  per_expert probe not supported for regression; falling back to embedding")
            probe_mode_task = "embedding"
        else:
            probe_mode_task = args.probe_mode

        # Extract features
        t0 = time.time()
        if probe_mode_task == "embedding":
            logging.info("  Extracting embeddings...")
            X_train = extract_fn(
                model, tokenizer, train_seqs, args.batch_size, args.seq_length, device
            )
            X_test = extract_fn(
                model, tokenizer, test_seqs, args.batch_size, args.seq_length, device
            )
            dom_train = dom_test = None
        else:
            logging.info("  Extracting embeddings + routing (mode=%s)...", probe_mode_task)
            emb_train, route_train, dom_train = extract_features_moe(
                model, tokenizer, train_seqs, args.batch_size, args.seq_length, device,
            )
            emb_test, route_test, dom_test = extract_features_moe(
                model, tokenizer, test_seqs, args.batch_size, args.seq_length, device,
            )
            if probe_mode_task == "routing_concat":
                X_train = np.concatenate([emb_train, route_train], axis=1)
                X_test = np.concatenate([emb_test, route_test], axis=1)
            elif probe_mode_task == "routing_only":
                X_train, X_test = route_train, route_test
            else:  # per_expert
                X_train, X_test = emb_train, emb_test
        embed_time = time.time() - t0
        logging.info(
            "  Features: train %s, test %s (%.1fs)",
            X_train.shape,
            X_test.shape,
            embed_time,
        )

        # Train and evaluate probe
        t0 = time.time()
        if probe_mode_task == "per_expert":
            num_classes = len(set(test_labels))
            logging.info("  Dominant expert distribution (train): %s",
                         dict(zip(*np.unique(dom_train, return_counts=True))))
            metrics = run_per_expert_probe(
                X_train, train_labels, dom_train, X_test, test_labels, dom_test, num_classes,
            )
            probe_time = time.time() - t0
            logging.info("  Aggregated MCC=%.4f  F1=%.4f  Acc=%.4f (probe %.1fs)",
                         metrics["mcc"], metrics["f1"], metrics["accuracy"], probe_time)
            for eid, d in sorted(metrics.get("per_expert", {}).items()):
                logging.info("    Expert %s: MCC=%.4f Acc=%.4f (n_train=%d, n_test=%d)",
                             eid, d["mcc"], d["accuracy"], d["n_train"], d["n_test"])
        elif task_info["task_type"] == "classification":
            metrics = run_classification_probe(
                X_train, train_labels, X_test, test_labels
            )
            logging.info(
                "  MCC=%.4f  F1=%.4f  Acc=%.4f",
                metrics["mcc"],
                metrics["f1"],
                metrics["accuracy"],
            )
        else:
            metrics = run_regression_probe(X_train, train_labels, X_test, test_labels)
            logging.info(
                "  Spearman rho=%.4f  (p=%.2e)",
                metrics["spearman_rho"],
                metrics["spearman_pval"],
            )
        probe_time = time.time() - t0

        results[task_name] = {
            "task": task_name,
            "description": task_info["description"],
            "task_type": task_info["task_type"],
            "train_size": len(train_seqs),
            "test_size": len(test_seqs),
            "feature_dim": int(X_train.shape[1]),
            "embed_time_s": round(embed_time, 1),
            "probe_time_s": round(probe_time, 1),
            **metrics,
        }

    # Summary
    logging.info("=" * 60)
    logging.info("SUMMARY for %s (probe_mode=%s):", model_label, args.probe_mode)
    for task_name, r in results.items():
        if r["task_type"] == "classification":
            logging.info(
                "  %-20s MCC=%.4f  F1=%.4f  Acc=%.4f",
                task_name,
                r["mcc"],
                r["f1"],
                r["accuracy"],
            )
        else:
            logging.info(
                "  %-20s Spearman rho=%.4f", task_name, r["spearman_rho"]
            )

    # Save results
    output = {
        "model_name": model_label,
        "model_path": args.model or args.checkpoint,
        "probe_mode": args.probe_mode,
        "benchmark": "prokaryotic_gener_tasks",
        "tasks": results,
    }
    suffix = f"_{args.probe_mode}" if args.probe_mode != "embedding" else ""
    out_path = os.path.join(args.output_dir, f"{model_label}{suffix}.json")
    with open(out_path, "w") as f:
        json.dump(output, f, indent=2)
    logging.info("Results saved to %s", out_path)


if __name__ == "__main__":
    main()
