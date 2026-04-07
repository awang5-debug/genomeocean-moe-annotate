#!/usr/bin/env python3
"""
Per-layer expert routing analysis on plain-text sequence files (e.g. hg38_25k.txt).

Loads a MoE checkpoint, tokenizes sequences from a text file (one sequence per line),
runs forward passes, and reports per-layer expert utilization percentages.
This allows comparing routing patterns across different sequence domains
(prokaryotic, eukaryotic, viral) to test specialization vs collapse.

Usage:
    python eval/eval_routing_txtseqs.py \
        --checkpoint <path> --config <config.yaml> \
        --seq-file /path/to/hg38_25k.txt \
        --num-seqs 1000 --batch-size 4
"""

import argparse
import logging
import os

import torch
from transformers import AutoTokenizer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


def init_distributed():
    if not torch.distributed.is_initialized():
        os.environ["MASTER_ADDR"] = "localhost"
        port = 29500 + int(os.environ.get("SLURM_JOB_ID", 0)) % 1000
        os.environ["MASTER_PORT"] = str(port)
        torch.distributed.init_process_group(backend="gloo", rank=0, world_size=1)


def init_parallel_state():
    from megatron.core import parallel_state

    if not parallel_state.is_initialized():
        parallel_state.initialize_model_parallel(
            tensor_model_parallel_size=1,
            pipeline_model_parallel_size=1,
            virtual_pipeline_model_parallel_size=None,
            expert_model_parallel_size=1,
        )


def load_moe_model(args):
    """Load MoE model from distributed checkpoint (same as eval_moe_experts.py)."""
    from megatron.core import dist_checkpointing
    from megatron.core.tensor_parallel.random import model_parallel_cuda_manual_seed
    from omegaconf import OmegaConf

    from nemo.collections.llm.gpt.model.mixtral import MixtralConfig, MixtralModel

    import torch.nn.functional as F

    yaml_conf = OmegaConf.load(args.config)
    model_conf = yaml_conf.model if "model" in yaml_conf else yaml_conf
    cfg = MixtralConfig(
        num_layers=model_conf.num_layers,
        hidden_size=model_conf.hidden_size,
        ffn_hidden_size=model_conf.ffn_hidden_size,
        num_attention_heads=model_conf.num_attention_heads,
        num_query_groups=model_conf.num_query_groups,
        seq_length=args.seq_length,
        max_position_embeddings=model_conf.get("max_position_embeddings", 32768),
        num_moe_experts=model_conf.get("num_moe_experts", 8),
        moe_router_topk=model_conf.get("moe_router_topk", 2),
        moe_router_load_balancing_type=model_conf.get(
            "moe_router_load_balancing_type", "aux_loss"
        ),
        moe_aux_loss_coeff=model_conf.get("moe_aux_loss_coeff", 0.01),
        moe_router_pre_softmax=model_conf.get(
            "moe_router_pre_softmax",
            model_conf.get("moe_router_topk", 2) == 1,
        ),
        activation_func=F.silu,
        normalization=model_conf.get("normalization", "RMSNorm"),
        layernorm_epsilon=model_conf.get("layernorm_epsilon", 1e-5),
        gated_linear_unit=model_conf.get("gated_linear_unit", True),
        position_embedding_type="rope",
        rotary_base=model_conf.get("rotary_base", 1000000.0),
        rotary_percent=1.0,
        init_method_std=0.02,
        attention_dropout=0.0,
        hidden_dropout=0.0,
        add_bias_linear=False,
        share_embeddings_and_output_weights=False,
    )

    model = MixtralModel(cfg, optim=None)
    tokenizer = AutoTokenizer.from_pretrained(
        args.tokenizer, trust_remote_code=True, use_fast=True
    )
    model.tokenizer = tokenizer
    model.tokenizer.unique_identifiers = []
    model.tokenizer.eod = getattr(tokenizer, "eos_token_id", 0)

    model_parallel_cuda_manual_seed(seed=42, inference_rng_tracker=True)
    model.configure_model()

    mc_model = model
    while hasattr(mc_model, "module"):
        mc_model = mc_model.module

    ckpt_path = args.checkpoint
    weights_sub = os.path.join(ckpt_path, "weights")
    if os.path.isdir(weights_sub) and any(
        f.endswith(".distcp") for f in os.listdir(weights_sub)
    ):
        ckpt_path = weights_sub

    prefix = "module."
    sharded_state_dict = mc_model.sharded_state_dict(prefix=prefix)
    loaded_sd = dist_checkpointing.load(sharded_state_dict, ckpt_path)

    param_map = dict(mc_model.named_parameters())
    buf_map = dict(mc_model.named_buffers())

    def strip_prefix(k: str) -> str:
        return k[len(prefix):] if prefix and k.startswith(prefix) else k

    with torch.no_grad():
        for key, tensor in loaded_sd.items():
            model_key = strip_prefix(key)
            if model_key in param_map and param_map[model_key].shape == tensor.shape:
                param_map[model_key].copy_(tensor)
            elif model_key in buf_map and buf_map[model_key].shape == tensor.shape:
                buf_map[model_key].copy_(tensor)
    del loaded_sd

    model = model.cuda().eval()
    return model, tokenizer


def load_sequences(seq_file: str, num_seqs: int) -> list[str]:
    """Load sequences from a plain text file (one per line)."""
    seqs = []
    with open(seq_file) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith(">"):
                seqs.append(line)
                if len(seqs) >= num_seqs:
                    break
    logging.info("Loaded %d sequences from %s", len(seqs), seq_file)
    return seqs


def run_routing_analysis(model, tokenizer, sequences, batch_size, seq_length, device):
    """Run sequences through model and collect per-layer expert utilization."""
    num_experts = model.config.num_moe_experts
    num_layers = model.config.num_layers
    top_k = model.config.moe_router_topk

    expert_counts = torch.zeros(num_layers, num_experts, device="cpu")

    def make_router_hook(layer_idx):
        def hook(module, inp, outp):
            if isinstance(outp, tuple) and len(outp) >= 2:
                probs, routing_map = outp[0], outp[1]
                if isinstance(probs, torch.Tensor) and isinstance(routing_map, torch.Tensor):
                    if routing_map.dtype in (torch.long, torch.int32, torch.int64):
                        idx = routing_map.flatten().cpu()
                        for i in idx.tolist():
                            if 0 <= i < num_experts:
                                expert_counts[layer_idx, i] += 1
                    elif routing_map.dim() == 2 and routing_map.shape[-1] == num_experts:
                        selected = routing_map.bool().cpu()
                        for e in range(num_experts):
                            expert_counts[layer_idx, e] += selected[:, e].sum().item()
                    elif routing_map.dim() == 2 and routing_map.shape[-1] == top_k:
                        idx = routing_map.long().flatten().cpu()
                        for i in idx.tolist():
                            if 0 <= i < num_experts:
                                expert_counts[layer_idx, i] += 1
        return hook

    # Register hooks
    hooks = []
    mc = model.module if hasattr(model, "module") else model
    for i, layer in enumerate(mc.decoder.layers):
        if hasattr(layer, "mlp") and hasattr(layer.mlp, "router"):
            h = layer.mlp.router.register_forward_hook(make_router_hook(i))
            hooks.append(h)

    # Tokenize and run in batches
    total_tokens = 0
    try:
        with torch.no_grad():
            for start in range(0, len(sequences), batch_size):
                batch_seqs = sequences[start : start + batch_size]
                encoded = tokenizer(
                    batch_seqs,
                    max_length=seq_length,
                    truncation=True,
                    padding="max_length",
                    return_tensors="pt",
                )
                input_ids = encoded["input_ids"].to(device)
                total_tokens += input_ids.numel()

                # Build the input format expected by NeMo/Megatron
                # The model expects (tokens, position_ids, attention_mask) or a dict
                position_ids = torch.arange(input_ids.shape[1], device=device).unsqueeze(0).expand_as(input_ids)
                attention_mask = encoded.get("attention_mask", torch.ones_like(input_ids)).to(device)

                # Direct forward through the inner model
                mc.forward(
                    input_ids=input_ids,
                    position_ids=position_ids,
                    attention_mask=None,  # causal mask handled internally
                )

                if (start // batch_size + 1) % 50 == 0:
                    logging.info("Processed %d/%d sequences", start + len(batch_seqs), len(sequences))
    finally:
        for h in hooks:
            h.remove()

    return expert_counts, total_tokens


def main():
    init_distributed()
    init_parallel_state()

    parser = argparse.ArgumentParser(description="Expert routing on text sequences")
    parser.add_argument("--checkpoint", type=str, required=True)
    parser.add_argument("--config", type=str, required=True)
    parser.add_argument("--tokenizer", type=str, default="DOEJGI/GenomeOcean-4B")
    parser.add_argument("--seq-file", type=str, required=True, help="Plain text file, one sequence per line")
    parser.add_argument("--seq-length", type=int, default=1024)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--num-seqs", type=int, default=1000, help="Max sequences to process")
    args = parser.parse_args()

    logging.info("Loading model from %s", args.checkpoint)
    model, tokenizer = load_moe_model(args)
    device = next(model.parameters()).device

    sequences = load_sequences(args.seq_file, args.num_seqs)
    if not sequences:
        logging.error("No sequences loaded from %s", args.seq_file)
        return

    logging.info("Running routing analysis on %d sequences...", len(sequences))
    expert_counts, total_tokens = run_routing_analysis(
        model, tokenizer, sequences, args.batch_size, args.seq_length, device
    )

    num_experts = model.config.num_moe_experts
    num_layers = model.config.num_layers

    # Report
    seq_name = os.path.basename(args.seq_file).replace(".txt", "")
    print(f"\n{'=' * 60}")
    print(f"Expert Routing on: {seq_name}")
    print(f"{'=' * 60}")
    print(f"Sequences: {len(sequences)}, Tokens: {total_tokens}")
    print(f"Layers: {num_layers}, Experts: {num_experts}")
    print()

    for layer in range(num_layers):
        row = expert_counts[layer]
        total = row.sum()
        if total == 0:
            print(f"Layer {layer:2d}: no tokens captured")
            continue
        pct = 100 * row / total
        min_pct, max_pct = pct.min().item(), pct.max().item()
        min_idx, max_idx = pct.argmin().item(), pct.argmax().item()
        active = int((pct > 1.0).sum())
        max_min_ratio = max_pct / max(min_pct, 0.001)
        status = "COLLAPSED" if active < 6 else "healthy"
        pct_str = " ".join(f"E{i}:{pct[i]:5.1f}%" for i in range(num_experts))
        print(f"Layer {layer:2d}: {active}/8 active, max/min={max_min_ratio:>8.1f}  {status}")
        print(f"          {pct_str}")

    print()
    global_pct = 100 * expert_counts.sum(0) / expert_counts.sum()
    print("Global: " + " ".join(f"E{i}:{global_pct[i]:.1f}%" for i in range(num_experts)))
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
