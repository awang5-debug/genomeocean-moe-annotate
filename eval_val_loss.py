#!/usr/bin/env python3
"""
Evaluate val_loss on Megatron-format data for dense (HF) or MoE (NeMo checkpoint).
Uses the same validation split as MoE training for fair comparison.
"""

import argparse
import logging
import os

import torch
import torch.nn.functional as F
from omegaconf import OmegaConf
from transformers import AutoModelForCausalLM, AutoTokenizer

from nemo.collections import llm
from nemo.collections.llm.gpt.model.mixtral import MixtralConfig, MixtralModel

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


def _build_mixtral_config(config_path: str, seq_length: int = 1024) -> MixtralConfig:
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
    # Use model's tokenizer for vocab alignment (GenomeOcean 100M/4B share tokenizer)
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

    # CUDA RNG state required by VocabParallelEmbedding etc.
    model_parallel_cuda_manual_seed(seed=42, inference_rng_tracker=True)
    model.configure_model()

    mc_model = model
    while hasattr(mc_model, "module"):
        mc_model = mc_model.module

    if not hasattr(mc_model, "sharded_state_dict"):
        raise RuntimeError("Model has no sharded_state_dict (not Megatron-backed)")

    ckpt_path = args.checkpoint
    # NeMo checkpoints (step-step=*) store .distcp in weights/; Megatron/upcycle use root
    weights_sub = os.path.join(ckpt_path, "weights")
    if os.path.isdir(weights_sub) and any(
        f.endswith(".distcp") for f in os.listdir(weights_sub)
    ):
        ckpt_path = weights_sub
    logging.info("Loading MoE checkpoint from %s", ckpt_path)

    # NeMo/Lightning training outputs (outputs/.../step-step=*-last/) use "module." prefix;
    # upcycle/control (checkpoints/.../iter_0000001) use no prefix. Try the right one first.
    param_map = dict(mc_model.named_parameters())
    buf_map = dict(mc_model.named_buffers())
    is_upcycle_style = "iter_0000001" in args.checkpoint or "upcycled" in args.checkpoint
    prefix_order = ("", "module.") if is_upcycle_style else ("module.", "")

    for prefix in prefix_order:
        sharded_state_dict = mc_model.sharded_state_dict(prefix=prefix)
        try:
            loaded_sd = dist_checkpointing.load(sharded_state_dict, ckpt_path)
            break
        except Exception as e:
            if (prefix == "module." and is_upcycle_style) or (prefix == "" and not is_upcycle_style):
                logging.info(
                    "Load failed, retrying with %s prefix",
                    "module." if prefix == "" else "no",
                )
                continue
            raise

    def strip_prefix(k: str) -> str:
        return k[len(prefix) :] if prefix and k.startswith(prefix) else k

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


def compute_loss_dense(model, batch, tokenizer, device):
    """
    Compute CE loss for Megatron-format batches. Megatron GPTDataset (add_extra_token_to_sequence=True)
    returns labels where labels[i] = next token after tokens[i], so logits and labels align directly.
    Do NOT apply HF-style shift (logits[:-1] vs labels[1:]) or we predict one step ahead.
    """
    if isinstance(batch, dict):
        tokens = batch.get("tokens", batch.get("input_ids"))
        labels = batch.get("labels", tokens)
        attention_mask = batch.get("attention_mask", None)
        loss_mask = batch.get("loss_mask", None)
    elif isinstance(batch, (list, tuple)):
        tokens = batch[0] if len(batch) > 0 else None
        labels = batch[1] if len(batch) > 1 else tokens
        attention_mask = batch[2] if len(batch) > 2 else None
        loss_mask = batch[4] if len(batch) > 4 else None
    else:
        tokens, labels = batch, batch
        attention_mask = loss_mask = None

    if tokens is None:
        return None

    tokens = tokens.to(device, dtype=torch.long)
    labels = labels.to(device, dtype=torch.long) if labels is not None else tokens.clone()
    if attention_mask is not None:
        attention_mask = attention_mask.to(device)

    # Megatron: labels[i] = next token after tokens[i]; logits[:, i, :] predicts labels[:, i]
    logits = (
        model(input_ids=tokens, attention_mask=attention_mask)
        .logits
        .contiguous()
        .view(-1, model.config.vocab_size)
    )
    labels_flat = labels.contiguous().view(-1)

    if loss_mask is not None:
        loss_mask = loss_mask.contiguous().view(-1).to(device)
        logits = logits[loss_mask.bool()]
        labels_flat = labels_flat[loss_mask.bool()]
    else:
        pad_id = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else -1
        if pad_id >= 0:
            labels_flat = labels_flat.clone()
            labels_flat[labels_flat == pad_id] = -100

    return torch.nn.functional.cross_entropy(
        logits.float(),
        labels_flat,
        ignore_index=-100,
        reduction="mean",
    )


def _move_batch_to_device(batch, device):
    if isinstance(batch, dict):
        return {k: v.to(device) if isinstance(v, torch.Tensor) else v for k, v in batch.items()}
    if isinstance(batch, (list, tuple)):
        return type(batch)(v.to(device) if isinstance(v, torch.Tensor) else v for v in batch)
    return batch.to(device) if isinstance(batch, torch.Tensor) else batch


def compute_loss_moe(model, batch, tokenizer, device):
    """
    Compute CE loss only (exclude auxiliary loss) for fair dense vs MoE comparison.
    CE = total_loss - aux_coeff * aux_loss when both are available.
    """
    batch = _move_batch_to_device(batch, device)
    out = model.validation_step(batch, 0)


    if not isinstance(out, dict):
        loss = out
        if loss is not None and isinstance(loss, torch.Tensor) and loss.numel() > 1:
            loss = loss.mean()
        return loss

    total_loss = out.get("val_loss") or out.get("loss")
    if total_loss is None:
        return None

    # Subtract auxiliary loss to get CE-only: total = CE + aux_coeff * aux_loss
    aux_coeff = getattr(
        model.config, "moe_aux_loss_coeff", 0.01
    )
    aux_loss = (
        out.get("val_aux_loss")
        or out.get("aux_loss")
        or out.get("router_aux_loss")
        or out.get("load_balance_loss")
    )
    if aux_loss is not None:
        if isinstance(aux_loss, torch.Tensor) and aux_loss.numel() > 1:
            aux_loss = aux_loss.mean()
        if isinstance(total_loss, torch.Tensor) and total_loss.numel() > 1:
            total_loss = total_loss.mean()
        ce_loss = total_loss - aux_coeff * aux_loss
        return ce_loss

    # Prefer explicit CE-only keys
    ce_loss = out.get("val_ce_loss") or out.get("ce_loss") or out.get("reduced_loss")
    if ce_loss is not None:
        if isinstance(ce_loss, torch.Tensor) and ce_loss.numel() > 1:
            ce_loss = ce_loss.mean()
        return ce_loss

    # Fallback: try to get logits and compute CE manually
    tokens = batch.get("tokens", batch.get("input_ids"))
    labels = batch.get("labels", tokens)
    loss_mask = batch.get("loss_mask")
    if tokens is not None and labels is not None:
        try:
            # NeMo/Megatron may expect batch as single arg or input_ids
            forward_kw = dict(batch) if isinstance(batch, dict) else {}
            forward_kw.setdefault("input_ids", forward_kw.get("tokens"))
            forward_out = model.forward(**{k: v for k, v in forward_kw.items() if v is not None})
            logits = None
            if isinstance(forward_out, dict):
                logits = forward_out.get("logits") or forward_out.get("output")
            elif isinstance(forward_out, (tuple, list)) and len(forward_out) >= 2:
                logits = forward_out[1]
            if logits is not None:
                vocab_size = getattr(model.config, "vocab_size", logits.shape[-1])
                logits = logits.contiguous().view(-1, vocab_size)
                labels_flat = labels.contiguous().view(-1).to(device)
                if loss_mask is not None:
                    loss_mask = loss_mask.contiguous().view(-1).to(device)
                    logits = logits[loss_mask.bool()]
                    labels_flat = labels_flat[loss_mask.bool()]
                else:
                    pad_id = getattr(tokenizer, "pad_token_id", None) or -1
                    if pad_id >= 0:
                        labels_flat = labels_flat.clone()
                        labels_flat[labels_flat == pad_id] = -100
                return torch.nn.functional.cross_entropy(
                    logits.float(), labels_flat, ignore_index=-100, reduction="mean"
                )
        except Exception as e:
            logging.debug("Could not compute CE from logits: %s", e)

    # Last resort: use total_loss (includes aux) with warning
    logging.warning(
        "aux_loss not in output keys %s; using val_loss (may include aux). "
        "CE-only unavailable for fair comparison.",
        list(out.keys()),
    )
    if isinstance(total_loss, torch.Tensor) and total_loss.numel() > 1:
        total_loss = total_loss.mean()
    return total_loss


def main():
    _init_distributed()

    # Megatron data builder & MoE model need parallel_state (TP=1, PP=1, EP=1)
    from megatron.core import parallel_state

    if not parallel_state.is_initialized():
        parallel_state.initialize_model_parallel(
            tensor_model_parallel_size=1,
            pipeline_model_parallel_size=1,
            virtual_pipeline_model_parallel_size=None,
            expert_model_parallel_size=1,
        )

    parser = argparse.ArgumentParser(description="Evaluate val_loss (dense or MoE)")
    parser.add_argument(
        "--model-type",
        type=str,
        required=True,
        choices=["dense", "moe"],
        help="Model type: dense (HF) or moe (NeMo checkpoint)",
    )
    parser.add_argument("--model", type=str, default="DOEJGI/GenomeOcean-100M", help="HF model path (dense only)")
    parser.add_argument("--checkpoint", type=str, help="NeMo checkpoint path, e.g. .../iter_0000001 (moe only)")
    parser.add_argument("--config", type=str, help="Config YAML path (moe only)")
    parser.add_argument("--tokenizer", type=str, default="DOEJGI/GenomeOcean-4B")
    parser.add_argument("--data-path", type=str, required=True, help="Path to Megatron .bin/.idx (no suffix)")
    parser.add_argument("--seq-length", type=int, default=1024)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--limit-batches", type=int, default=20)
    parser.add_argument("--device", type=str, default="cuda")
    args = parser.parse_args()

    if args.model_type == "moe":
        if not args.checkpoint or not args.config:
            parser.error("--model-type moe requires --checkpoint and --config")
        model, tokenizer = load_moe_model(args)
        compute_loss = compute_loss_moe
    else:
        logging.info("Loading dense model: %s", args.model)
        model, tokenizer = load_dense_model(args)
        compute_loss = compute_loss_dense

    device = next(model.parameters()).device

    logging.info("Setting up data from: %s", args.data_path)
    # global_batch_size=64 matches training; cache hit avoids OOM on index build
    data = llm.PreTrainingDataModule(
        paths={"train": [args.data_path], "validation": [args.data_path], "test": [args.data_path]},
        seq_length=args.seq_length,
        micro_batch_size=args.batch_size,
        global_batch_size=64,
        seed=42,
        tokenizer=tokenizer,
        num_workers=0,
    )
    # PreTrainingDataModule requires trainer for setup(). Use training-compatible
    # params so we reuse cached GPTDataset indices (avoids OOM rebuilding from 1B seqs).
    class _MockTrainer:
        max_steps = 10000
        val_check_interval = 2000
        limit_val_batches = 10  # Must match training for cache hit
        limit_test_batches = 20
        global_step = 0

    data.trainer = _MockTrainer()
    data.setup("validate")
    val_loader = data.val_dataloader()

    total_loss = 0.0
    num_batches = 0

    with torch.no_grad():
        for i, batch in enumerate(val_loader):
            if i >= args.limit_batches:
                break
            loss = compute_loss(model, batch, tokenizer, device)
            if loss is None:
                continue
            if isinstance(loss, torch.Tensor) and loss.numel() > 1:
                loss = loss.mean()
            loss_val = loss.item() if hasattr(loss, "item") else float(loss)
            total_loss += loss_val
            num_batches += 1
            logging.info("  batch %d loss=%.4f", i, loss_val)

    if num_batches == 0:
        logging.error("No valid batches processed")
        return

    avg_loss = total_loss / num_batches
    logging.info("=" * 50)
    logging.info(
        "%s val_loss (avg over %d batches): %.4f",
        args.model_type.upper(),
        num_batches,
        avg_loss,
    )
    logging.info("=" * 50)


if __name__ == "__main__":
    main()
