#!/usr/bin/env python3
"""
Evaluate throughput (tokens/sec) for Dense and MoE models.
Reports raw throughput, efficiency metrics, and interval-based variance (mean ± std).

Throughput efficiency for Dense vs MoE:
- Dense 100M: 100M params active per token; throughput = tokens/sec.
- MoE 700M: Only shared + (top_k/num_experts) * expert_params active per token.
  Active ~= shared + (2/8)*expert_params. Efficiency = throughput / active_params.
"""

import argparse
import json
import logging
import os
import time

import numpy as np
import torch

from eval_utils import (
    count_params,
    detect_hf_moe,
    estimate_moe_active_params,
    get_batch_tokens,
    get_model_dtype,
    init_distributed,
    init_parallel_state,
    load_dense_model,
    load_moe_model,
    move_batch,
    setup_dataloader,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


def run_throughput(
    model, dataloader, num_batches: int, device, is_moe: bool, tokenizer,
    interval_size: int = 10, batch_size: int = 1,
) -> dict:
    """Run forward passes on pre-loaded GPU batches, return throughput stats.

    Pre-loads all batches to GPU before timing to exclude dataloader/transfer overhead.
    NeMo's val_dataloader returns individual samples, so we manually collate them
    into proper batches of the requested batch_size.
    Reports interval-based throughput for mean ± std variance estimation.

    Returns dict with keys: tokens_per_sec, total_tokens, mean_tp, std_tp,
                            interval_throughputs.
    """
    warmup = 2

    def forward_batch(batch, idx):
        if is_moe:
            _ = model.validation_step(batch, idx)
        else:
            tok = batch.get("tokens", batch.get("input_ids"))
            if tok is not None:
                _ = model(input_ids=tok)

    # NeMo's val_dataloader returns individual samples (batch_size=1).
    # Collect raw samples and manually collate into proper batches.
    needed_batches = warmup + num_batches
    needed_samples = needed_batches * batch_size

    raw_samples = []
    for sample in dataloader:
        raw_samples.append(sample)
        if len(raw_samples) >= needed_samples:
            break

    batches_on_gpu = []
    for start in range(0, len(raw_samples) - batch_size + 1, batch_size):
        chunk = raw_samples[start : start + batch_size]
        collated = {}
        for key in chunk[0]:
            vals = [s[key] for s in chunk]
            if isinstance(vals[0], torch.Tensor):
                # Remove batch dim of 1 if present before stacking
                if vals[0].dim() > 1 and vals[0].size(0) == 1:
                    vals = [v.squeeze(0) for v in vals]
                collated[key] = torch.stack(vals)
            else:
                collated[key] = vals[0]
        batches_on_gpu.append(move_batch(collated, device))
        if len(batches_on_gpu) >= needed_batches:
            break

    logging.info(
        "Collated %d samples into %d batches of %d (target: %d batches)",
        len(raw_samples), len(batches_on_gpu), batch_size, needed_batches,
    )

    if len(batches_on_gpu) < warmup:
        logging.warning("Not enough batches for warmup (%d < %d)", len(batches_on_gpu), warmup)

    # Warmup
    with torch.no_grad():
        for i in range(min(warmup, len(batches_on_gpu))):
            forward_batch(batches_on_gpu[i], i)

    if device.type == "cuda":
        torch.cuda.synchronize()

    # Separate measurement batches (skip warmup batches)
    measure_batches = batches_on_gpu[warmup: warmup + num_batches]
    actual_num_batches = len(measure_batches)

    # Timed run with interval-based measurement
    total_tokens = 0
    interval_throughputs = []

    with torch.no_grad():
        for chunk_start in range(0, actual_num_batches, interval_size):
            chunk_end = min(chunk_start + interval_size, actual_num_batches)
            chunk_tokens = 0

            if device.type == "cuda":
                torch.cuda.synchronize()
            t0 = time.perf_counter()

            for i in range(chunk_start, chunk_end):
                chunk_tokens += get_batch_tokens(measure_batches[i])
                forward_batch(measure_batches[i], i)

            if device.type == "cuda":
                torch.cuda.synchronize()
            t1 = time.perf_counter()

            elapsed = t1 - t0
            if elapsed > 0:
                interval_throughputs.append(chunk_tokens / elapsed)
            total_tokens += chunk_tokens

    # Overall throughput
    if device.type == "cuda":
        torch.cuda.synchronize()

    mean_tp = float(np.mean(interval_throughputs)) if interval_throughputs else 0.0
    std_tp = float(np.std(interval_throughputs)) if interval_throughputs else 0.0
    overall_tp = mean_tp  # use mean of intervals as the reported throughput

    return {
        "tokens_per_sec": overall_tp,
        "total_tokens": total_tokens,
        "mean_tp": mean_tp,
        "std_tp": std_tp,
        "interval_throughputs": interval_throughputs,
        "num_intervals": len(interval_throughputs),
    }


def main():
    init_distributed()

    parser = argparse.ArgumentParser(description="Evaluate throughput (tokens/sec)")
    parser.add_argument("--model-type", type=str, required=True, choices=["dense", "moe"])
    parser.add_argument("--model", type=str, default="DOEJGI/GenomeOcean-100M")
    parser.add_argument("--checkpoint", type=str, help="MoE checkpoint path")
    parser.add_argument("--config", type=str, help="MoE config YAML")
    parser.add_argument("--tokenizer", type=str, default="DOEJGI/GenomeOcean-4B")
    parser.add_argument("--data-path", type=str, required=True)
    parser.add_argument("--seq-length", type=int, default=1024)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--num-batches", type=int, default=50)
    parser.add_argument("--interval-size", type=int, default=10,
                        help="Number of batches per measurement interval for variance estimation")
    parser.add_argument("--device", type=str, default="cuda")
    parser.add_argument("--output-json", type=str, default=None, help="Path to write JSON results")
    args = parser.parse_args()

    if args.model_type == "moe" and (not args.checkpoint or not args.config):
        parser.error("--model-type moe requires --checkpoint and --config")

    init_parallel_state()

    if args.model_type == "dense":
        logging.info("Loading Dense model: %s", args.model)
        model, tokenizer = load_dense_model(args)
        is_moe = False
    else:
        logging.info("Loading MoE model from %s", args.checkpoint)
        model, tokenizer = load_moe_model(args)
        is_moe = True

    device = next(model.parameters()).device

    # Log model dtype for reproducibility
    model_dtype = get_model_dtype(model)
    logging.info("Model dtype: %s", model_dtype)
    if model_dtype not in (torch.bfloat16, torch.float16):
        logging.warning(
            "Model is in %s — throughput may differ from bfloat16/float16. "
            "Consider ensuring both models use the same precision for fair comparison.",
            model_dtype,
        )

    val_loader = setup_dataloader(args, tokenizer)

    results = run_throughput(
        model, val_loader, args.num_batches, device, is_moe, tokenizer,
        interval_size=args.interval_size, batch_size=args.batch_size,
    )

    throughput = results["tokens_per_sec"]
    total_tokens = results["total_tokens"]
    mean_tp = results["mean_tp"]
    std_tp = results["std_tp"]

    total_params = count_params(model)
    total_M = total_params / 1e6

    # Detect HF MoE models loaded via --model-type dense
    hf_moe_info = detect_hf_moe(model) if not is_moe else None
    effective_model_type = args.model_type
    if hf_moe_info:
        effective_model_type = "moe"
        logging.info(
            "Detected HF MoE: %d experts, top-%d, ~%.0fM active params",
            hf_moe_info["num_experts"], hf_moe_info["top_k"], hf_moe_info["active_M"],
        )

    print("\n" + "=" * 60)
    print("Throughput Evaluation")
    print("=" * 60)
    print(f"Model type: {effective_model_type.upper()}")
    print(f"Model dtype: {model_dtype}")
    print(f"Total params: {total_M:.1f}M")
    print(f"Batches: {args.num_batches}, Tokens: {total_tokens}")
    print(f"Throughput: {mean_tp:.1f} ± {std_tp:.1f} tokens/sec "
          f"({results['num_intervals']} intervals of {args.interval_size} batches)")

    if is_moe:
        _, active_M = estimate_moe_active_params(model)
        print(f"Est. active params (top-k): ~{active_M:.0f}M")
        eff = throughput / (active_M * 1e6) if active_M > 0 else 0
        print(f"Efficiency: {eff:.2e} tokens/sec per active param")
    elif hf_moe_info:
        active_M = hf_moe_info["active_M"]
        print(f"Est. active params (top-{hf_moe_info['top_k']}): ~{active_M:.0f}M")
        eff = throughput / (active_M * 1e6) if active_M > 0 else 0
        print(f"Efficiency: {eff:.2e} tokens/sec per active param")
    else:
        active_M = total_M
        eff = throughput / total_params if total_params > 0 else 0
        print(f"Efficiency: {eff:.2e} tokens/sec per param")

    print("=" * 60)

    if args.output_json:
        os.makedirs(os.path.dirname(args.output_json) or ".", exist_ok=True)
        result = {
            "model_type": effective_model_type,
            "model_name": args.model if args.model_type == "dense" else os.path.basename(os.path.dirname(args.checkpoint or "")),
            "model_dtype": str(model_dtype),
            "total_params_M": float(total_M),
            "active_params_M": float(active_M),
            "throughput_tokens_per_sec": float(mean_tp),
            "throughput_std": float(std_tp),
            "interval_throughputs": results["interval_throughputs"],
            "efficiency": float(eff),
            "total_tokens": total_tokens,
            "batch_size": args.batch_size,
            "num_batches": args.num_batches,
            "interval_size": args.interval_size,
            "checkpoint": args.checkpoint or args.model,
            "config": args.config,
        }
        with open(args.output_json, "w") as f:
            json.dump(result, f, indent=2)
        logging.info("Results written to %s", args.output_json)


if __name__ == "__main__":
    main()
