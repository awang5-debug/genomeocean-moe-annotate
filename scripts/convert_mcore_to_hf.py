#!/usr/bin/env python3
"""
Convert Megatron-Core MoE checkpoint to HuggingFace MixtralForCausalLM format.

Reverse of the upcycle.py HF→MC mapping. Produces a standard HF model directory
that can be loaded with AutoModelForCausalLM without custom code.

Usage:
    python scripts/convert_mcore_to_hf.py \
        --checkpoint /path/to/pilot3_dropout05/stage1/step-step=49999 \
        --config configs/config_100m_moe.yaml \
        --output /path/to/hf_output_dir \
        --model-name "GenomeOcean-MoE-Upcycled"
"""

import argparse
import gc
import logging
import os
import sys

import torch
from omegaconf import OmegaConf

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


def init_distributed():
    """Initialize single-process distributed env for checkpoint loading."""
    if not torch.distributed.is_initialized():
        os.environ["MASTER_ADDR"] = "localhost"
        port = 29500 + int(os.environ.get("SLURM_JOB_ID", 0)) % 1000
        os.environ["MASTER_PORT"] = str(port)
        torch.distributed.init_process_group(backend="gloo", rank=0, world_size=1)


def init_parallel_state():
    """Initialize Megatron parallel state (TP=1, PP=1, EP=1)."""
    from megatron.core import parallel_state
    if not parallel_state.is_initialized():
        parallel_state.initialize_model_parallel(
            tensor_model_parallel_size=1,
            pipeline_model_parallel_size=1,
            virtual_pipeline_model_parallel_size=None,
            expert_model_parallel_size=1,
        )


def load_mcore_model(checkpoint_path: str, config_path: str, tokenizer_name: str = "DOEJGI/GenomeOcean-4B", seq_length: int = 1024):
    """Load Megatron-Core MoE model and return (model, config_dict)."""
    import torch.nn.functional as F
    from megatron.core import dist_checkpointing
    from megatron.core.tensor_parallel.random import model_parallel_cuda_manual_seed
    from transformers import AutoTokenizer
    from nemo.collections.llm.gpt.model.mixtral import MixtralConfig, MixtralModel

    yaml_conf = OmegaConf.load(config_path)
    model_conf = yaml_conf.model if "model" in yaml_conf else yaml_conf

    cfg = MixtralConfig(
        num_layers=model_conf.num_layers,
        hidden_size=model_conf.hidden_size,
        ffn_hidden_size=model_conf.ffn_hidden_size,
        num_attention_heads=model_conf.num_attention_heads,
        num_query_groups=model_conf.get("num_query_groups", model_conf.num_attention_heads),
        seq_length=seq_length,
        max_position_embeddings=model_conf.get("max_position_embeddings", 32768),
        num_moe_experts=model_conf.get("num_moe_experts", 8),
        moe_router_topk=model_conf.get("moe_router_topk", 2),
        moe_router_load_balancing_type=model_conf.get("moe_router_load_balancing_type", "aux_loss"),
        moe_aux_loss_coeff=model_conf.get("moe_aux_loss_coeff", 0.01),
        moe_router_pre_softmax=model_conf.get("moe_router_pre_softmax", False),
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
    # Tokenizer is required by configure_model() for vocab_size
    tokenizer = AutoTokenizer.from_pretrained(tokenizer_name, trust_remote_code=True, use_fast=True)
    model.tokenizer = tokenizer
    model.tokenizer.unique_identifiers = []
    model.tokenizer.eod = getattr(tokenizer, "eos_token_id", 0)
    model_parallel_cuda_manual_seed(seed=42, inference_rng_tracker=True)
    model.configure_model()

    # Unwrap to bare MC model
    mc_model = model
    while hasattr(mc_model, "module"):
        mc_model = mc_model.module

    # Find checkpoint path (may have weights/ subdir)
    ckpt_path = checkpoint_path
    weights_sub = os.path.join(ckpt_path, "weights")
    if os.path.isdir(weights_sub) and any(
        f.endswith(".distcp") for f in os.listdir(weights_sub)
    ):
        ckpt_path = weights_sub

    logging.info("Loading checkpoint from %s", ckpt_path)

    # Determine prefix order (training checkpoints use "module.", upcycle uses "")
    is_upcycle = "iter_0000001" in checkpoint_path or "upcycled" in checkpoint_path
    prefix_order = ("", "module.") if is_upcycle else ("module.", "")

    loaded_sd = None
    used_prefix = ""
    for prefix in prefix_order:
        sharded_state_dict = mc_model.sharded_state_dict(prefix=prefix)
        try:
            loaded_sd = dist_checkpointing.load(sharded_state_dict, ckpt_path)
            used_prefix = prefix
            logging.info("Loaded with prefix='%s'", prefix)
            break
        except Exception:
            logging.info("Load failed with prefix='%s', trying next", prefix)
            continue

    if loaded_sd is None:
        raise RuntimeError("Failed to load checkpoint with any prefix")

    # Copy loaded weights into model
    param_map = dict(mc_model.named_parameters())
    buf_map = dict(mc_model.named_buffers())
    with torch.no_grad():
        for key, tensor in loaded_sd.items():
            model_key = key[len(used_prefix):] if used_prefix and key.startswith(used_prefix) else key
            if model_key in param_map and param_map[model_key].shape == tensor.shape:
                param_map[model_key].copy_(tensor)
            elif model_key in buf_map and buf_map[model_key].shape == tensor.shape:
                buf_map[model_key].copy_(tensor)
    del loaded_sd
    gc.collect()

    config_dict = {
        "num_layers": model_conf.num_layers,
        "hidden_size": model_conf.hidden_size,
        "ffn_hidden_size": model_conf.ffn_hidden_size,
        "num_attention_heads": model_conf.num_attention_heads,
        "num_query_groups": model_conf.get("num_query_groups", model_conf.num_attention_heads),
        "num_moe_experts": model_conf.get("num_moe_experts", 8),
        "moe_router_topk": model_conf.get("moe_router_topk", 2),
        "max_position_embeddings": model_conf.get("max_position_embeddings", 32768),
        "rotary_base": model_conf.get("rotary_base", 1000000.0),
        "layernorm_epsilon": model_conf.get("layernorm_epsilon", 1e-5),
        "vocab_size": 4096,
    }

    return model, config_dict


def convert_state_dict(mc_state: dict, config: dict) -> dict:
    """Convert Megatron-Core state dict keys/values to HuggingFace format.

    For MoE (num_moe_experts > 1) → MixtralForCausalLM keys.
    For Dense (num_moe_experts == 1) → MistralForCausalLM keys.

    Key mappings (MC → HF):
        embedding.word_embeddings.weight → model.embed_tokens.weight
        decoder.final_layernorm.weight → model.norm.weight
        output_layer.weight → lm_head.weight
        decoder.layers.{i}.input_layernorm.weight → model.layers.{i}.input_layernorm.weight
        decoder.layers.{i}.pre_mlp_layernorm.weight → model.layers.{i}.post_attention_layernorm.weight
        decoder.layers.{i}.self_attention.linear_qkv.weight → q_proj, k_proj, v_proj (un-interleaved)
        decoder.layers.{i}.self_attention.linear_proj.weight → model.layers.{i}.self_attn.o_proj.weight
      MoE only:
        decoder.layers.{i}.mlp.router.weight → model.layers.{i}.block_sparse_moe.gate.weight
        decoder.layers.{i}.mlp.experts.local_experts.{e}.linear_fc1.weight → w1 (gate), w3 (up)
        decoder.layers.{i}.mlp.experts.local_experts.{e}.linear_fc2.weight → w2 (down)
      Dense only:
        decoder.layers.{i}.mlp.experts.local_experts.0.linear_fc1.weight → gate_proj, up_proj
        decoder.layers.{i}.mlp.experts.local_experts.0.linear_fc2.weight → down_proj
    """
    num_layers = config["num_layers"]
    hidden_size = config["hidden_size"]
    ffn_hidden_size = config["ffn_hidden_size"]
    num_heads = config["num_attention_heads"]
    num_query_groups = config["num_query_groups"]
    num_experts = config["num_moe_experts"]
    head_dim = hidden_size // num_heads
    heads_per_group = num_heads // num_query_groups
    is_dense = num_experts == 1

    hf_state = {}

    # --- Embeddings ---
    for key in mc_state:
        if "word_embeddings" in key and "weight" in key:
            hf_state["model.embed_tokens.weight"] = mc_state[key].clone()
            logging.info("  embed: %s -> model.embed_tokens.weight", key)
            break

    # --- Final layernorm ---
    for key in mc_state:
        if "final_layernorm" in key and "weight" in key:
            hf_state["model.norm.weight"] = mc_state[key].clone()
            logging.info("  final_norm: %s -> model.norm.weight", key)
            break

    # --- Output layer ---
    for key in mc_state:
        if "output_layer" in key and "weight" in key:
            hf_state["lm_head.weight"] = mc_state[key].clone()
            logging.info("  output: %s -> lm_head.weight", key)
            break

    # --- Per-layer ---
    for i in range(num_layers):
        mc_prefix = f"decoder.layers.{i}"
        hf_prefix = f"model.layers.{i}"

        # Input layernorm
        for suffix in [".self_attention.linear_qkv.layer_norm_weight", ".input_layernorm.weight"]:
            key = f"{mc_prefix}{suffix}"
            if key in mc_state:
                hf_state[f"{hf_prefix}.input_layernorm.weight"] = mc_state[key].clone()
                break

        # Post-attention layernorm (pre-MLP)
        for suffix in [".pre_mlp_layernorm.weight", ".post_attention_layernorm.weight"]:
            key = f"{mc_prefix}{suffix}"
            if key in mc_state:
                hf_state[f"{hf_prefix}.post_attention_layernorm.weight"] = mc_state[key].clone()
                break

        # QKV: un-interleave fused QKV -> separate Q, K, V
        qkv_key = f"{mc_prefix}.self_attention.linear_qkv.weight"
        if qkv_key in mc_state:
            qkv = mc_state[qkv_key]  # [(heads_per_group + 2) * num_groups * head_dim, hidden]

            # Reshape to [num_groups, heads_per_group + 1(K) + 1(V), head_dim, hidden]
            qkv = qkv.view(num_query_groups, heads_per_group + 2, head_dim, hidden_size)

            # Split: Q = [:, :heads_per_group, :, :], K = [:, heads_per_group, :, :], V = [:, heads_per_group+1, :, :]
            q = qkv[:, :heads_per_group, :, :].reshape(-1, hidden_size)  # [num_heads * head_dim, hidden]
            k = qkv[:, heads_per_group, :, :].reshape(-1, hidden_size)    # [num_groups * head_dim, hidden]
            v = qkv[:, heads_per_group + 1, :, :].reshape(-1, hidden_size)  # [num_groups * head_dim, hidden]

            hf_state[f"{hf_prefix}.self_attn.q_proj.weight"] = q
            hf_state[f"{hf_prefix}.self_attn.k_proj.weight"] = k
            hf_state[f"{hf_prefix}.self_attn.v_proj.weight"] = v

        # Output projection
        proj_key = f"{mc_prefix}.self_attention.linear_proj.weight"
        if proj_key in mc_state:
            hf_state[f"{hf_prefix}.self_attn.o_proj.weight"] = mc_state[proj_key].clone()

        if is_dense:
            # Dense: single expert maps to Mistral MLP (no router)
            fc1_key = f"{mc_prefix}.mlp.experts.local_experts.0.linear_fc1.weight"
            if fc1_key in mc_state:
                fc1 = mc_state[fc1_key]  # [2 * ffn_hidden, hidden]
                hf_state[f"{hf_prefix}.mlp.gate_proj.weight"] = fc1[:ffn_hidden_size, :]
                hf_state[f"{hf_prefix}.mlp.up_proj.weight"] = fc1[ffn_hidden_size:, :]

            fc2_key = f"{mc_prefix}.mlp.experts.local_experts.0.linear_fc2.weight"
            if fc2_key in mc_state:
                hf_state[f"{hf_prefix}.mlp.down_proj.weight"] = mc_state[fc2_key].clone()
        else:
            # MoE: router + multiple experts
            router_key = f"{mc_prefix}.mlp.router.weight"
            if router_key in mc_state:
                hf_state[f"{hf_prefix}.block_sparse_moe.gate.weight"] = mc_state[router_key].clone()

            for e in range(num_experts):
                # linear_fc1 is fused [gate; up] = [2 * ffn_hidden, hidden]
                fc1_key = f"{mc_prefix}.mlp.experts.local_experts.{e}.linear_fc1.weight"
                if fc1_key in mc_state:
                    fc1 = mc_state[fc1_key]  # [2 * ffn_hidden, hidden]
                    gate_proj = fc1[:ffn_hidden_size, :]   # first half = gate
                    up_proj = fc1[ffn_hidden_size:, :]      # second half = up
                    hf_state[f"{hf_prefix}.block_sparse_moe.experts.{e}.w1.weight"] = gate_proj
                    hf_state[f"{hf_prefix}.block_sparse_moe.experts.{e}.w3.weight"] = up_proj

                # linear_fc2 = down projection
                fc2_key = f"{mc_prefix}.mlp.experts.local_experts.{e}.linear_fc2.weight"
                if fc2_key in mc_state:
                    hf_state[f"{hf_prefix}.block_sparse_moe.experts.{e}.w2.weight"] = mc_state[fc2_key].clone()

        if i == 0:
            logging.info("  Layer 0 converted (%d HF keys so far)", len(hf_state))

    logging.info("Conversion complete: %d HF keys (mode: %s)", len(hf_state), "dense" if is_dense else "moe")
    return hf_state


def create_hf_config(config: dict, model_name: str):
    """Create HuggingFace config — MistralConfig for dense, MixtralConfig for MoE."""
    is_dense = config["num_moe_experts"] == 1

    if is_dense:
        from transformers import MistralConfig as HFMistralConfig
        return HFMistralConfig(
            vocab_size=config["vocab_size"],
            hidden_size=config["hidden_size"],
            intermediate_size=config["ffn_hidden_size"],
            num_hidden_layers=config["num_layers"],
            num_attention_heads=config["num_attention_heads"],
            num_key_value_heads=config["num_query_groups"],
            max_position_embeddings=config["max_position_embeddings"],
            rope_theta=config["rotary_base"],
            rms_norm_eps=config["layernorm_epsilon"],
            hidden_act="silu",
            attention_dropout=0.0,
            torch_dtype="bfloat16",
            tie_word_embeddings=False,
            sliding_window=None,
            bos_token_id=1,
            eos_token_id=2,
            pad_token_id=3,
        )
    else:
        from transformers import MixtralConfig as HFMixtralConfig
        return HFMixtralConfig(
            vocab_size=config["vocab_size"],
            hidden_size=config["hidden_size"],
            intermediate_size=config["ffn_hidden_size"],
            num_hidden_layers=config["num_layers"],
            num_attention_heads=config["num_attention_heads"],
            num_key_value_heads=config["num_query_groups"],
            num_local_experts=config["num_moe_experts"],
            num_experts_per_tok=config["moe_router_topk"],
            max_position_embeddings=config["max_position_embeddings"],
            rope_theta=config["rotary_base"],
            rms_norm_eps=config["layernorm_epsilon"],
            hidden_act="silu",
            attention_dropout=0.0,
            torch_dtype="bfloat16",
            tie_word_embeddings=False,
            sliding_window=None,
            bos_token_id=1,
            eos_token_id=2,
            pad_token_id=3,
        )


def main():
    parser = argparse.ArgumentParser(
        description="Convert Megatron-Core MoE checkpoint to HuggingFace Mixtral format"
    )
    parser.add_argument("--checkpoint", required=True, help="MC checkpoint directory")
    parser.add_argument("--config", required=True, help="MoE YAML config path")
    parser.add_argument("--output", required=True, help="Output HF model directory")
    parser.add_argument("--model-name", default="GenomeOcean-MoE", help="Model name for config")
    parser.add_argument("--tokenizer", default="DOEJGI/GenomeOcean-4B", help="Tokenizer to copy")
    args = parser.parse_args()

    logging.info("=== Megatron-Core MoE -> HuggingFace Mixtral Converter ===")

    # Step 1: Load MC model
    logging.info("Step 1: Loading Megatron-Core checkpoint...")
    init_distributed()
    init_parallel_state()
    mc_model, config_dict = load_mcore_model(args.checkpoint, args.config, args.tokenizer)
    mc_model = mc_model.cpu()

    # Get bare MC state dict
    mc_inner = mc_model
    while hasattr(mc_inner, "module"):
        mc_inner = mc_inner.module
    mc_state = dict(mc_inner.named_parameters())
    mc_state.update(dict(mc_inner.named_buffers()))
    logging.info("Extracted %d MC keys", len(mc_state))

    # Step 2: Convert state dict
    logging.info("Step 2: Converting weights...")
    hf_state = convert_state_dict(mc_state, config_dict)
    del mc_state, mc_model
    gc.collect()

    # Step 3: Create HF model and load weights
    is_dense = config_dict["num_moe_experts"] == 1
    if is_dense:
        logging.info("Step 3: Creating HuggingFace MistralForCausalLM (dense, 1 expert)...")
        from transformers import MistralForCausalLM
        hf_config = create_hf_config(config_dict, args.model_name)
        hf_model = MistralForCausalLM(hf_config)
    else:
        logging.info("Step 3: Creating HuggingFace MixtralForCausalLM (MoE, %d experts)...", config_dict["num_moe_experts"])
        from transformers import MixtralForCausalLM
        hf_config = create_hf_config(config_dict, args.model_name)
        hf_model = MixtralForCausalLM(hf_config)
    hf_model_state = hf_model.state_dict()

    # Verify all HF keys are covered
    missing = [k for k in hf_model_state if k not in hf_state]
    extra = [k for k in hf_state if k not in hf_model_state]
    if missing:
        logging.warning("Missing %d HF keys: %s", len(missing), missing[:5])
    if extra:
        logging.warning("Extra %d keys not in HF model: %s", len(extra), extra[:5])
    logging.info(
        "Key coverage: %d / %d HF keys matched",
        len(hf_model_state) - len(missing),
        len(hf_model_state),
    )

    # Load and verify
    result = hf_model.load_state_dict(hf_state, strict=False)
    if result.missing_keys:
        logging.warning("Still missing after load: %s", result.missing_keys[:5])
    if result.unexpected_keys:
        logging.warning("Unexpected keys: %s", result.unexpected_keys[:5])

    # Step 4: Save
    logging.info("Step 4: Saving to %s ...", args.output)
    os.makedirs(args.output, exist_ok=True)
    hf_model.save_pretrained(args.output, safe_serialization=True)

    # Copy tokenizer
    logging.info("Copying tokenizer from %s ...", args.tokenizer)
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(args.tokenizer, trust_remote_code=True)
    tokenizer.save_pretrained(args.output)

    logging.info("=== Done! HF model saved to %s ===", args.output)

    # Quick sanity check: count params
    total = sum(p.numel() for p in hf_model.parameters())
    logging.info("Total parameters: %d (%.1fM)", total, total / 1e6)


if __name__ == "__main__":
    main()
