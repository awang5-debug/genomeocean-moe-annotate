#!/usr/bin/env python3
"""
Upcycle dense GenomeOcean models to Mixtral-style MoE architecture - V3.

This version saves checkpoints in a format compatible with NeMo's distributed
training by using a simple PyTorch state dict. NeMo's training script will
automatically handle resharding during load based on the parallelism config.

"""

import argparse
import gc
import logging
import os
from pathlib import Path

import torch
from omegaconf import OmegaConf
from transformers import MistralForCausalLM

from nemo.collections.common.tokenizers.huggingface.auto_tokenizer import AutoTokenizer as NeMoAutoTokenizer
from nemo.collections.llm.gpt.model.mixtral import MixtralConfig, MixtralModel
from megatron.core.transformer.transformer_config import TransformerConfig
from megatron.core.models.gpt.gpt_model import GPTModel
from megatron.core import dist_checkpointing

VERSION = "3.1-structured"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

# GPU is needed only for NeMo model init; we move to CPU before conversion.
# Do NOT set CUDA_VISIBLE_DEVICES="" - it breaks configure_model().
DEVICE = "cpu"


def get_memory_usage_gb() -> float:
    """Get current process RAM usage in GB."""
    import psutil
    return psutil.Process(os.getpid()).memory_info().rss / (1024 ** 3)


def log_memory(msg: str) -> None:
    """Log current RAM usage."""
    logging.info(f"Memory ({msg}): RAM={get_memory_usage_gb():.2f}GB")


def create_moe_config_from_yaml(config_path: Path) -> MixtralConfig:
    """Create MoE config from YAML file."""
    yaml_conf = OmegaConf.load(config_path)
    if "model" in yaml_conf:
        yaml_conf = yaml_conf.model
    
    return MixtralConfig(
        num_layers=yaml_conf.num_layers,
        hidden_size=yaml_conf.hidden_size,
        ffn_hidden_size=yaml_conf.ffn_hidden_size,
        num_attention_heads=yaml_conf.num_attention_heads,
        num_query_groups=yaml_conf.get("num_query_groups", yaml_conf.num_attention_heads),
        num_moe_experts=yaml_conf.get("num_moe_experts", None),
        moe_router_topk=yaml_conf.get("moe_router_topk", 2),
        max_position_embeddings=yaml_conf.get("max_position_embeddings", 4096),
        seq_length=yaml_conf.get("seq_length", 4096),
        use_cpu_initialization=True,
        perform_initialization=False,
        bf16=True,
        params_dtype=torch.bfloat16,
        fp8=None,
        # Propagate Architecture Configs
        normalization=yaml_conf.get("normalization", "RMSNorm"),
        transformer_impl=yaml_conf.get("transformer_impl", "transformer_engine"),
        activation_func=yaml_conf.get("activation_func", "silu"),
        gated_linear_unit=yaml_conf.get("gated_linear_unit", True),
        bias_activation_fusion=yaml_conf.get("bias_activation_fusion", False),
    )


def convert_hf_to_moe_state(
    source_state: dict,
    target_model: MixtralModel,
    num_layers: int,
    num_experts: int,
    drop_rate: float,
    strategy: str,
    noise_mag: float,
) -> None:
    """Convert HuggingFace dense state dict to NeMo MoE format."""
    cpu_generator = torch.Generator(device="cpu")
    cpu_generator.manual_seed(42)
    
    target_state = target_model.state_dict()
    logging.info(f"Converting {len(source_state)} source keys to {len(target_state)} target keys")
    logging.info(f"Using strategy: {strategy}")
    
    matched_src_keys = set()
    matched_tgt_keys = set()
    
    def safe_copy(src_key, tgt_key, src_dict, tgt_dict):
        """Safely copy tensor with size mismatch handling."""
        if src_key not in src_dict:
            logging.debug(f"  [MISS] Source key not found: {src_key}")
            return False
        if tgt_key not in tgt_dict:
            logging.debug(f"  [MISS] Target key not found: {tgt_key}")
            return False
            
        src_tensor, tgt_tensor = src_dict[src_key], tgt_dict[tgt_key]
        matched_src_keys.add(src_key)
        matched_tgt_keys.add(tgt_key)
        
        if src_tensor.shape != tgt_tensor.shape:
            logging.info(f"  [SHAPE MISMATCH] Resizing {src_key} {src_tensor.shape} -> {tgt_key} {tgt_tensor.shape}")
            min_size = [min(s, t) for s, t in zip(src_tensor.shape, tgt_tensor.shape)]
            if len(min_size) == 1:
                tgt_tensor[:min_size[0]].copy_(src_tensor[:min_size[0]])
            elif len(min_size) == 2:
                tgt_tensor[:min_size[0], :min_size[1]].copy_(src_tensor[:min_size[0], :min_size[1]])
            else:
                logging.error(f"    Cannot resize high-dim tensor {src_key}")
                return False
        else:
            tgt_tensor.copy_(src_tensor)
        logging.info(f"  [COPY] {src_key} -> {tgt_key}")
        return True
    
    # Find key patterns
    embed_keys = [k for k in target_state.keys() if 'embed' in k.lower()]
    norm_keys = [k for k in target_state.keys() if 'norm' in k.lower()]
    output_keys = [k for k in target_state.keys() if 'output' in k.lower() or 'lm_head' in k.lower()]
    
    # Copy embeddings
    for embed_key in embed_keys:
        if 'word' in embed_key.lower() and 'weight' in embed_key:
            safe_copy("model.embed_tokens.weight", embed_key, source_state, target_state)
            break
    
    # Copy final norm
    for norm_key in norm_keys:
        if 'final' in norm_key.lower() and 'weight' in norm_key:
            safe_copy("model.norm.weight", norm_key, source_state, target_state)
            break
    
    # Copy output layer
    for out_key in output_keys:
        if 'weight' in out_key:
            safe_copy("lm_head.weight", out_key, source_state, target_state)
            break
    
    
    # Determine layer prefix
    layer_prefix = None
    
    cfg = target_model.config
    num_heads = cfg.num_attention_heads
    num_query_groups = cfg.num_query_groups
    
    for k in target_state.keys():
        if '.layers.0.' in k:
            layer_prefix = k.split('.layers.')[0]
            break
    
    # Process each layer
    for i in range(num_layers):
        hf = f"model.layers.{i}"
        nemo = f"{layer_prefix}.layers.{i}" if layer_prefix else f"decoder.layers.{i}"
        
        # Input layernorm
        for suffix in [".self_attention.linear_qkv.layer_norm_weight", ".input_layernorm.weight"]:
            tgt_key = f"{nemo}{suffix}"
            if tgt_key in target_state:
                safe_copy(f"{hf}.input_layernorm.weight", tgt_key, source_state, target_state)
                break
        
        # Post attention layernorm
        for suffix in [".pre_mlp_layernorm.weight", ".post_attention_layernorm.weight"]:
            tgt_key = f"{nemo}{suffix}"
            if tgt_key in target_state:
                safe_copy(f"{hf}.post_attention_layernorm.weight", tgt_key, source_state, target_state)
                break
        
        # QKV projection
        q_key, k_key, v_key = f"{hf}.self_attn.q_proj.weight", f"{hf}.self_attn.k_proj.weight", f"{hf}.self_attn.v_proj.weight"
        qkv_tgt = f"{nemo}.self_attention.linear_qkv.weight"
        if qkv_tgt in target_state and all(k in source_state for k in [q_key, k_key, v_key]):
            q = source_state[q_key] # [num_heads * head_dim, hidden]
            k = source_state[k_key] # [num_groups * head_dim, hidden]
            v = source_state[v_key] # [num_groups * head_dim, hidden]
            
            head_dim = q.shape[0] // num_heads
            num_groups = num_query_groups
            heads_per_group = num_heads // num_groups
            hidden_size = q.shape[1]
            
            # Reshape to [Groups, HeadsPerGroup, HeadDim, Hidden]
            q = q.view(num_groups, heads_per_group, head_dim, hidden_size)
            k = k.view(num_groups, 1, head_dim, hidden_size)
            v = v.view(num_groups, 1, head_dim, hidden_size)
            
            # Interleave: [Groups, (Q_heads + K + V), HeadDim, Hidden]
            qkv = torch.cat([q, k, v], dim=1)
            
            # Flatten to [ (HeadsPerGroup+2)*Groups*HeadDim, Hidden ]
            qkv = qkv.reshape(-1, hidden_size)
            
            target_state[qkv_tgt].copy_(qkv)
            matched_src_keys.update([q_key, k_key, v_key])
            matched_tgt_keys.add(qkv_tgt)
            logging.info(f"  [COPY-QKV-INTERLEAVED] {q_key}, {k_key}, {v_key} -> {qkv_tgt}")
        else:
            if i == 0:
                logging.warning(f"  [MISS] QKV weights failed for layer 0: {qkv_tgt}")

        # Output projection
        o_tgt = f"{nemo}.self_attention.linear_proj.weight"
        if o_tgt in target_state:
            if not safe_copy(f"{hf}.self_attn.o_proj.weight", o_tgt, source_state, target_state):
                if i == 0:
                    logging.warning(f"  [MISS] Output projection failed for layer 0: {o_tgt}")
        
        # MLP Conversion
        gate_key, up_key, down_key = f"{hf}.mlp.gate_proj.weight", f"{hf}.mlp.up_proj.weight", f"{hf}.mlp.down_proj.weight"
        if all(k in source_state for k in [gate_key, up_key, down_key]):
            # Get source weights
            gate_weight = source_state[gate_key]  # [dense_ffn, hidden]
            up_weight = source_state[up_key]      # [dense_ffn, hidden]
            down_weight = source_state[down_key]  # [hidden, dense_ffn]
            
            # --- STRATEGY: DENSE (Baseline) ---
            if strategy == "dense":
                # Map directly to local MLP
                # MCore Dense MLP keys: linear_fc1.weight (Gate|Up), linear_fc2.weight (Down)
                fc1_tgt = f"{nemo}.mlp.linear_fc1.weight"
                fc2_tgt = f"{nemo}.mlp.linear_fc2.weight"
                
                if fc1_tgt in target_state:
                     # Concat Gate and Up
                     fc1_w = torch.cat([gate_weight, up_weight], dim=0)
                     target_state[fc1_tgt].copy_(fc1_w)
                     matched_tgt_keys.add(fc1_tgt)
                     matched_src_keys.update([gate_key, up_key])
                
                if fc2_tgt in target_state:
                    target_state[fc2_tgt].copy_(down_weight)
                    matched_tgt_keys.add(fc2_tgt)
                    matched_src_keys.add(down_key)

                # Handle potential internal MLP LayerNorm (MCore quirk)
                # Map HF/Dense 'post_attention_layernorm' -> MCore 'mlp.linear_fc1.layer_norm'
                source_ln_base = f"{hf}.post_attention_layernorm"

                for ln_suffix in ["layer_norm_weight", "layer_norm_bias"]:
                     fc1_ln_target = f"{nemo}.mlp.linear_fc1.{ln_suffix}"
                     
                     # Source Key
                     hf_suffix = "weight" if "weight" in ln_suffix else "bias"
                     source_ln_key = f"{source_ln_base}.{hf_suffix}"

                     if fc1_ln_target in target_state and fc1_ln_target not in matched_tgt_keys:
                         if source_ln_key in source_state:
                              logging.info(f"  [COPY] Mapping {source_ln_key} -> {fc1_ln_target}")
                              target_state[fc1_ln_target].copy_(source_state[source_ln_key])
                              matched_tgt_keys.add(fc1_ln_target)
                         else:
                              if "weight" in ln_suffix:
                                  logging.info(f"  [INIT] Initializing internal MLP LayerNorm: {fc1_ln_target} to 1.0 (Source missing)")
                                  target_state[fc1_ln_target].fill_(1.0)
                              else:
                                  logging.info(f"  [INIT] Initializing internal MLP LayerNorm Bias: {fc1_ln_target} to 0.0 (Source missing)")
                                  target_state[fc1_ln_target].zero_()
                              matched_tgt_keys.add(fc1_ln_target)

            
            # --- STRATEGY: MOE (Upcycling) ---
            else:
                dense_ffn = gate_weight.shape[0]
                # Check for existing experts (safeguard)
                if not any('experts' in k for k in target_state.keys() if nemo in k):
                    if i == 0: logging.warning("Strategy is MoE but no experts found in target model!")
                    continue

                moe_ffn = target_model.config.ffn_hidden_size
                hidden_dim = gate_weight.shape[1]

                if i == 0:
                    logging.info(f"Upcycling MLP: Source FFN={dense_ffn}, Target FFN={moe_ffn}, Strategy={strategy}")
                    if strategy == "dropout":
                        logging.info(f"  Drop-Upcycling (r={drop_rate}): μ,σ from *dropped* subset only; fill with N(μ,σ²) (paper Step 2)")
                    if strategy == "noise":
                        logging.info(f"  Noise (Muennighoff et al.): copy dense + add N(0, {noise_mag}) to 50%% of weights per FFN")
                
                eff_drop_rate = drop_rate if strategy == "dropout" else 0.0
                
                for e in range(num_experts):
                    # 1. Create Expert-wise mask
                    if strategy == "dropout":
                        neuron_mask = torch.empty(dense_ffn, device="cpu").bernoulli_(1 - eff_drop_rate)
                        scale = 1.0 
                    elif strategy == "noise":
                        neuron_mask = torch.ones(dense_ffn, device="cpu")
                        scale = 1.0
                    elif strategy == "mcore":
                        # MCore Upcycling Logic (ref: upcycling_utils.py)
                        # granularity = dense_ffn // moe_ffn
                        # expansion_rate = num_experts // granularity
                        # scale = granularity ** (1/2) (for SwiGLU 1/2? No 1/3? Code says 1/3 for GLU, 1/2 for others)
                        # params = params * scale * expansion_rate
                        
                        granularity = dense_ffn // moe_ffn
                        expansion_rate = num_experts // granularity
                        
                        # Assuming SwiGLU (gated_linear_unit=True)
                        # MCore code: if gated_linear_unit: scale = moe_activation_scale ** (1/3)
                        # moe_activation_scale = granularity (if not pre_softmax)
                        scale = granularity ** (1.0/3.0)
                        
                        neuron_mask = torch.ones(dense_ffn, device="cpu")
                        
                        # Apply expansion rate scaling (This is the big difference)
                        scale = scale * expansion_rate
                        
                        if i == 0 and e == 0:
                            logging.info(f"  [MCORE-LOGIC] Granularity={granularity}, Expansion={expansion_rate}, Total Scale={scale}")
                    else: # control or naive
                        neuron_mask = torch.ones(dense_ffn, device="cpu")
                        scale = 1.0

                    # 2. Prepare Source Weights (Pruned & Scaled)
                    if strategy == "dropout":
                        # Paper Step 2: μ, σ from the *dropped* subset only (selected indices to drop)
                        drop_idx = (1 - neuron_mask).bool()
                        mask_1 = neuron_mask.unsqueeze(1)
                        mask_0 = (1 - neuron_mask).unsqueeze(1)
                        mask_1_out = neuron_mask.unsqueeze(0)
                        mask_0_out = (1 - neuron_mask).unsqueeze(0)
                        # Gate/Up: dropped rows
                        dropped_g = gate_weight[drop_idx, :]
                        dropped_u = up_weight[drop_idx, :]
                        mu_g = dropped_g.mean().item() if dropped_g.numel() > 0 else 0.0
                        std_g = max(dropped_g.std().item(), 1e-6) if dropped_g.numel() > 0 else 1.0
                        mu_u = dropped_u.mean().item() if dropped_u.numel() > 0 else 0.0
                        std_u = max(dropped_u.std().item(), 1e-6) if dropped_u.numel() > 0 else 1.0
                        gate_w = gate_weight * mask_1 * scale + mask_0 * (mu_g + std_g * torch.randn_like(gate_weight))
                        up_w = up_weight * mask_1 * scale + mask_0 * (mu_u + std_u * torch.randn_like(up_weight))
                        # Down: dropped columns
                        dropped_d = down_weight[:, drop_idx]
                        mu_d = dropped_d.mean().item() if dropped_d.numel() > 0 else 0.0
                        std_d = max(dropped_d.std().item(), 1e-6) if dropped_d.numel() > 0 else 1.0
                        down_w = down_weight * mask_1_out * scale + mask_0_out * (mu_d + std_d * torch.randn_like(down_weight))
                    else:
                        gate_w = gate_weight * neuron_mask.unsqueeze(1) * scale
                        up_w = up_weight * neuron_mask.unsqueeze(1) * scale
                        down_w = down_weight * neuron_mask.unsqueeze(0) * scale
                    
                    if strategy == "noise":
                        # Muennighoff et al.: add N(0, 0.02) to 50% of weights in each FFN (element-wise)
                        mask_50 = torch.empty_like(gate_w).bernoulli_(0.5)
                        gate_w = gate_w + mask_50 * (noise_mag * torch.randn_like(gate_w))
                        mask_50_u = torch.empty_like(up_w).bernoulli_(0.5)
                        up_w = up_w + mask_50_u * (noise_mag * torch.randn_like(up_w))
                        mask_50_d = torch.empty_like(down_w).bernoulli_(0.5)
                        down_w = down_w + mask_50_d * (noise_mag * torch.randn_like(down_w))

                    # 3. Construct Fused Weights [Gate; Up]
                    fc1_w_source = torch.cat([gate_w, up_w], dim=0) # [2*dense_ffn, hidden]
                    fc2_w_source = down_w # [hidden, dense_ffn]

                    # 4. Map to Target State
                    for fc1_key in [f"{nemo}.mlp.experts.local_experts.{e}.linear_fc1.weight", f"{nemo}.mlp.experts.{e}.linear_fc1.weight"]:
                        if fc1_key in target_state:
                            tgt_fc1 = target_state[fc1_key]
                            tgt_fc1[:dense_ffn].copy_(gate_w)
                            tgt_fc1[moe_ffn : moe_ffn + dense_ffn].copy_(up_w)
                            matched_tgt_keys.add(fc1_key)
                            matched_src_keys.update([gate_key, up_key])
                            break


                    for fc2_key in [f"{nemo}.mlp.experts.local_experts.{e}.linear_fc2.weight", f"{nemo}.mlp.experts.{e}.linear_fc2.weight"]:
                        if fc2_key in target_state:
                            target_state[fc2_key][:, :dense_ffn].copy_(down_w)
                            matched_tgt_keys.add(fc2_key)
                            matched_src_keys.add(down_key)
                            break
                    
                    # Handle Expert Internal LayerNorms
                    # Map HF/Dense 'post_attention_layernorm' -> MCore 'mlp.linear_fc1.layer_norm'
                    source_ln_base = f"{hf}.post_attention_layernorm"

                    for fc1_key_base in [f"{nemo}.mlp.experts.local_experts.{e}.linear_fc1", f"{nemo}.mlp.experts.{e}.linear_fc1"]:
                        for ln_suffix in ["layer_norm_weight", "layer_norm_bias"]:
                            # Target Key (MCore Checkpoint Key)
                            fc1_ln_target = f"{fc1_key_base}.{ln_suffix}"
                            
                            # Source Key (HF Key)
                            # weight -> weight, bias -> bias
                            # MCore uses 'layer_norm_weight', HF uses 'weight'
                            hf_suffix = "weight" if "weight" in ln_suffix else "bias"
                            source_ln_key = f"{source_ln_base}.{hf_suffix}"

                            if fc1_ln_target in target_state and fc1_ln_target not in matched_tgt_keys:
                                if source_ln_key in source_state:
                                    if e == 0: 
                                        logging.info(f"  [COPY] Mapping {source_ln_key} -> {fc1_ln_target} (Expert {e})")
                                    
                                    target_state[fc1_ln_target].copy_(source_state[source_ln_key])
                                    matched_tgt_keys.add(fc1_ln_target)
                                else:
                                    # Fallback if source key absent (unlikely for standard HF models)
                                    logging.warning(f"  [MISS] Could not find source LN: {source_ln_key} for target {fc1_ln_target}")
                                    if "weight" in ln_suffix:
                                         target_state[fc1_ln_target].fill_(1.0)
                                    else:
                                         target_state[fc1_ln_target].zero_()
                                    matched_tgt_keys.add(fc1_ln_target)

            
                # Initialize router weights with small random values
                router_key = f"{nemo}.mlp.router.weight"
                if router_key in target_state:
                     target_state[router_key].normal_(mean=0.0, std=0.02)
                     matched_tgt_keys.add(router_key)

        elif i == 0:
            logging.warning(f"MLP weights not found for layer {i} in source model!")

        
        if i % 4 == 0:
            gc.collect()
            log_memory(f"layer {i}/{num_layers - 1}")
    
    # Final Summary Report
    missing_tgt = [k for k in target_state.keys() if k not in matched_tgt_keys and 'weight' in k]
    unmatched_src = [k for k in source_state.keys() if k not in matched_src_keys]
    
    logging.info("=" * 40)
    logging.info("UPCYCLING SUMMARY")
    logging.info(f"  Matched Targets: {len(matched_tgt_keys)} / {len([k for k in target_state.keys() if 'weight' in k])}")
    logging.info(f"  Unmatched Source Keys: {len(unmatched_src)}")
    if missing_tgt:
        logging.warning(f"  MISSING TARGET WEIGHTS ({len(missing_tgt)}): {missing_tgt[:10]}...")
    if len(matched_tgt_keys) == 0:
        logging.error("  CRITICAL: No weights were matched! The MoE model will be random.")
    logging.info("=" * 40)

    target_model.load_state_dict(target_state, strict=False)
    logging.info("State dict loaded into model")


def convert_mcore_to_moe_state(
    source_state: dict,
    target_model: MixtralModel,
    num_experts: int,
    drop_rate: float,
    strategy: str,
    noise_mag: float,
) -> None:
    """Convert Megatron-Core dense state dict to NeMo MoE format."""
    logging.info(f"Converting MCore Dense -> MoE with strategy: {strategy}")
    
    target_state = target_model.state_dict()
    matched_src_keys = set()
    matched_tgt_keys = set()
    
    layer_prefix = "decoder.layers" # Standard MCore
    
    # 1. Copy Non-MLP Layers (Identity Mapping)
    # Embeddings, Norms, Attention
    for key in source_state:
        # Skip MLP keys
        if ".mlp." in key:
            continue
            
        # For other keys, they should match directly if architecture is same
        # e.g. decoder.layers.0.self_attention.linear_qkv.weight
        if key in target_state:
            target_state[key].copy_(source_state[key])
            matched_src_keys.add(key)
            matched_tgt_keys.add(key)
        else:
            # Handle potential mismatch like 'model.' vs 'decoder.' if wrappers exist
            # But MCore GPTModel usually starts with 'decoder.' or 'embedding.'
            pass

    # 2. Upcycle MLPs
    # MCore Dense: decoder.layers.X.mlp.linear_fc1.weight (Gate+Up), .linear_fc2.weight (Down)
    # MCore MoE:   decoder.layers.X.mlp.experts.local_experts.E.linear_fc1.weight
    
    num_layers = target_model.config.num_layers
    
    for i in range(num_layers):
        dense_fc1_key = f"{layer_prefix}.{i}.mlp.linear_fc1.weight"
        dense_fc2_key = f"{layer_prefix}.{i}.mlp.linear_fc2.weight"
        
        if dense_fc1_key not in source_state:
            logging.warning(f"  [MISS] Dense MLP FC1 not found: {dense_fc1_key}")
            continue
            
        gate_up_weight = source_state[dense_fc1_key] # [2*hidden_ffn, hidden]
        down_weight = source_state[dense_fc2_key]    # [hidden, hidden_ffn]
        
        # MCore FC1 is concatenated Gate|Up ? Or Up|Gate?
        # Standard SwiGLU in Megatron is [Gate, Up] or [Up, Gate].
        # We assume standard consistency (Source and Target use same convention).
        
        dense_ffn_doubled = gate_up_weight.shape[0]
        dense_ffn = dense_ffn_doubled // 2
        hidden_dim = gate_up_weight.shape[1]
        
        if i == 0 and strategy == "dropout":
            logging.info(f"  Drop-Upcycling (r={drop_rate}): μ,σ from *dropped* subset only; fill with N(μ,σ²) (paper Step 2)")
        if i == 0 and strategy == "noise":
            logging.info(f"  Noise (Muennighoff et al.): copy dense + add N(0, {noise_mag}) to 50%% of weights per FFN")
        
        # Process Experts
        eff_drop_rate = drop_rate if strategy == "dropout" else 0.0
        
        for e in range(num_experts):
            # Neuron Mask
            if strategy == "dropout":
                neuron_mask = torch.empty(dense_ffn, device="cpu").bernoulli_(1 - eff_drop_rate)
                scale = 1.0 
            elif strategy == "noise":
                neuron_mask = torch.ones(dense_ffn, device="cpu")
                scale = 1.0
            else: # control
                neuron_mask = torch.ones(dense_ffn, device="cpu")
                scale = 1.0
                
            # Apply Mask
            # gate_up_weight is [Gate (FFN), Up (FFN)] stacked on dim 0
            gate = gate_up_weight[:dense_ffn, :]
            up = gate_up_weight[dense_ffn:, :]
            
            if strategy == "dropout":
                # Paper Step 2: μ, σ from the *dropped* subset only (selected indices to drop)
                drop_idx = (1 - neuron_mask).bool()
                mask_1 = neuron_mask.unsqueeze(1)
                mask_0 = (1 - neuron_mask).unsqueeze(1)
                mask_1_out = neuron_mask.unsqueeze(0)
                mask_0_out = (1 - neuron_mask).unsqueeze(0)
                dropped_g = gate[drop_idx, :]
                dropped_u = up[drop_idx, :]
                mu_g = dropped_g.mean().item() if dropped_g.numel() > 0 else 0.0
                std_g = max(dropped_g.std().item(), 1e-6) if dropped_g.numel() > 0 else 1.0
                mu_u = dropped_u.mean().item() if dropped_u.numel() > 0 else 0.0
                std_u = max(dropped_u.std().item(), 1e-6) if dropped_u.numel() > 0 else 1.0
                gate_w = gate * mask_1 * scale + mask_0 * (mu_g + std_g * torch.randn_like(gate))
                up_w = up * mask_1 * scale + mask_0 * (mu_u + std_u * torch.randn_like(up))
                dropped_d = down_weight[:, drop_idx]
                mu_d = dropped_d.mean().item() if dropped_d.numel() > 0 else 0.0
                std_d = max(dropped_d.std().item(), 1e-6) if dropped_d.numel() > 0 else 1.0
                down_w = down_weight * mask_1_out * scale + mask_0_out * (mu_d + std_d * torch.randn_like(down_weight))
            else:
                gate_w = gate * neuron_mask.unsqueeze(1) * scale
                up_w = up * neuron_mask.unsqueeze(1) * scale
                down_w = down_weight * neuron_mask.unsqueeze(0) * scale
            
            if strategy == "noise":
                # Muennighoff et al.: add N(0, 0.02) to 50% of weights in each FFN (element-wise)
                mask_50 = torch.empty_like(gate_w).bernoulli_(0.5)
                gate_w = gate_w + mask_50 * (noise_mag * torch.randn_like(gate_w))
                mask_50_u = torch.empty_like(up_w).bernoulli_(0.5)
                up_w = up_w + mask_50_u * (noise_mag * torch.randn_like(up_w))
                mask_50_d = torch.empty_like(down_w).bernoulli_(0.5)
                down_w = down_w + mask_50_d * (noise_mag * torch.randn_like(down_w))
            
            # Fused FC1
            fc1_w_source = torch.cat([gate_w, up_w], dim=0)
            
            # Map to Target
            # Target Keys: decoder.layers.i.mlp.experts.local_experts.e.linear_fc1.weight
            tgt_fc1_key = f"{layer_prefix}.{i}.mlp.experts.local_experts.{e}.linear_fc1.weight"
            tgt_fc2_key = f"{layer_prefix}.{i}.mlp.experts.local_experts.{e}.linear_fc2.weight"
            
            if tgt_fc1_key in target_state:
                # Assuming dense FFN size fits into MoE Expert FFN size
                moe_ffn_doubled = target_state[tgt_fc1_key].shape[0]
                target_state[tgt_fc1_key][:dense_ffn_doubled].copy_(fc1_w_source)
                matched_tgt_keys.add(tgt_fc1_key)
                
            if tgt_fc2_key in target_state:
                target_state[tgt_fc2_key][:, :dense_ffn].copy_(down_w)
                matched_tgt_keys.add(tgt_fc2_key)
        
        matched_src_keys.add(dense_fc1_key)
        matched_src_keys.add(dense_fc2_key)

        # Initialize router weights with small random values
        router_key = f"{layer_prefix}.{i}.mlp.router.weight"
        if router_key in target_state:
            target_state[router_key].normal_(mean=0.0, std=0.02)
            matched_tgt_keys.add(router_key)

    logging.info(f"Summary: Matched {len(matched_src_keys)} source keys to {len(matched_tgt_keys)} target keys")


def save_checkpoint_for_distributed_training(output_path: Path, model: MixtralModel) -> None:
    """
    Save checkpoint in Megatron-Core Distributed format.
    
    This saves a sharded checkpoint directory that NeMo can load natively
    and automatically reshard for any TP/PP/EP configuration.
    
    Args:
        output_path: Directory to save checkpoint
        model: MixtralModel to save
    """
    from megatron.core import dist_checkpointing
    import argparse
    import shutil
    import os
    
    output_path = Path(output_path)
    
    logging.info(f"Saving distributed checkpoint to {output_path}...")
    logging.info("Generating sharded state dict...")
    
    # helper to get sharded state dict from the model
    sharded_state_dict = None
    if hasattr(model, 'module') and hasattr(model.module, 'sharded_state_dict'):
        sharded_state_dict = model.module.sharded_state_dict(prefix='')
    elif hasattr(model, 'sharded_state_dict'):
        sharded_state_dict = model.sharded_state_dict(prefix='')
    else:
        raise ValueError("Model does not support sharded_state_dict")

    # Create dummy args
    cfg = model.config
    dummy_args = argparse.Namespace()
    dummy_args.tensor_model_parallel_size = cfg.tensor_model_parallel_size
    dummy_args.pipeline_model_parallel_size = cfg.pipeline_model_parallel_size
    dummy_args.virtual_pipeline_model_parallel_size = None
    
    # Handle num_moe_experts if present
    if hasattr(cfg, 'num_moe_experts'):
        dummy_args.expert_model_parallel_size = 1
    else:
        dummy_args.expert_model_parallel_size = 1
        
    dummy_args.num_layers = cfg.num_layers
    dummy_args.hidden_size = cfg.hidden_size
    dummy_args.num_attention_heads = cfg.num_attention_heads
    dummy_args.num_query_groups = cfg.num_query_groups
    dummy_args.ffn_hidden_size = cfg.ffn_hidden_size
    dummy_args.seq_length = 1024 
    dummy_args.max_position_embeddings = 32768
    dummy_args.position_embedding_type = 'rope'
    dummy_args.rotary_base = 1000000
    dummy_args.normalization = 'RMSNorm'
    dummy_args.swiglu = True
    dummy_args.untie_embeddings_and_output_weights = True
    dummy_args.disable_bias_linear = True
    dummy_args.add_bias_linear = False 
    dummy_args.attention_dropout = 0.0
    dummy_args.hidden_dropout = 0.0
    dummy_args.use_dist_ckpt = True
    dummy_args.iteration = 1
    
    # Save to iter_0000001
    save_dir = output_path / "iter_0000001"
    if save_dir.exists():
        shutil.rmtree(save_dir)
    save_dir.mkdir(parents=True, exist_ok=True)
    
    # Save Dist Checkpoint (Weights Only)
    dist_checkpointing.save(sharded_state_dict, str(save_dir))
    
    # Save Args to common.pt (Standard Megatron)
    # We must provide keys expected by load_checkpoint
    common_state = {
        'args': dummy_args,
        'checkpoint_version': 3.0,
        'iteration': 1,
        'optimizer': None,
        'rng_state': None
    }
    torch.save(common_state, save_dir / "common.pt")
    
    # Write latest
    with open(output_path / "latest_checkpointed_iteration.txt", "w") as f:
        f.write("1")
    
    logging.info(f"✓ Distributed checkpoint saved at: {output_path}")
    logging.info("  This directory works natively with NeMo's --resume or native loading.")


def create_dense_config_from_yaml(config_path: Path) -> TransformerConfig:
    """Create MCore TransformerConfig from YAML."""
    yaml_conf = OmegaConf.load(config_path)
    if "model" in yaml_conf:
        yaml_conf = yaml_conf.model
    
    return TransformerConfig(
        num_layers=yaml_conf.num_layers,
        hidden_size=yaml_conf.hidden_size,
        ffn_hidden_size=yaml_conf.ffn_hidden_size,
        num_attention_heads=yaml_conf.num_attention_heads,
        num_query_groups=yaml_conf.get("num_query_groups", yaml_conf.num_attention_heads),
        max_position_embeddings=yaml_conf.get("max_position_embeddings", 1024),
        use_cpu_initialization=True,
        tensor_model_parallel_size=1,
        pipeline_model_parallel_size=1,
        virtual_pipeline_model_parallel_size=None,
        sequence_parallel=False,
    )


def upcycle_model(
    source_path: Path, 
    target_path: Path, 
    config_path: Path, 
    drop_rate: float,
    strategy: str,
    noise_mag: float,
    source_type: str = "hf",
    source_config_path: Path = None,
):
    """
    Upcycle a model (HF or NeMo/MCore) to MoE.
    """
    from megatron.core import parallel_state
    
    logging.info(f"GenomeOcean MoE Upcycle Script Version: {VERSION}")
    logging.info(f"Using device: {DEVICE}")
    log_memory("start")
    
    # Initialize PyTorch distributed for single process
    # This is required by Megatron's parallel_state initialization
    if not torch.distributed.is_initialized():
        logging.info("Initializing PyTorch distributed for single-process CPU mode...")
        torch.distributed.init_process_group(
            backend='gloo',  # CPU backend
            init_method=f"tcp://{os.getenv('MASTER_ADDR', '127.0.0.1')}:{os.getenv('MASTER_PORT', '12345')}",
            world_size=1,
            rank=0,
        )
    
    # Initialize parallel state for CPU (single rank)
    # This is required by NeMo's model configuration
    if not parallel_state.is_initialized():
        logging.info("Initializing parallel state for single-process CPU upcycling...")
        parallel_state.initialize_model_parallel(
            tensor_model_parallel_size=1,
            pipeline_model_parallel_size=1,
            virtual_pipeline_model_parallel_size=None,
            expert_model_parallel_size=1,
        )
    
    config = create_moe_config_from_yaml(config_path)
    logging.info(f"Created MoE config: layers={config.num_layers}, experts={config.num_moe_experts}")
    
    logging.info(f"Loading Source Model from: {source_path} (Type: {source_type})")
    source_state = {}

    if source_type == "hf":
        logging.info("Loading HuggingFace model...")
        tokenizer = NeMoAutoTokenizer(str(source_path))
        source_model = MistralForCausalLM.from_pretrained(
            str(source_path),
            torch_dtype=torch.bfloat16,
            device_map="cpu",
            low_cpu_mem_usage=True,
        )
        source_state = {k: v.cpu() for k, v in source_model.state_dict().items()}
        del source_model
        gc.collect()

    elif source_type == "nemo":
        if not source_config_path:
            raise ValueError("--source-config is required for 'nemo' source type")
        
        logging.info(f"Loading MCore Dense Config from {source_config_path}")
        dense_config = create_dense_config_from_yaml(source_config_path)
        
        logging.info("Initializing MCore GPTModel...")
        # Note: vocab_size is required but not strictly used for state loading if we are careful
        # We can grab it from target config later or just put a dummy
        source_model = GPTModel(
            config=dense_config,
            transformer_layer_spec=None, # MCore defaults might need this? 
            vocab_size=32000, # Approximate
            max_sequence_length=dense_config.max_position_embeddings,
        )
        # For MCore to load checkpoinst, we need to load into the sharded state dict
        # dist_checkpointing.load handles reading the dir
        logging.info("Loading Distributed Checkpoint...")
        dist_checkpointing.load(source_model.sharded_state_dict(), str(source_path))
        
        source_state = source_model.state_dict()
        # Move to CPU explicitly just in case
        source_state = {k: v.cpu() for k, v in source_state.items()}
        del source_model
        gc.collect()
        
        # Load Tokenizer separately or reuse target's
        tokenizer = NeMoAutoTokenizer("DOEJGI/GenomeOcean-4B") # Placeholder/Default
        
    logging.info(f"Loaded {len(source_state)} keys from source")
    log_memory("after extracting source state")
    
    logging.info("Creating target MixtralModel...")
    target_model = MixtralModel(config, tokenizer=tokenizer)
    target_model.configure_model()
    # Move to CPU so conversion runs on CPU (saves GPU mem, keeps HF source on CPU)
    if next(target_model.parameters()).is_cuda:
        target_model = target_model.cpu()
        gc.collect()
    log_memory("after configuring target model")
    
    num_params = sum(p.numel() for p in target_model.parameters())
    logging.info(f"Model configured with {num_params:,} parameters")
    
    logging.info("Converting dense weights to MoE format...")
    if source_type == "hf":
        convert_hf_to_moe_state(
            source_state=source_state,
            target_model=target_model,
            num_layers=config.num_layers,
            num_experts=config.num_moe_experts,
            drop_rate=drop_rate,
            strategy=strategy,
            noise_mag=noise_mag,
        )
    else:
        convert_mcore_to_moe_state(
            source_state=source_state,
            target_model=target_model,
            num_experts=config.num_moe_experts,
            drop_rate=drop_rate,
            strategy=strategy,
            noise_mag=noise_mag,
        )
    del source_state
    gc.collect()
    log_memory("after conversion")
    
    # Remove .nemo suffix if present - we're saving a directory
    if target_path.suffix == ".nemo":
        target_path = target_path.with_suffix("")
    
    save_checkpoint_for_distributed_training(target_path, target_model)
    log_memory("after saving")
    
    logging.info(f"✓ Upcycling completed! Checkpoint saved to: {target_path}")


def main():
    parser = argparse.ArgumentParser(description="Upcycle dense model to MoE")
    parser.add_argument("--source", type=Path, required=True, help="Path to source HF model")
    parser.add_argument("--target", type=Path, required=True, help="Path to save MoE checkpoint directory")
    parser.add_argument("--config", type=Path, required=True, help="Path to MoE config YAML")
    parser.add_argument("--source-type", type=str, default="hf", choices=["hf", "nemo"], help="Source model type")
    parser.add_argument("--drop-rate", type=float, default=0.5, help="Drop-Upcycling prune ratio (default: 0.5)")
    parser.add_argument("--strategy", type=str, default="dropout", choices=["dropout", "noise", "control", "dense", "mcore"], help="Upcycling strategy: 'dropout' (pruning), 'noise' (copy+nudge), 'control' (exact clone), 'dense' (convert to MCore dense), 'mcore' (official scaling)")
    parser.add_argument("--noise-mag", type=float, default=0.02, help="Noise magnitude for noise strategy (default: 0.02)")
    parser.add_argument("--source-config", type=Path, help="Path to source dense config (required for nemo)")
    
    args = parser.parse_args()
    
    upcycle_model(
        source_path=args.source,
        target_path=args.target,
        config_path=args.config,
        drop_rate=args.drop_rate,
        strategy=args.strategy,
        noise_mag=args.noise_mag,
        source_type=args.source_type,
        source_config_path=args.source_config,
    )


if __name__ == "__main__":
    main()
