#!/usr/bin/env python3
"""
Downstream evaluation via frozen embeddings + linear probes on GUE benchmark tasks.

Protocol (follows Nucleotide Transformer & DNABERT-2 conventions):
  1. Load model (dense HF or MoE NeMo) with frozen weights
  2. For each GUE task: tokenize sequences, extract last-layer hidden states,
     mean-pool over non-padding/non-special tokens
  3. Train logistic regression on train embeddings, evaluate on test set
  4. Report MCC (primary), F1, accuracy per task

Supports both:
  - Dense HuggingFace models (GO-100M, GO-500M, GO-4B) via --model
  - MoE NeMo/Megatron checkpoints via --checkpoint + --config
"""

import argparse
import json
import logging
import os
import time

import numpy as np
import torch
from datasets import load_dataset
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, matthews_corrcoef
from sklearn.preprocessing import StandardScaler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

# ---------------------------------------------------------------------------
# Task definitions
# ---------------------------------------------------------------------------

TASKS = {
    "prom_300_all": {
        "dataset": "leannmlindsey/GUE",
        "config": "prom_300_all",
        "num_classes": 2,
        "description": "Promoter detection (300bp, binary)",
    },
    "splice": {
        "dataset": "leannmlindsey/GUE",
        "config": "splice_reconstructed",
        "num_classes": 3,
        "description": "Splice site prediction (400bp, 3-class)",
    },
    "H3K4me3": {
        "dataset": "leannmlindsey/GUE",
        "config": "emp_H3K4me3",
        "num_classes": 2,
        "description": "Histone mark H3K4me3 (500bp, binary)",
    },
    "covid": {
        "dataset": "leannmlindsey/GUE",
        "config": "virus_covid",
        "num_classes": 9,
        "description": "COVID variant classification (1000bp, 9-class)",
    },
}


# ---------------------------------------------------------------------------
# Embedding extraction
# ---------------------------------------------------------------------------


def extract_embeddings_dense(model, tokenizer, sequences, batch_size, max_length, device):
    """Extract mean-pooled last-layer embeddings from a HuggingFace dense model."""
    all_embeds = []

    for start in range(0, len(sequences), batch_size):
        batch_seqs = sequences[start : start + batch_size]
        encoded = tokenizer(
            batch_seqs,
            max_length=max_length,
            truncation=True,
            padding="max_length",
            return_tensors="pt",
        )
        input_ids = encoded["input_ids"].to(device)
        attention_mask = encoded["attention_mask"].to(device)

        with torch.no_grad():
            outputs = model(input_ids=input_ids, attention_mask=attention_mask, output_hidden_states=True)

        # Last hidden state: (batch, seq_len, hidden)
        hidden = outputs.hidden_states[-1]

        # Mask out special tokens ([CLS]=1, [SEP]=2, [PAD]=3) and mean pool
        special_ids = {tokenizer.cls_token_id, tokenizer.sep_token_id, tokenizer.pad_token_id}
        special_ids.discard(None)
        token_mask = attention_mask.clone()
        for sid in special_ids:
            token_mask = token_mask & (input_ids != sid)
        token_mask = token_mask.unsqueeze(-1).float()  # (batch, seq, 1)

        # Mean pool over non-special tokens
        summed = (hidden * token_mask).sum(dim=1)
        counts = token_mask.sum(dim=1).clamp(min=1)
        pooled = summed / counts  # (batch, hidden)

        all_embeds.append(pooled.cpu().float().numpy())

        if (start // batch_size + 1) % 50 == 0:
            logging.info("  Embedded %d/%d sequences", start + len(batch_seqs), len(sequences))

    return np.concatenate(all_embeds, axis=0)


def extract_embeddings_moe(model, tokenizer, sequences, batch_size, max_length, device):
    """Extract mean-pooled last-layer embeddings from a Megatron MoE model.

    Uses a forward hook on decoder.final_layernorm to capture hidden states.
    """
    mc = model.module if hasattr(model, "module") else model

    captured = {}

    def hook_fn(module, inp, outp):
        # final_layernorm output is the last hidden state before the LM head
        captured["hidden"] = outp.detach()

    handle = mc.decoder.final_layernorm.register_forward_hook(hook_fn)

    special_ids = set()
    cls_id = tokenizer.cls_token_id if hasattr(tokenizer, "cls_token_id") else None
    sep_id = tokenizer.sep_token_id if hasattr(tokenizer, "sep_token_id") else None
    pad_id = tokenizer.pad_token_id if hasattr(tokenizer, "pad_token_id") else None
    for sid in [cls_id, sep_id, pad_id]:
        if sid is not None:
            special_ids.add(sid)

    all_embeds = []
    try:
        for start in range(0, len(sequences), batch_size):
            batch_seqs = sequences[start : start + batch_size]
            encoded = tokenizer(
                batch_seqs,
                max_length=max_length,
                truncation=True,
                padding="max_length",
                return_tensors="pt",
            )
            input_ids = encoded["input_ids"].to(device)
            position_ids = torch.arange(input_ids.shape[1], device=device).unsqueeze(0).expand_as(input_ids)

            with torch.no_grad():
                mc.forward(input_ids=input_ids, position_ids=position_ids, attention_mask=None)

            # Megatron uses (seq_len, batch, hidden) layout
            hidden = captured["hidden"].transpose(0, 1)  # → (batch, seq_len, hidden)

            # Build mask: non-padding, non-special tokens
            attention_mask = encoded["attention_mask"].to(device)
            token_mask = attention_mask.clone()
            for sid in special_ids:
                token_mask = token_mask & (input_ids != sid)
            token_mask = token_mask.unsqueeze(-1).float()

            summed = (hidden * token_mask).sum(dim=1)
            counts = token_mask.sum(dim=1).clamp(min=1)
            pooled = summed / counts

            all_embeds.append(pooled.cpu().float().numpy())

            if (start // batch_size + 1) % 50 == 0:
                logging.info("  Embedded %d/%d sequences", start + len(batch_seqs), len(sequences))
    finally:
        handle.remove()

    return np.concatenate(all_embeds, axis=0)


# ---------------------------------------------------------------------------
# Probing
# ---------------------------------------------------------------------------


def run_probe(X_train, y_train, X_test, y_test, num_classes):
    """Train logistic regression probe and evaluate."""
    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)
    X_test_s = scaler.transform(X_test)

    clf = LogisticRegression(
        max_iter=5000,
        solver="lbfgs",
        n_jobs=-1,
        C=1.0,
    )
    clf.fit(X_train_s, y_train)
    y_pred = clf.predict(X_test_s)

    mcc = matthews_corrcoef(y_test, y_pred)
    f1 = f1_score(y_test, y_pred, average="weighted")
    acc = accuracy_score(y_test, y_pred)

    return {"mcc": round(mcc, 4), "f1": round(f1, 4), "accuracy": round(acc, 4)}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser(description="GUE downstream probing evaluation")
    # Model specification (mutually exclusive groups)
    parser.add_argument("--model", type=str, help="HuggingFace model path (dense)")
    parser.add_argument("--checkpoint", type=str, help="MoE checkpoint path")
    parser.add_argument("--config", type=str, help="MoE YAML config path")
    parser.add_argument("--tokenizer", type=str, default="DOEJGI/GenomeOcean-4B")
    # Task selection
    parser.add_argument(
        "--tasks",
        type=str,
        nargs="+",
        default=list(TASKS.keys()),
        choices=list(TASKS.keys()),
        help="GUE tasks to evaluate",
    )
    # Processing
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--seq-length", type=int, default=1024)
    parser.add_argument("--device", type=str, default="cuda")
    # Output
    parser.add_argument("--output-dir", type=str, required=True)
    parser.add_argument("--model-name", type=str, default="model", help="Label for output files")

    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    # Determine model type and load
    if args.model:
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
    logging.info("Model loaded on %s", device)

    # Run evaluation for each task
    results = {}
    for task_name in args.tasks:
        task_info = TASKS[task_name]
        logging.info("=" * 60)
        logging.info("Task: %s — %s", task_name, task_info["description"])

        # Load dataset
        t0 = time.time()
        ds = load_dataset(task_info["dataset"], task_info["config"], trust_remote_code=True)
        train_seqs = ds["train"]["sequence"]
        train_labels = np.array(ds["train"]["label"])
        test_seqs = ds["test"]["sequence"]
        test_labels = np.array(ds["test"]["label"])
        logging.info("  Loaded %d train, %d test sequences (%.1fs)", len(train_seqs), len(test_seqs), time.time() - t0)

        # Extract embeddings
        t0 = time.time()
        logging.info("  Extracting train embeddings...")
        X_train = extract_fn(model, tokenizer, train_seqs, args.batch_size, args.seq_length, device)
        logging.info("  Extracting test embeddings...")
        X_test = extract_fn(model, tokenizer, test_seqs, args.batch_size, args.seq_length, device)
        embed_time = time.time() - t0
        logging.info("  Embeddings: train %s, test %s (%.1fs)", X_train.shape, X_test.shape, embed_time)

        # Train and evaluate probe
        t0 = time.time()
        metrics = run_probe(X_train, train_labels, X_test, test_labels, task_info["num_classes"])
        probe_time = time.time() - t0
        logging.info("  MCC=%.4f  F1=%.4f  Acc=%.4f (probe %.1fs)", metrics["mcc"], metrics["f1"], metrics["accuracy"], probe_time)

        results[task_name] = {
            "task": task_name,
            "description": task_info["description"],
            "num_classes": task_info["num_classes"],
            "train_size": len(train_seqs),
            "test_size": len(test_seqs),
            "embedding_dim": int(X_train.shape[1]),
            "embed_time_s": round(embed_time, 1),
            "probe_time_s": round(probe_time, 1),
            **metrics,
        }

    # Summary
    logging.info("=" * 60)
    logging.info("SUMMARY for %s:", model_label)
    logging.info("%-15s %8s %8s %8s", "Task", "MCC", "F1", "Accuracy")
    for task_name, r in results.items():
        logging.info("%-15s %8.4f %8.4f %8.4f", task_name, r["mcc"], r["f1"], r["accuracy"])

    # Save results
    output = {
        "model_name": model_label,
        "model_path": args.model or args.checkpoint,
        "tasks": results,
    }
    out_path = os.path.join(args.output_dir, f"{model_label}.json")
    with open(out_path, "w") as f:
        json.dump(output, f, indent=2)
    logging.info("Results saved to %s", out_path)


if __name__ == "__main__":
    main()
