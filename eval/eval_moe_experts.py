#!/usr/bin/env python3
"""
Analyze MoE expert usage: load balance, per-expert utilization.
Runs forward on validation batches and collects which experts are selected.
"""

import argparse
import json
import logging
import os

import torch
from omegaconf import OmegaConf
from transformers import AutoTokenizer

from nemo.collections import llm
from nemo.collections.llm.gpt.model.mixtral import MixtralConfig, MixtralModel

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


def _init_distributed():
    if not torch.distributed.is_initialized():
        os.environ["MASTER_ADDR"] = "localhost"
        port = 29500 + int(os.environ.get("SLURM_JOB_ID", 0)) % 1000
        os.environ["MASTER_PORT"] = str(port)
        torch.distributed.init_process_group(backend="gloo", rank=0, world_size=1)


def _build_mixtral_config(config_path: str, seq_length: int = 1024) -> MixtralConfig:
    import torch.nn.functional as F

    yaml_conf = OmegaConf.load(config_path)
    model_conf = yaml_conf.model if "model" in yaml_conf else yaml_conf
    return MixtralConfig(
        num_layers=model_conf.num_layers,
        hidden_size=model_conf.hidden_size,
        ffn_hidden_size=model_conf.ffn_hidden_size,
        num_attention_heads=model_conf.num_attention_heads,
        num_query_groups=model_conf.num_query_groups,
        seq_length=seq_length,
        max_position_embeddings=model_conf.get("max_position_embeddings", 32768),
        num_moe_experts=model_conf.get("num_moe_experts", 8),
        moe_router_topk=model_conf.get("moe_router_topk", 2),
        moe_router_load_balancing_type=model_conf.get("moe_router_load_balancing_type", "aux_loss"),
        moe_aux_loss_coeff=model_conf.get("moe_aux_loss_coeff", 0.01),
        moe_router_pre_softmax=model_conf.get("moe_router_pre_softmax", model_conf.get("moe_router_topk", 2) == 1),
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


def load_moe_model(args) -> tuple:
    from megatron.core import dist_checkpointing
    from megatron.core.tensor_parallel.random import model_parallel_cuda_manual_seed

    cfg = _build_mixtral_config(args.config, seq_length=args.seq_length)
    model = MixtralModel(cfg, optim=None)
    model.tokenizer = AutoTokenizer.from_pretrained(
        args.tokenizer,
        trust_remote_code=True,
        use_fast=True,
    )
    model.tokenizer.unique_identifiers = []
    model.tokenizer.eod = getattr(model.tokenizer, "eos_token_id", 0)

    model_parallel_cuda_manual_seed(seed=42, inference_rng_tracker=True)
    model.configure_model()

    mc_model = model
    while hasattr(mc_model, "module"):
        mc_model = mc_model.module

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


def _compute_aux_loss_from_probs_routing(probs: torch.Tensor, routing_map: torch.Tensor, num_experts: int) -> float:
    """Compute Switch Transformer load-balance aux loss: L_aux = N * sum_i (f_i * P_i).

    f_i = fraction of tokens routed to expert i
    P_i = mean router probability for expert i over ALL tokens

    For perfect balance: f_i = 1/N, P_i = 1/N => L_aux = 1.0 (minimum).
    """
    try:
        with torch.no_grad():
            probs = probs.float()
            # Case: boolean routing_map [tokens, experts] — Megatron-Core format
            if routing_map.dtype == torch.bool and routing_map.shape == probs.shape:
                num_tokens = probs.shape[0]
                if num_tokens == 0:
                    return 0.0
                # f_i = fraction of tokens dispatched to expert i
                f = routing_map.float().sum(dim=0) / num_tokens  # [experts]
                # P_i = mean probability assigned to expert i across ALL tokens
                p_mean = probs.mean(dim=0)  # [experts]
                return (num_experts * (f * p_mean).sum()).item()

            # Case: index routing_map [tokens, top_k] with expert indices
            if probs.shape == routing_map.shape:
                routing_map = routing_map.to(torch.long)
                num_tokens = probs.shape[0]
                if num_tokens == 0:
                    return 0.0
                f = torch.zeros(num_experts, device=probs.device, dtype=torch.float32)
                p_mean = torch.zeros(num_experts, device=probs.device, dtype=torch.float32)
                n_slots = probs.shape[0] * probs.shape[1]
                flat_map = routing_map.flatten()
                for i in range(num_experts):
                    mask = flat_map == i
                    f[i] = mask.sum().item() / n_slots
                # P_i should be over ALL tokens — but we only have top-k probs here,
                # so this is an approximation
                p_mean = probs.mean(dim=0) if probs.shape[-1] == num_experts else torch.zeros(num_experts)
                return (num_experts * (f * p_mean).sum()).item()

            return 0.0
    except Exception:
        return 0.0


def collect_expert_stats(model, dataloader, num_batches: int, device):
    """Register hooks on MoE router and collect expert selection stats + aux_loss."""
    num_experts = model.config.num_moe_experts
    num_layers = model.config.num_layers
    top_k = model.config.moe_router_topk

    expert_counts = torch.zeros(num_layers, num_experts, device=device)
    aux_losses_per_batch = []

    captured = {"counts": expert_counts, "aux_list": aux_losses_per_batch, "logged_format": False}

    def make_router_hook(layer_idx):
        def hook(module, inp, outp):
            # Log the output format once for debugging
            if not captured["logged_format"]:
                captured["logged_format"] = True
                if isinstance(outp, tuple):
                    fmt = [(type(x).__name__, getattr(x, "shape", None), getattr(x, "dtype", None)) for x in outp]
                    logging.info("Router output format (layer %d): tuple of %d: %s", layer_idx, len(outp), fmt)
                else:
                    logging.info("Router output format (layer %d): %s shape=%s dtype=%s",
                                 layer_idx, type(outp).__name__,
                                 getattr(outp, "shape", None), getattr(outp, "dtype", None))

            if isinstance(outp, tuple) and len(outp) >= 2:
                probs, routing_map = outp[0], outp[1]
                if isinstance(probs, torch.Tensor) and isinstance(routing_map, torch.Tensor):
                    # Case 1: routing_map contains integer expert indices
                    if routing_map.dtype in (torch.long, torch.int32, torch.int64):
                        idx = routing_map.flatten()
                        for i in idx.cpu().tolist():
                            if 0 <= i < num_experts:
                                captured["counts"][layer_idx, i] += 1
                    # Case 2: routing_map is a bool or float binary map [tokens, experts]
                    elif routing_map.dtype in (torch.bool, torch.float32, torch.float16, torch.bfloat16):
                        # Binary routing map: 1.0 where expert is selected
                        if routing_map.dim() == 2 and routing_map.shape[-1] == num_experts:
                            selected = routing_map.bool()
                            for e in range(num_experts):
                                captured["counts"][layer_idx, e] += selected[:, e].sum().item()
                        # Could also be [tokens, top_k] with float expert indices
                        elif routing_map.dim() == 2 and routing_map.shape[-1] == top_k:
                            idx = routing_map.long().flatten()
                            for i in idx.cpu().tolist():
                                if 0 <= i < num_experts:
                                    captured["counts"][layer_idx, i] += 1

                    aux = _compute_aux_loss_from_probs_routing(probs, routing_map, num_experts)
                    if aux > 0:
                        captured["aux_list"].append(aux)

            # Case 3: single tensor output — try to extract top-k indices from input logits
            elif isinstance(outp, torch.Tensor) and outp.dim() == 2 and outp.shape[-1] == num_experts:
                # Router logits [tokens, num_experts] — take top-k
                _, top_idx = outp.topk(top_k, dim=-1)
                idx = top_idx.flatten()
                for i in idx.cpu().tolist():
                    if 0 <= i < num_experts:
                        captured["counts"][layer_idx, i] += 1

        return hook

    hooks = []
    mc = model.module if hasattr(model, "module") else model
    for i, layer in enumerate(mc.decoder.layers):
        if hasattr(layer, "mlp") and hasattr(layer.mlp, "router"):
            h = layer.mlp.router.register_forward_hook(make_router_hook(i))
            hooks.append(h)
        elif hasattr(layer, "mlp"):
            h = layer.mlp.register_forward_hook(make_router_hook(i))
            hooks.append(h)

    captured["total"] = 0
    try:
        with torch.no_grad():
            for bi, batch in enumerate(dataloader):
                if bi >= num_batches:
                    break
                if isinstance(batch, dict):
                    batch = {k: v.to(device) if isinstance(v, torch.Tensor) else v for k, v in batch.items()}
                else:
                    batch = type(batch)(v.to(device) if isinstance(v, torch.Tensor) else v for v in batch)
                _ = model.validation_step(batch, bi)
                if isinstance(batch, dict):
                    tokens = batch.get("tokens")
                    if tokens is None:
                        tokens = batch.get("input_ids")
                else:
                    tokens = batch[0] if batch else None
                if tokens is not None:
                    captured["total"] += tokens.numel()
    finally:
        for h in hooks:
            h.remove()

    aux_list = captured.get("aux_list", [])
    return expert_counts.cpu(), captured.get("total", 0), aux_list


def analyze_from_aux_loss(model, dataloader, num_batches: int, device):
    """Fallback: use aux_loss magnitude as load-balance proxy. Low aux = balanced."""
    aux_losses = []
    _logged_keys = [False]

    def extract_aux(out):
        if not isinstance(out, dict):
            return None
        for k in ("aux_loss", "val_aux_loss", "router_aux_loss", "load_balance_loss"):
            if k in out:
                al = out[k]
                if isinstance(al, torch.Tensor) and al.numel() > 0:
                    return al.mean().item() if al.numel() > 1 else al.item()
        # Nested: losses.aux_loss
        if "losses" in out and isinstance(out["losses"], dict) and "aux_loss" in out["losses"]:
            al = out["losses"]["aux_loss"]
            if isinstance(al, torch.Tensor) and al.numel() > 0:
                return al.mean().item() if al.numel() > 1 else al.item()
        return None

    with torch.no_grad():
        for bi, batch in enumerate(dataloader):
            if bi >= num_batches:
                break
            if isinstance(batch, dict):
                batch = {k: v.to(device) if isinstance(v, torch.Tensor) else v for k, v in batch.items()}
            out = model.validation_step(batch, bi)
            val = extract_aux(out)
            if val is not None:
                aux_losses.append(val)
            elif not _logged_keys[0]:
                logging.info("validation_step keys (first batch): %s", list(out.keys()) if isinstance(out, dict) else type(out))
                _logged_keys[0] = True
    return aux_losses


def main():
    _init_distributed()
    from megatron.core import parallel_state

    if not parallel_state.is_initialized():
        parallel_state.initialize_model_parallel(
            tensor_model_parallel_size=1,
            pipeline_model_parallel_size=1,
            virtual_pipeline_model_parallel_size=None,
            expert_model_parallel_size=1,
        )

    parser = argparse.ArgumentParser(description="Analyze MoE expert usage")
    parser.add_argument("--checkpoint", type=str, required=True)
    parser.add_argument("--config", type=str, required=True)
    parser.add_argument("--tokenizer", type=str, default="DOEJGI/GenomeOcean-4B")
    parser.add_argument("--data-path", type=str, required=True)
    parser.add_argument("--seq-length", type=int, default=1024)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--num-batches", type=int, default=20)
    parser.add_argument("--output-json", type=str, default=None, help="Path to write JSON results")
    args = parser.parse_args()

    logging.info("Loading MoE model from %s", args.checkpoint)
    model, tokenizer = load_moe_model(args)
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

    num_experts = model.config.num_moe_experts
    num_layers = model.config.num_layers
    top_k = model.config.moe_router_topk

    # Try to collect expert counts + aux_loss via router hooks
    logging.info("Running forward passes to collect expert usage...")
    expert_counts, total_tokens, aux_list = collect_expert_stats(model, val_loader, args.num_batches, device)

    if not aux_list:
        aux_list = analyze_from_aux_loss(model, val_loader, args.num_batches, device)

    # Report
    print("\n" + "=" * 60)
    print("MoE Expert Usage Analysis")
    print("=" * 60)
    print(f"Layers: {num_layers}, Experts: {num_experts}, Top-K: {top_k}")
    print(f"Batches: {args.num_batches}, Est. tokens: {total_tokens}")
    print()

    total_sel = expert_counts.sum()
    if total_sel > 0:
        # Per-layer stats
        for layer in range(num_layers):
            row = expert_counts[layer]
            pct = 100 * row / row.sum() if row.sum() > 0 else row
            ideal = 100 / num_experts
            std = pct.std().item()
            min_e, max_e = row.min().item(), row.max().item()
            min_idx, max_idx = row.argmin().item(), row.argmax().item()
            print(f"Layer {layer:2d}: min expert {min_idx}={min_e:.0f} ({pct[min_idx]:.1f}%), "
                  f"max expert {max_idx}={max_e:.0f} ({pct[max_idx]:.1f}%), std={std:.1f}% (ideal ~{ideal:.1f}% each)")
        print()
        # Global balance
        global_pct = 100 * expert_counts.sum(0) / expert_counts.sum()
        print("Global expert %:", " ".join(f"E{i}:{global_pct[i]:.1f}%" for i in range(num_experts)))
        imbalance = (global_pct.max() - global_pct.min()) / (100 / num_experts) if num_experts else 0
        print(f"Imbalance ratio (max-min)/ideal: {imbalance:.2f}x (1.0=perfect)")
    else:
        print("(No expert indices captured via hooks - check Megatron MoE output format)")

    if aux_list:
        avg_aux = sum(aux_list) / len(aux_list)
        print(f"\nAuxiliary (load balance) loss avg: {avg_aux:.4f}")
        print("  -> Minimum = 1.0 (perfect balance). Higher = more imbalanced.")
    else:
        print("\n(No aux_loss in validation_step output - check NeMo/Megatron format)")

    # Active params (MoE efficiency)
    total_params = sum(p.numel() for p in model.parameters())
    total_M = total_params / 1e6
    active_M = total_M  # fallback
    if hasattr(model, "config"):
        cfg = model.config
    else:
        mc = getattr(model, "module", model)
        cfg = getattr(mc, "config", None)
    if cfg and hasattr(cfg, "num_moe_experts"):
        num_experts = cfg.num_moe_experts
        top_k = getattr(cfg, "moe_router_topk", 2)
        h, f = cfg.hidden_size, cfg.ffn_hidden_size
        expert_per_layer = num_experts * (h * f * 2 + f * h)
        expert_total = cfg.num_layers * expert_per_layer
        shared_approx = max(0, total_params - expert_total)
        active_approx = shared_approx + int((top_k / num_experts) * expert_total)
        active_M = active_approx / 1e6
        print(f"\nParams: total={total_M:.1f}M, est. active (top-{top_k})={active_M:.0f}M")

    # Router weight analysis: are any experts getting much larger router weights?
    print("\nRouter weight analysis (per-expert norm):")
    mc = model.module if hasattr(model, "module") else model
    found = False
    for i, layer in enumerate(mc.decoder.layers):
        if hasattr(layer, "mlp") and hasattr(layer.mlp, "router"):
            w = layer.mlp.router.weight.data  # [num_experts, hidden]
            norms = w.norm(dim=1).cpu()
            std = norms.std().item()
            min_n, max_n = norms.min().item(), norms.max().item()
            print(f"  Layer {i:2d}: norm range [{min_n:.4f}, {max_n:.4f}], std={std:.4f}")
            found = True
    if not found:
        print("  (Router module not found in expected path)")
    print("=" * 60)

    if args.output_json:
        os.makedirs(os.path.dirname(args.output_json), exist_ok=True)
        # Build router weight norms data
        router_norms = {}
        mc2 = model.module if hasattr(model, "module") else model
        for i, layer in enumerate(mc2.decoder.layers):
            if hasattr(layer, "mlp") and hasattr(layer.mlp, "router"):
                w = layer.mlp.router.weight.data
                norms = w.norm(dim=1).cpu().tolist()
                router_norms[str(i)] = {
                    "norms": norms,
                    "min": min(norms),
                    "max": max(norms),
                    "std": float(torch.tensor(norms).std().item()),
                }
        result = {
            "model_name": os.path.basename(os.path.dirname(args.checkpoint or "")),
            "num_layers": num_layers,
            "num_experts": num_experts,
            "top_k": top_k,
            "expert_counts": expert_counts.tolist(),
            "global_pct": (100 * expert_counts.sum(0) / expert_counts.sum()).tolist() if expert_counts.sum() > 0 else [],
            "imbalance_ratio": float(imbalance) if total_sel > 0 else None,
            "avg_aux_loss": float(sum(aux_list) / len(aux_list)) if aux_list else None,
            "router_weight_norms": router_norms,
            "total_params_M": float(total_M),
            "active_params_M": float(active_M),
            "checkpoint": args.checkpoint,
            "config": args.config,
        }
        with open(args.output_json, "w") as f:
            json.dump(result, f, indent=2)
        logging.info("Results written to %s", args.output_json)


if __name__ == "__main__":
    main()
