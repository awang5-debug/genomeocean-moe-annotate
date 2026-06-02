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

Probe modes (--probe-mode):
  - embedding:       Standard frozen embeddings (default)
  - routing_concat:  Embeddings + mean router logits concatenated
  - routing_only:    Mean router logits only (no embeddings)
  - per_expert:      Separate linear probe per dominant expert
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


def extract_features_moe(model, tokenizer, sequences, batch_size, max_length, device):
    """Extract embeddings + per-sequence routing vectors from MoE model.

    Captures both final-layer hidden states and router softmax probabilities
    at all layers in a single forward pass.

    Returns:
        embeddings: np.ndarray (N, hidden_size) - mean-pooled last-layer hidden states
        routing: np.ndarray (N, num_layers * num_experts) - mean routing probabilities
        dominant_experts: np.ndarray (N,) int - dominant expert index per sequence
    """
    mc = model.module if hasattr(model, "module") else model
    cfg = mc.config if hasattr(mc, "config") else model.config
    num_layers = cfg.num_layers
    num_experts = cfg.num_moe_experts

    # Hook for hidden states from final layernorm
    captured = {}

    def hidden_hook(module, inp, outp):
        captured["hidden"] = outp.detach()

    handle_hidden = mc.decoder.final_layernorm.register_forward_hook(hidden_hook)

    # Hooks for router outputs at each layer
    router_captured = {}

    def make_router_hook(layer_idx):
        def hook(module, inp, outp):
            if isinstance(outp, tuple) and len(outp) >= 2:
                probs = outp[0]
                if isinstance(probs, torch.Tensor) and probs.dim() == 2 and probs.shape[-1] == num_experts:
                    router_captured[layer_idx] = probs.float().detach()
                    return
            # Fallback: compute full softmax from gating weights
            if hasattr(module, "gating"):
                hidden_in = inp[0] if isinstance(inp, tuple) else inp
                if isinstance(hidden_in, torch.Tensor):
                    logits = module.gating(hidden_in.reshape(-1, hidden_in.shape[-1]))
                    router_captured[layer_idx] = torch.softmax(logits.float(), dim=-1).detach()
        return hook

    router_handles = []
    for i, layer in enumerate(mc.decoder.layers):
        if hasattr(layer, "mlp") and hasattr(layer.mlp, "router"):
            router_handles.append(layer.mlp.router.register_forward_hook(make_router_hook(i)))

    special_ids = set()
    for sid in [getattr(tokenizer, "cls_token_id", None),
                getattr(tokenizer, "sep_token_id", None),
                getattr(tokenizer, "pad_token_id", None)]:
        if sid is not None:
            special_ids.add(sid)

    all_embeds = []
    all_routing = []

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

            router_captured.clear()

            with torch.no_grad():
                mc.forward(input_ids=input_ids, position_ids=position_ids, attention_mask=None)

            B, S = input_ids.shape

            # Hidden states: Megatron (seq, batch, hidden) -> (batch, seq, hidden)
            hidden = captured["hidden"].transpose(0, 1)

            # Build token mask (exclude special + padding tokens)
            attention_mask = encoded["attention_mask"].to(device)
            token_mask = attention_mask.clone()
            for sid in special_ids:
                token_mask = token_mask & (input_ids != sid)
            mask_float = token_mask.unsqueeze(-1).float()  # (B, S, 1)

            # Mean-pool embeddings
            summed = (hidden * mask_float).sum(dim=1)
            counts = mask_float.sum(dim=1).clamp(min=1)
            pooled = summed / counts
            all_embeds.append(pooled.cpu().float().numpy())

            # Mean-pool routing probabilities at each layer
            routing_parts = []
            for layer_idx in range(num_layers):
                if layer_idx in router_captured:
                    # Router output: (B*S, num_experts) -> (B, S, num_experts)
                    rp = router_captured[layer_idx].reshape(B, S, num_experts)
                    mask_r = token_mask.unsqueeze(-1).float()
                    rp_pooled = (rp * mask_r).sum(dim=1) / mask_r.sum(dim=1).clamp(min=1)
                    routing_parts.append(rp_pooled.cpu().float().numpy())
                else:
                    routing_parts.append(np.zeros((B, num_experts), dtype=np.float32))
            # Concatenate across layers: (B, num_layers * num_experts)
            all_routing.append(np.concatenate(routing_parts, axis=1))

            if (start // batch_size + 1) % 50 == 0:
                logging.info("  Embedded %d/%d sequences", start + len(batch_seqs), len(sequences))
    finally:
        handle_hidden.remove()
        for h in router_handles:
            h.remove()

    embeddings = np.concatenate(all_embeds, axis=0)
    routing = np.concatenate(all_routing, axis=0)

    # Dominant expert: sum routing weight across layers, take argmax
    N = routing.shape[0]
    expert_weights = routing.reshape(N, num_layers, num_experts).sum(axis=1)
    dominant_experts = expert_weights.argmax(axis=1)

    return embeddings, routing, dominant_experts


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


def run_per_expert_probe(X_train, y_train, dom_train, X_test, y_test, dom_test, num_classes):
    """Train per-expert linear probes and aggregate predictions.

    For each dominant expert with sufficient training data, trains a separate
    logistic regression probe. Test samples are classified by their expert's
    probe. Samples whose expert lacks a probe fall back to a global probe.
    """
    # Global probe as fallback
    scaler_global = StandardScaler()
    X_train_global = scaler_global.fit_transform(X_train)
    clf_global = LogisticRegression(max_iter=5000, solver="lbfgs", n_jobs=-1, C=1.0)
    clf_global.fit(X_train_global, y_train)

    experts = sorted(set(np.concatenate([dom_train, dom_test])))
    expert_probes = {}
    expert_scalers = {}
    expert_detail = {}

    for exp_id in experts:
        train_mask = dom_train == exp_id
        n_train = int(train_mask.sum())
        n_classes_in_expert = len(set(y_train[train_mask])) if n_train > 0 else 0

        # Need enough samples and at least 2 classes to train a classifier
        if n_train < 10 or n_classes_in_expert < 2:
            continue

        scaler = StandardScaler()
        X_tr = scaler.fit_transform(X_train[train_mask])
        clf = LogisticRegression(max_iter=5000, solver="lbfgs", n_jobs=-1, C=1.0)
        clf.fit(X_tr, y_train[train_mask])

        expert_probes[exp_id] = clf
        expert_scalers[exp_id] = scaler

        # Per-expert test metrics
        test_mask = dom_test == exp_id
        n_test = int(test_mask.sum())
        if n_test > 0:
            y_pred_e = clf.predict(scaler.transform(X_test[test_mask]))
            expert_detail[int(exp_id)] = {
                "n_train": n_train,
                "n_test": n_test,
                "mcc": round(float(matthews_corrcoef(y_test[test_mask], y_pred_e)), 4),
                "accuracy": round(float(accuracy_score(y_test[test_mask], y_pred_e)), 4),
            }

    # Aggregate: each test sample uses its expert's probe (or global fallback)
    classified = np.zeros(len(y_test), dtype=bool)
    all_preds = np.empty(len(y_test), dtype=y_test.dtype)

    for exp_id, clf in expert_probes.items():
        test_mask = dom_test == exp_id
        if test_mask.any():
            all_preds[test_mask] = clf.predict(expert_scalers[exp_id].transform(X_test[test_mask]))
            classified |= test_mask

    # Global fallback for unclassified samples
    if not classified.all():
        all_preds[~classified] = clf_global.predict(scaler_global.transform(X_test[~classified]))

    mcc = matthews_corrcoef(y_test, all_preds)
    f1 = f1_score(y_test, all_preds, average="weighted")
    acc = accuracy_score(y_test, all_preds)

    return {
        "mcc": round(mcc, 4),
        "f1": round(f1, 4),
        "accuracy": round(acc, 4),
        "per_expert": expert_detail,
    }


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
    # Probe mode
    parser.add_argument(
        "--probe-mode",
        type=str,
        default="embedding",
        choices=["embedding", "routing_concat", "routing_only", "per_expert"],
        help="Probe input features: embedding (default), routing_concat, routing_only, per_expert",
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
        ds = load_dataset(task_info["dataset"], task_info["config"], trust_remote_code=True)
        train_seqs = ds["train"]["sequence"]
        train_labels = np.array(ds["train"]["label"])
        test_seqs = ds["test"]["sequence"]
        test_labels = np.array(ds["test"]["label"])
        logging.info("  Loaded %d train, %d test sequences (%.1fs)", len(train_seqs), len(test_seqs), time.time() - t0)

        # Extract features
        t0 = time.time()
        if args.probe_mode == "embedding":
            logging.info("  Extracting embeddings...")
            X_train = extract_fn(model, tokenizer, train_seqs, args.batch_size, args.seq_length, device)
            X_test = extract_fn(model, tokenizer, test_seqs, args.batch_size, args.seq_length, device)
            dom_train = dom_test = None
        else:
            logging.info("  Extracting embeddings + routing (mode=%s)...", args.probe_mode)
            emb_train, route_train, dom_train = extract_features_moe(
                model, tokenizer, train_seqs, args.batch_size, args.seq_length, device,
            )
            emb_test, route_test, dom_test = extract_features_moe(
                model, tokenizer, test_seqs, args.batch_size, args.seq_length, device,
            )
            if args.probe_mode == "routing_concat":
                X_train = np.concatenate([emb_train, route_train], axis=1)
                X_test = np.concatenate([emb_test, route_test], axis=1)
            elif args.probe_mode == "routing_only":
                X_train, X_test = route_train, route_test
            else:  # per_expert
                X_train, X_test = emb_train, emb_test
        embed_time = time.time() - t0
        logging.info("  Features: train %s, test %s (%.1fs)", X_train.shape, X_test.shape, embed_time)

        # Train and evaluate probe
        t0 = time.time()
        if args.probe_mode == "per_expert":
            logging.info("  Dominant expert distribution (train): %s",
                         dict(zip(*np.unique(dom_train, return_counts=True))))
            metrics = run_per_expert_probe(
                X_train, train_labels, dom_train, X_test, test_labels, dom_test, task_info["num_classes"],
            )
            probe_time = time.time() - t0
            logging.info("  Aggregated MCC=%.4f  F1=%.4f  Acc=%.4f (probe %.1fs)",
                         metrics["mcc"], metrics["f1"], metrics["accuracy"], probe_time)
            for eid, d in sorted(metrics.get("per_expert", {}).items()):
                logging.info("    Expert %s: MCC=%.4f Acc=%.4f (n_train=%d, n_test=%d)",
                             eid, d["mcc"], d["accuracy"], d["n_train"], d["n_test"])
        else:
            metrics = run_probe(X_train, train_labels, X_test, test_labels, task_info["num_classes"])
            probe_time = time.time() - t0
            logging.info("  MCC=%.4f  F1=%.4f  Acc=%.4f (probe %.1fs)",
                         metrics["mcc"], metrics["f1"], metrics["accuracy"], probe_time)

        results[task_name] = {
            "task": task_name,
            "description": task_info["description"],
            "num_classes": task_info["num_classes"],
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
    logging.info("%-15s %8s %8s %8s", "Task", "MCC", "F1", "Accuracy")
    for task_name, r in results.items():
        logging.info("%-15s %8.4f %8.4f %8.4f", task_name, r["mcc"], r["f1"], r["accuracy"])

    # Save results
    output = {
        "model_name": model_label,
        "model_path": args.model or args.checkpoint,
        "probe_mode": args.probe_mode,
        "tasks": results,
    }
    suffix = f"_{args.probe_mode}" if args.probe_mode != "embedding" else ""
    out_path = os.path.join(args.output_dir, f"{model_label}{suffix}.json")
    with open(out_path, "w") as f:
        json.dump(output, f, indent=2)
    logging.info("Results saved to %s", out_path)


if __name__ == "__main__":
    main()
