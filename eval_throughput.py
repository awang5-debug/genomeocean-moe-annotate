#!/usr/bin/env python3
"""
Evaluate throughput (tokens/sec) for Dense and MoE models.
Reports raw throughput and efficiency metrics (tokens/sec per active param).

Throughput efficiency for Dense vs MoE:
- Dense 100M: 100M params active per token; throughput = tokens/sec.
- MoE 700M: Only shared + (top_k/num_experts) * expert_params active per token.
  Active ~= shared + (2/8)*expert_params. Efficiency = throughput / active_params.
"""

import argparse
import logging
import os
import time

import torch

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


def _init_distributed():
    if not torch.distributed.is_initialized():
        os.environ.setdefault("MASTER_ADDR", "localhost")
        os.environ.setdefault("MASTER_PORT", "29500")
        torch.distributed.init_process_group(backend="gloo", rank=0, world_size=1)


def count_params(model) -> int:
    """Total parameter count."""
    return sum(p.numel() for p in model.parameters())


def estimate_moe_active_params(model) -> tuple[int, int]:
    """
    Estimate total and active params for MoE.
    Active = shared + (top_k / num_experts) * expert_params.
    Returns (total_M, active_M).
    """
    cfg = getattr(model, "config", None)
    if cfg is None:
        mc = getattr(model, "module", model)
        cfg = getattr(mc, "config", None)
    if cfg is None:
        total = count_params(model)
        return total / 1e6, total / 1e6  # fallback: treat all active

    num_layers = cfg.num_layers
    hidden = cfg.hidden_size
    ffn_hidden = cfg.ffn_hidden_size
    num_experts = getattr(cfg, "num_moe_experts", 8)
    top_k = getattr(cfg, "moe_router_topk", 2)
    vocab_size = getattr(cfg, "vocab_size", 4096)

    # Per expert FFN: gate (hidden->ffn), up (hidden->ffn), down (ffn->hidden). SwiGLU.
    params_per_expert = hidden * ffn_hidden * 2 + ffn_hidden * hidden  # gate+up, down
    expert_params_total = num_layers * num_experts * params_per_expert

    # Shared: embed, 12 layers (attn + layernorm), output, router (small)
    # attn per layer: 4*hidden^2 (q,k,v,o)
    attn_per_layer = 4 * hidden * hidden
    shared_approx = (
        vocab_size * hidden  # embed
        + num_layers * (attn_per_layer + 2 * hidden)  # attn + 2 layernorms
        + vocab_size * hidden  # output
        + num_layers * (num_experts * hidden)  # router
    )
    total_approx = shared_approx + expert_params_total
    active_approx = shared_approx + (top_k / num_experts) * expert_params_total

    return total_approx / 1e6, active_approx / 1e6


def load_dense_model(args) -> tuple:
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(
        args.model,
        trust_remote_code=True,
        use_fast=True,
    )
    model = AutoModelForCausalLM.from_pretrained(
        args.model,
        torch_dtype=torch.bfloat16,
        device_map=args.device,
    )
    model.eval()
    return model, tokenizer


def load_moe_model(args) -> tuple:
    from omegaconf import OmegaConf
    from transformers import AutoTokenizer

    from nemo.collections.llm.gpt.model.mixtral import MixtralConfig, MixtralModel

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
        moe_router_load_balancing_type=model_conf.get("moe_router_load_balancing_type", "aux_loss"),
        moe_aux_loss_coeff=model_conf.get("moe_aux_loss_coeff", 0.01),
        activation_func=torch.nn.functional.silu,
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
    model.tokenizer = AutoTokenizer.from_pretrained(
        args.tokenizer, trust_remote_code=True, use_fast=True
    )

    from megatron.core import dist_checkpointing
    from megatron.core.tensor_parallel.random import model_parallel_cuda_manual_seed

    model_parallel_cuda_manual_seed(seed=42, inference_rng_tracker=True)
    model.configure_model()

    mc_model = model.module if hasattr(model, "module") else model
    ckpt_path = args.checkpoint
    weights_sub = os.path.join(ckpt_path, "weights")
    if os.path.isdir(weights_sub) and any(f.endswith(".distcp") for f in os.listdir(weights_sub)):
        ckpt_path = weights_sub

    prefix = "module."
    sharded_state_dict = mc_model.sharded_state_dict(prefix=prefix)
    loaded_sd = dist_checkpointing.load(sharded_state_dict, ckpt_path)
    param_map = dict(mc_model.named_parameters())
    buf_map = dict(mc_model.named_buffers())

    def strip_prefix(k: str) -> str:
        return k[len(prefix) :] if prefix and k.startswith(prefix) else k

    with torch.no_grad():
        for key, tensor in loaded_sd.items():
            model_key = strip_prefix(key)
            if model_key in param_map and param_map[model_key].shape == tensor.shape:
                param_map[model_key].copy_(tensor)
            elif model_key in buf_map and buf_map[model_key].shape == tensor.shape:
                buf_map[model_key].copy_(tensor)

    model = model.cuda().eval()
    return model, model.tokenizer


def run_throughput(model, dataloader, num_batches: int, device, is_moe: bool, tokenizer) -> tuple[float, int]:
    """Run forward passes, return (tokens_per_sec, total_tokens)."""
    total_tokens = 0
    warmup = 2

    def get_tokens(batch):
        if isinstance(batch, dict):
            t = batch.get("tokens") or batch.get("input_ids")
            return t.numel() if t is not None else 0
        return batch[0].numel() if batch and len(batch) > 0 else 0

    def move_batch(batch, dev):
        if isinstance(batch, dict):
            return {k: v.to(dev) if isinstance(v, torch.Tensor) else v for k, v in batch.items()}
        return type(batch)(v.to(dev) if isinstance(v, torch.Tensor) else v for v in batch)

    # Warmup
    with torch.no_grad():
        for i, batch in enumerate(dataloader):
            if i >= warmup:
                break
            batch = move_batch(batch, device)
            if is_moe:
                _ = model.validation_step(batch, i)
            else:
                tok = batch.get("tokens", batch.get("input_ids"))
                if tok is not None:
                    _ = model(input_ids=tok)

    if device.type == "cuda":
        torch.cuda.synchronize()

    # Timed run
    start = time.perf_counter()
    with torch.no_grad():
        for i, batch in enumerate(dataloader):
            if i >= num_batches:
                break
            batch = move_batch(batch, device)
            total_tokens += get_tokens(batch)
            if is_moe:
                _ = model.validation_step(batch, i)
            else:
                tok = batch.get("tokens", batch.get("input_ids"))
                if tok is not None:
                    _ = model(input_ids=tok)

    if device.type == "cuda":
        torch.cuda.synchronize()
    elapsed = time.perf_counter() - start
    return total_tokens / elapsed if elapsed > 0 else 0, total_tokens


def main():
    _init_distributed()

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
    parser.add_argument("--device", type=str, default="cuda")
    args = parser.parse_args()

    if args.model_type == "moe" and (not args.checkpoint or not args.config):
        parser.error("--model-type moe requires --checkpoint and --config")

    from megatron.core import parallel_state

    if not parallel_state.is_initialized():
        parallel_state.initialize_model_parallel(
            tensor_model_parallel_size=1,
            pipeline_model_parallel_size=1,
            virtual_pipeline_model_parallel_size=None,
            expert_model_parallel_size=1,
        )

    from nemo.collections import llm

    if args.model_type == "dense":
        logging.info("Loading Dense model: %s", args.model)
        model, tokenizer = load_dense_model(args)
        is_moe = False
    else:
        logging.info("Loading MoE model from %s", args.checkpoint)
        model, tokenizer = load_moe_model(args)
        is_moe = True

    device = next(model.parameters()).device

    data = llm.PreTrainingDataModule(
        paths={"train": [args.data_path], "validation": [args.data_path], "test": [args.data_path]},
        seq_length=args.seq_length,
        micro_batch_size=args.batch_size,
        global_batch_size=64,
        seed=42,
        tokenizer=tokenizer,
        num_workers=0,
    )
    class _MockTrainer:
        max_steps = 10000
        val_check_interval = 2000
        limit_val_batches = 10
        limit_test_batches = 20
        global_step = 0

    data.trainer = _MockTrainer()
    data.setup("validate")
    val_loader = data.val_dataloader()

    throughput, total_tokens = run_throughput(
        model, val_loader, args.num_batches, device, is_moe, tokenizer
    )

    total_params = count_params(model)
    total_M = total_params / 1e6

    print("\n" + "=" * 60)
    print("Throughput Evaluation")
    print("=" * 60)
    print(f"Model type: {args.model_type.upper()}")
    print(f"Total params: {total_M:.1f}M")
    print(f"Batches: {args.num_batches}, Tokens: {total_tokens}")
    print(f"Throughput: {throughput:.1f} tokens/sec")

    if is_moe:
        _, active_M = estimate_moe_active_params(model)
        print(f"Est. active params (top-k): ~{active_M:.0f}M")
        eff = throughput / (active_M * 1e6) if active_M > 0 else 0
        print(f"Efficiency: {eff:.2e} tokens/sec per active param")
    else:
        eff = throughput / total_params if total_params > 0 else 0
        print(f"Efficiency: {eff:.2e} tokens/sec per param")

    print("=" * 60)


if __name__ == "__main__":
    main()
