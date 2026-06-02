#!/usr/bin/env python3
"""
Shared utilities for eval_val_loss.py and eval_throughput.py.
Centralizes model loading, distributed init, dataloader setup, and param estimation.
"""

import logging
import os

import torch

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


def init_distributed():
    """Initialize single-process distributed env (gloo) if not already active."""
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


def build_mixtral_config(config_path: str, seq_length: int = 1024):
    """Build MixtralConfig from a YAML config file."""
    import torch.nn.functional as F
    from omegaconf import OmegaConf

    from nemo.collections.llm.gpt.model.mixtral import MixtralConfig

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


def load_dense_model(args) -> tuple:
    """Load a HuggingFace dense model in bfloat16."""
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(
        args.model,
        trust_remote_code=True,
        use_fast=True,
    )
    tokenizer.unique_identifiers = []
    tokenizer.eod = getattr(tokenizer, "eos_token_id", 0)

    model = AutoModelForCausalLM.from_pretrained(
        args.model,
        torch_dtype=torch.bfloat16,
        device_map=args.device,
    )
    model.eval()
    return model, tokenizer


def load_moe_model(args) -> tuple:
    """Load a NeMo/Megatron MoE model from distributed checkpoint.

    Supports both NeMo training outputs (module. prefix) and upcycle checkpoints (no prefix),
    with automatic fallback between the two.
    """
    from megatron.core import dist_checkpointing
    from megatron.core.tensor_parallel.random import model_parallel_cuda_manual_seed
    from transformers import AutoTokenizer

    from nemo.collections.llm.gpt.model.mixtral import MixtralModel

    cfg = build_mixtral_config(args.config, seq_length=args.seq_length)
    model = MixtralModel(cfg, optim=None)
    model.tokenizer = AutoTokenizer.from_pretrained(
        args.tokenizer, trust_remote_code=True, use_fast=True
    )
    model.tokenizer.unique_identifiers = []
    model.tokenizer.eod = getattr(model.tokenizer, "eos_token_id", 0)

    model_parallel_cuda_manual_seed(seed=42, inference_rng_tracker=True)
    model.configure_model()

    mc_model = model
    while hasattr(mc_model, "module"):
        mc_model = mc_model.module

    if not hasattr(mc_model, "sharded_state_dict"):
        raise RuntimeError("Model has no sharded_state_dict (not Megatron-backed)")

    ckpt_path = args.checkpoint
    weights_sub = os.path.join(ckpt_path, "weights")
    if os.path.isdir(weights_sub) and any(
        f.endswith(".distcp") for f in os.listdir(weights_sub)
    ):
        ckpt_path = weights_sub
    logging.info("Loading MoE checkpoint from %s", ckpt_path)

    # NeMo/Lightning training outputs use "module." prefix; upcycle/control use no prefix.
    param_map = dict(mc_model.named_parameters())
    buf_map = dict(mc_model.named_buffers())
    is_upcycle_style = "iter_0000001" in args.checkpoint or "upcycled" in args.checkpoint
    prefix_order = ("", "module.") if is_upcycle_style else ("module.", "")

    for prefix in prefix_order:
        sharded_state_dict = mc_model.sharded_state_dict(prefix=prefix)
        try:
            loaded_sd = dist_checkpointing.load(sharded_state_dict, ckpt_path)
            break
        except Exception:
            if (prefix == "module." and is_upcycle_style) or (prefix == "" and not is_upcycle_style):
                logging.info(
                    "Load failed, retrying with %s prefix",
                    "module." if prefix == "" else "no",
                )
                continue
            raise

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
    return model, model.tokenizer


def setup_dataloader(args, tokenizer):
    """Set up validation dataloader using NeMo PreTrainingDataModule."""
    from nemo.collections import llm

    data = llm.PreTrainingDataModule(
        paths={"train": [args.data_path], "validation": [args.data_path], "test": [args.data_path]},
        seq_length=args.seq_length,
        micro_batch_size=args.batch_size,
        global_batch_size=max(64, args.batch_size),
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
    return data.val_dataloader()


def count_params(model) -> int:
    """Total parameter count."""
    return sum(p.numel() for p in model.parameters())


def estimate_moe_active_params(model) -> tuple[int, int]:
    """
    Estimate total and active params for MoE with GQA-aware attention calculation.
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
    vocab_size = getattr(cfg, "vocab_size", None) or 4096
    num_attention_heads = getattr(cfg, "num_attention_heads", 16)
    num_query_groups = getattr(cfg, "num_query_groups", num_attention_heads)
    normalization = getattr(cfg, "normalization", "RMSNorm")

    # Per expert FFN: gate (hidden->ffn), up (hidden->ffn), down (ffn->hidden). SwiGLU.
    params_per_expert = hidden * ffn_hidden * 2 + ffn_hidden * hidden  # gate+up, down
    expert_params_total = num_layers * num_experts * params_per_expert

    # GQA-aware attention params per layer
    head_dim = hidden // num_attention_heads
    q_proj = hidden * hidden                                   # Q: full size
    kv_proj = 2 * (num_query_groups * head_dim) * hidden       # K, V: reduced by GQA ratio
    o_proj = hidden * hidden                                   # O: full size
    attn_per_layer = q_proj + kv_proj + o_proj

    # LayerNorm params: RMSNorm has scale only (no bias), LayerNorm has scale+bias
    # Each transformer layer has ~2 norms (input_layernorm, post_attention_layernorm)
    norm_params_per_norm = hidden if normalization == "RMSNorm" else 2 * hidden
    norms_per_layer = 2

    shared_approx = (
        vocab_size * hidden  # embed
        + num_layers * (attn_per_layer + norms_per_layer * norm_params_per_norm)
        + vocab_size * hidden  # output
        + num_layers * (num_experts * hidden)  # router weights
    )
    total_approx = shared_approx + expert_params_total
    active_approx = shared_approx + (top_k / num_experts) * expert_params_total

    return total_approx / 1e6, active_approx / 1e6


def detect_hf_moe(model) -> dict | None:
    """Detect if a HuggingFace model is MoE and return active param estimate.

    Returns dict with keys (num_experts, top_k, total_M, active_M) or None if dense.
    """
    cfg = getattr(model, "config", None)
    if cfg is None:
        return None
    num_experts = getattr(cfg, "num_local_experts", None)
    top_k = getattr(cfg, "num_experts_per_tok", None)
    if not num_experts or not top_k or num_experts <= 1:
        return None

    hidden = cfg.hidden_size
    ffn_hidden = cfg.intermediate_size
    num_layers = cfg.num_hidden_layers
    vocab_size = cfg.vocab_size
    num_heads = cfg.num_attention_heads
    num_kv_heads = getattr(cfg, "num_key_value_heads", num_heads)
    head_dim = hidden // num_heads

    params_per_expert = hidden * ffn_hidden * 2 + ffn_hidden * hidden
    expert_params_total = num_layers * num_experts * params_per_expert

    q_proj = hidden * hidden
    kv_proj = 2 * num_kv_heads * head_dim * hidden
    o_proj = hidden * hidden
    attn_per_layer = q_proj + kv_proj + o_proj
    norm_per_layer = 2 * hidden  # RMSNorm scale only

    shared = (
        vocab_size * hidden
        + num_layers * (attn_per_layer + norm_per_layer)
        + vocab_size * hidden
        + num_layers * num_experts * hidden  # router weights
    )
    total = shared + expert_params_total
    active = shared + (top_k / num_experts) * expert_params_total

    return {
        "num_experts": num_experts,
        "top_k": top_k,
        "total_M": total / 1e6,
        "active_M": active / 1e6,
    }


def move_batch(batch, device):
    """Move a batch (dict or tuple/list) to device."""
    if isinstance(batch, dict):
        return {k: v.to(device) if isinstance(v, torch.Tensor) else v for k, v in batch.items()}
    if isinstance(batch, (list, tuple)):
        return type(batch)(v.to(device) if isinstance(v, torch.Tensor) else v for v in batch)
    return batch.to(device) if isinstance(batch, torch.Tensor) else batch


def get_batch_tokens(batch) -> int:
    """Count number of tokens in a batch."""
    if isinstance(batch, dict):
        t = batch.get("tokens")
        if t is None:
            t = batch.get("input_ids")
        return t.numel() if t is not None else 0
    return batch[0].numel() if batch and len(batch) > 0 else 0


def get_model_dtype(model) -> torch.dtype:
    """Get the dtype of the first parameter in the model."""
    for p in model.parameters():
        return p.dtype
    return torch.float32
