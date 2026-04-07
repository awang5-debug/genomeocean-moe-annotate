#!/usr/bin/env python3
"""
Evaluate val_loss on Megatron-format data for dense (HF) or MoE (NeMo checkpoint).
Uses the same validation split as MoE training for fair comparison.
"""

import argparse
import json
import logging
import os

import torch
import torch.nn.functional as F

from eval_utils import (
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

    return F.cross_entropy(
        logits.float(),
        labels_flat,
        ignore_index=-100,
        reduction="mean",
    )


def compute_loss_moe(model, batch, tokenizer, device):
    """
    Compute CE loss only (exclude auxiliary loss) for fair dense vs MoE comparison.
    CE = total_loss - aux_coeff * aux_loss when both are available.
    """
    batch = move_batch(batch, device)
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
                return F.cross_entropy(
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
    init_distributed()
    init_parallel_state()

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
    parser.add_argument("--output-json", type=str, default=None, help="Path to write JSON results")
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
    val_loader = setup_dataloader(args, tokenizer)

    total_loss = 0.0
    num_batches = 0
    per_batch_losses = []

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
            per_batch_losses.append(loss_val)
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

    if args.output_json:
        os.makedirs(os.path.dirname(args.output_json) or ".", exist_ok=True)
        result = {
            "model_type": args.model_type,
            "model_name": args.model if args.model_type == "dense" else os.path.basename(os.path.dirname(args.checkpoint or "")),
            "val_loss": avg_loss,
            "per_batch_losses": per_batch_losses,
            "num_batches": num_batches,
            "checkpoint": args.checkpoint or args.model,
            "config": args.config,
        }
        with open(args.output_json, "w") as f:
            json.dump(result, f, indent=2)
        logging.info("Results written to %s", args.output_json)


if __name__ == "__main__":
    main()
