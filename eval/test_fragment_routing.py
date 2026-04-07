#!/usr/bin/env python3
"""
Test whether expert "collapse" on reference genomes is real or an artifact
of averaging over diverse fragments in training data.

Training data packs ~6 metagenomic fragments (~170 tokens each) into
1024-token windows, separated by [SEP] (token ID 2). Previous analysis
computed routing statistics per-batch, which averages across fragments.

This script splits each training batch at [SEP] boundaries and computes
routing statistics per-fragment. If individual fragments show concentrated
routing (2-3 experts) but different fragments use different expert subsets,
then "balanced" training routing is just an average, and the "collapse" on
reference genomes is content-dependent specialization — not a bug.

Usage:
    python eval/test_fragment_routing.py \
        --checkpoint <path> --config configs/config_100m_moe.yaml \
        --data-path /global/scratch/users/junhohong2028/data_1024/forward/genome_1024 \
        --num-batches 50 --output-dir experiments/results/fragment_routing
"""

import argparse
import json
import logging
import os
from collections import Counter

import numpy as np
import torch
from transformers import AutoTokenizer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

SEP_TOKEN_ID = 2  # GenomeOcean's [SEP] token


# ---------------------------------------------------------------------------
# Model loading (same as other eval scripts)
# ---------------------------------------------------------------------------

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
    import torch.nn.functional as F
    from megatron.core import dist_checkpointing
    from megatron.core.tensor_parallel.random import model_parallel_cuda_manual_seed
    from omegaconf import OmegaConf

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

    ckpt_path = args.checkpoint
    weights_sub = os.path.join(ckpt_path, "weights")
    if os.path.isdir(weights_sub) and any(
        f.endswith(".distcp") for f in os.listdir(weights_sub)
    ):
        ckpt_path = weights_sub

    is_upcycle_style = (
        "iter_0000001" in args.checkpoint or "upcycled" in args.checkpoint
    )
    prefix_order = ("", "module.") if is_upcycle_style else ("module.", "")

    param_map = dict(mc_model.named_parameters())
    buf_map = dict(mc_model.named_buffers())

    for prefix in prefix_order:
        sharded_state_dict = mc_model.sharded_state_dict(prefix=prefix)
        try:
            loaded_sd = dist_checkpointing.load(sharded_state_dict, ckpt_path)
            break
        except Exception:
            if (prefix == "module." and is_upcycle_style) or (
                prefix == "" and not is_upcycle_style
            ):
                logging.info("Load failed, retrying with alternate prefix")
                continue
            raise

    def strip_prefix(k):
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


# ---------------------------------------------------------------------------
# Per-token expert collection (same hook pattern as other scripts)
# ---------------------------------------------------------------------------

def collect_per_token_routing(model, dataloader, num_batches, device):
    """
    Run forward passes, capture per-token expert assignments and token IDs.
    Returns:
        expert_indices: [num_layers, total_tokens, top_k] int8
        token_ids: [total_tokens] int32
        batch_boundaries: list of int — cumulative token counts per batch
    """
    num_experts = model.config.num_moe_experts
    num_layers = model.config.num_layers
    top_k = model.config.moe_router_topk

    all_indices = [[] for _ in range(num_layers)]
    all_token_ids = []
    batch_boundaries = [0]

    def make_hook(layer_idx):
        def hook(module, inp, outp):
            if isinstance(outp, tuple) and len(outp) >= 2:
                probs, routing_map = outp[0], outp[1]
                if isinstance(probs, torch.Tensor) and isinstance(routing_map, torch.Tensor):
                    if routing_map.dtype in (torch.long, torch.int32, torch.int64):
                        all_indices[layer_idx].append(
                            routing_map.reshape(-1, top_k).cpu().to(torch.int8)
                        )
                    elif routing_map.dim() == 2 and routing_map.shape[-1] == num_experts:
                        _, top_idx = probs.float().topk(top_k, dim=-1)
                        all_indices[layer_idx].append(top_idx.cpu().to(torch.int8))
                    elif routing_map.dim() == 2 and routing_map.shape[-1] == top_k:
                        all_indices[layer_idx].append(
                            routing_map.long().reshape(-1, top_k).cpu().to(torch.int8)
                        )
            elif isinstance(outp, torch.Tensor) and outp.dim() == 2 and outp.shape[-1] == num_experts:
                _, top_idx = outp.topk(top_k, dim=-1)
                all_indices[layer_idx].append(top_idx.cpu().to(torch.int8))
        return hook

    hooks = []
    mc = model.module if hasattr(model, "module") else model
    for i, layer in enumerate(mc.decoder.layers):
        if hasattr(layer, "mlp") and hasattr(layer.mlp, "router"):
            hooks.append(layer.mlp.router.register_forward_hook(make_hook(i)))

    try:
        with torch.no_grad():
            for bi, batch in enumerate(dataloader):
                if bi >= num_batches:
                    break
                if isinstance(batch, dict):
                    batch = {
                        k: v.to(device) if isinstance(v, torch.Tensor) else v
                        for k, v in batch.items()
                    }
                else:
                    batch = type(batch)(
                        v.to(device) if isinstance(v, torch.Tensor) else v
                        for v in batch
                    )

                tokens = batch.get("tokens") if isinstance(batch, dict) else batch[0]
                if tokens is None:
                    tokens = batch.get("input_ids") if isinstance(batch, dict) else None
                if tokens is not None:
                    all_token_ids.append(tokens.cpu().flatten().to(torch.int32))

                _ = model.validation_step(batch, bi)
                batch_boundaries.append(
                    batch_boundaries[-1] + (tokens.numel() if tokens is not None else 0)
                )

                if (bi + 1) % 10 == 0:
                    logging.info("Processed batch %d / %d", bi + 1, num_batches)
    finally:
        for h in hooks:
            h.remove()

    token_ids = torch.cat(all_token_ids) if all_token_ids else torch.tensor([], dtype=torch.int32)
    expert_indices = []
    for layer_idx in range(num_layers):
        if all_indices[layer_idx]:
            expert_indices.append(torch.cat(all_indices[layer_idx], dim=0))
        else:
            expert_indices.append(torch.zeros(0, top_k, dtype=torch.int8))

    return expert_indices, token_ids, batch_boundaries


# ---------------------------------------------------------------------------
# Fragment splitting and analysis
# ---------------------------------------------------------------------------

def split_into_fragments(token_ids, min_fragment_len=10):
    """
    Split a flat token ID array at [SEP] boundaries.
    Returns list of (start_idx, end_idx) for each fragment.
    Fragments shorter than min_fragment_len are discarded.
    """
    ids = token_ids.numpy()
    sep_positions = np.where(ids == SEP_TOKEN_ID)[0]

    fragments = []
    start = 0
    for sep_pos in sep_positions:
        # Fragment is [start, sep_pos) — exclude the [SEP] token itself
        if sep_pos - start >= min_fragment_len:
            fragments.append((int(start), int(sep_pos)))
        start = sep_pos + 1

    # Last fragment (after final [SEP])
    if len(ids) - start >= min_fragment_len:
        fragments.append((int(start), int(len(ids))))

    return fragments


def compute_fragment_routing(expert_indices, fragments, num_experts, num_layers, top_k):
    """
    For each fragment, compute the expert utilization distribution at each layer.

    Returns:
        fragment_distributions: [num_fragments, num_layers, num_experts] float32
            — normalized routing distribution per fragment per layer
        fragment_lengths: [num_fragments] int
    """
    num_fragments = len(fragments)
    distributions = np.zeros((num_fragments, num_layers, num_experts), dtype=np.float32)
    lengths = np.zeros(num_fragments, dtype=np.int32)

    for fi, (start, end) in enumerate(fragments):
        frag_len = end - start
        lengths[fi] = frag_len

        for layer_idx in range(num_layers):
            layer_indices = expert_indices[layer_idx][start:end].numpy()  # [frag_len, top_k]
            counts = np.bincount(layer_indices.flatten(), minlength=num_experts).astype(np.float32)
            total = counts.sum()
            if total > 0:
                distributions[fi, layer_idx] = counts / total

    return distributions, lengths


def analyze_fragment_concentration(distributions, lengths, num_experts):
    """
    Measure how concentrated each fragment's routing is.

    For each fragment at each layer, compute:
    - active_experts: number of experts with >1/(2*num_experts) share (>6.25% for 8 experts)
    - max_expert_share: fraction going to the dominant expert
    - entropy: Shannon entropy of the distribution (max = log2(8) = 3.0 for uniform)

    Returns per-layer summary statistics.
    """
    num_fragments, num_layers, _ = distributions.shape
    threshold = 1.0 / (2 * num_experts)  # 6.25% for 8 experts

    results = {}
    for layer_idx in range(num_layers):
        layer_dists = distributions[:, layer_idx, :]  # [num_fragments, num_experts]

        # Per-fragment metrics
        active = (layer_dists > threshold).sum(axis=1)  # [num_fragments]
        max_share = layer_dists.max(axis=1)  # [num_fragments]

        # Entropy (handle zeros)
        with np.errstate(divide="ignore", invalid="ignore"):
            log_dists = np.where(layer_dists > 0, np.log2(layer_dists), 0)
        entropy = -(layer_dists * log_dists).sum(axis=1)  # [num_fragments]
        max_entropy = np.log2(num_experts)  # 3.0 for 8 experts

        results[layer_idx] = {
            "active_experts": {
                "mean": float(active.mean()),
                "std": float(active.std()),
                "median": float(np.median(active)),
                "histogram": np.bincount(active.astype(int), minlength=num_experts + 1).tolist(),
            },
            "max_expert_share": {
                "mean": float(max_share.mean()),
                "std": float(max_share.std()),
                "median": float(np.median(max_share)),
            },
            "entropy": {
                "mean": float(entropy.mean()),
                "std": float(entropy.std()),
                "max_possible": float(max_entropy),
                "normalized_mean": float(entropy.mean() / max_entropy),
            },
        }

    return results


def analyze_cross_fragment_diversity(distributions, num_experts):
    """
    Check whether different fragments use different expert subsets.

    For each layer:
    - Find each fragment's dominant expert (argmax)
    - Count how many distinct experts are dominant across fragments
    - Compute pairwise Jensen-Shannon divergence between fragment distributions
    """
    from scipy.spatial.distance import jensenshannon

    num_fragments, num_layers, _ = distributions.shape

    results = {}
    for layer_idx in range(num_layers):
        layer_dists = distributions[:, layer_idx, :]

        # Dominant expert per fragment
        dominant = layer_dists.argmax(axis=1)  # [num_fragments]
        dominant_counts = Counter(int(d) for d in dominant)
        distinct_dominant = len(dominant_counts)

        # Pairwise JSD (sample if too many fragments)
        max_pairs = 500
        n = len(layer_dists)
        if n > 100:
            rng = np.random.RandomState(42)
            sample_idx = rng.choice(n, min(100, n), replace=False)
            sample_dists = layer_dists[sample_idx]
        else:
            sample_dists = layer_dists

        jsds = []
        for i in range(len(sample_dists)):
            for j in range(i + 1, len(sample_dists)):
                if len(jsds) >= max_pairs:
                    break
                jsd = jensenshannon(sample_dists[i], sample_dists[j])
                if not np.isnan(jsd):
                    jsds.append(float(jsd))
            if len(jsds) >= max_pairs:
                break

        results[layer_idx] = {
            "distinct_dominant_experts": distinct_dominant,
            "dominant_expert_distribution": dict(dominant_counts.most_common()),
            "pairwise_jsd": {
                "mean": float(np.mean(jsds)) if jsds else 0.0,
                "std": float(np.std(jsds)) if jsds else 0.0,
                "median": float(np.median(jsds)) if jsds else 0.0,
            },
        }

    return results


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    init_distributed()
    init_parallel_state()

    parser = argparse.ArgumentParser(
        description="Per-fragment expert routing analysis on training data"
    )
    parser.add_argument("--checkpoint", type=str, required=True)
    parser.add_argument("--config", type=str, required=True)
    parser.add_argument("--tokenizer", type=str, default="DOEJGI/GenomeOcean-4B")
    parser.add_argument("--data-path", type=str, required=True,
                        help="Megatron-format training data path")
    parser.add_argument("--seq-length", type=int, default=1024)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--num-batches", type=int, default=50)
    parser.add_argument("--min-fragment-len", type=int, default=10,
                        help="Minimum fragment length in tokens (shorter fragments discarded)")
    parser.add_argument("--output-dir", type=str, required=True)
    parser.add_argument("--model-label", type=str, default="model")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    # Load model
    logging.info("Loading model from %s", args.checkpoint)
    model, tokenizer = load_moe_model(args)
    device = next(model.parameters()).device

    num_experts = model.config.num_moe_experts
    num_layers = model.config.num_layers
    top_k = model.config.moe_router_topk

    # Load training data
    from nemo.collections import llm

    data = llm.PreTrainingDataModule(
        paths={
            "train": [args.data_path],
            "validation": [args.data_path],
            "test": [args.data_path],
        },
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

    # Collect per-token routing
    logging.info("Collecting per-token expert assignments (%d batches)...", args.num_batches)
    expert_indices, token_ids, batch_boundaries = collect_per_token_routing(
        model, val_loader, args.num_batches, device
    )
    total_tokens = len(token_ids)
    logging.info("Collected %d tokens across %d batches", total_tokens, args.num_batches)

    # Count [SEP] tokens
    sep_count = int((token_ids == SEP_TOKEN_ID).sum())
    logging.info("[SEP] tokens found: %d (%.1f%% of total)", sep_count, 100 * sep_count / max(total_tokens, 1))

    # Split into fragments
    fragments = split_into_fragments(token_ids, min_fragment_len=args.min_fragment_len)
    logging.info("Fragments after splitting: %d (min_len=%d)", len(fragments), args.min_fragment_len)

    if not fragments:
        logging.error("No fragments found! Are there [SEP] tokens in the training data?")
        return

    # Fragment length statistics
    frag_lengths = np.array([end - start for start, end in fragments])
    logging.info(
        "Fragment lengths: mean=%.1f, median=%.1f, min=%d, max=%d, std=%.1f",
        frag_lengths.mean(), np.median(frag_lengths),
        frag_lengths.min(), frag_lengths.max(), frag_lengths.std(),
    )

    # Compute per-fragment routing distributions
    logging.info("Computing per-fragment routing distributions...")
    distributions, lengths = compute_fragment_routing(
        expert_indices, fragments, num_experts, num_layers, top_k
    )

    # Analysis 1: Per-fragment concentration
    logging.info("Analyzing per-fragment routing concentration...")
    concentration = analyze_fragment_concentration(distributions, lengths, num_experts)

    # Analysis 2: Cross-fragment diversity
    logging.info("Analyzing cross-fragment routing diversity...")
    diversity = analyze_cross_fragment_diversity(distributions, num_experts)

    # Analysis 3: Whole-batch routing (for comparison)
    logging.info("Computing whole-batch routing (for comparison)...")
    batch_concentration = {}
    for layer_idx in range(num_layers):
        all_layer = expert_indices[layer_idx].numpy().flatten()
        counts = np.bincount(all_layer, minlength=num_experts).astype(np.float32)
        total = counts.sum()
        pct = counts / total * 100 if total > 0 else counts
        active = int((pct > (100.0 / (2 * num_experts))).sum())
        batch_concentration[layer_idx] = {
            "pct": pct.tolist(),
            "active_experts": active,
        }

    # Save results
    results = {
        "model_label": args.model_label,
        "checkpoint": args.checkpoint,
        "total_tokens": total_tokens,
        "sep_count": sep_count,
        "num_fragments": len(fragments),
        "fragment_length_stats": {
            "mean": float(frag_lengths.mean()),
            "median": float(np.median(frag_lengths)),
            "min": int(frag_lengths.min()),
            "max": int(frag_lengths.max()),
            "std": float(frag_lengths.std()),
        },
        "per_fragment_concentration": {str(k): v for k, v in concentration.items()},
        "cross_fragment_diversity": {str(k): v for k, v in diversity.items()},
        "whole_batch_routing": {str(k): v for k, v in batch_concentration.items()},
    }

    out_path = os.path.join(args.output_dir, f"fragment_routing_{args.model_label}.json")
    with open(out_path, "w") as f:
        json.dump(results, f, indent=2)
    logging.info("Saved results to %s", out_path)

    # Print summary
    print("\n" + "=" * 70)
    print(f"Per-Fragment Routing Analysis — {args.model_label}")
    print("=" * 70)
    print(f"Tokens: {total_tokens:,}  |  [SEP] tokens: {sep_count:,}  |  Fragments: {len(fragments):,}")
    print(f"Fragment length: mean={frag_lengths.mean():.0f}, median={np.median(frag_lengths):.0f}")
    print()

    print("Per-layer comparison: whole-batch vs per-fragment routing")
    print(f"{'Layer':>5}  {'Batch active':>12}  {'Frag active (mean)':>18}  {'Frag active (med)':>18}  {'Frag max_share':>14}  {'Frag entropy':>12}  {'Distinct dom':>12}  {'Frag JSD':>10}")
    print("-" * 110)

    for layer_idx in range(num_layers):
        bc = batch_concentration[layer_idx]
        fc = concentration[layer_idx]
        fd = diversity[layer_idx]

        print(
            f"{layer_idx:>5}  "
            f"{bc['active_experts']:>12d}  "
            f"{fc['active_experts']['mean']:>18.1f}  "
            f"{fc['active_experts']['median']:>18.1f}  "
            f"{fc['max_expert_share']['mean']:>14.1%}  "
            f"{fc['entropy']['normalized_mean']:>12.1%}  "
            f"{fd['distinct_dominant_experts']:>12d}  "
            f"{fd['pairwise_jsd']['mean']:>10.4f}"
        )

    print()
    print("KEY:")
    print("  Batch active    = experts with >6.25% share across ALL tokens (whole-batch)")
    print("  Frag active     = mean/median experts with >6.25% share PER FRAGMENT")
    print("  Frag max_share  = mean fraction going to dominant expert per fragment")
    print("  Frag entropy    = normalized Shannon entropy (1.0 = uniform, 0.0 = one expert)")
    print("  Distinct dom    = how many different experts are dominant across fragments")
    print("  Frag JSD        = mean pairwise JSD between fragment routing distributions")
    print()
    print("INTERPRETATION:")
    print("  If Batch active=8 but Frag active=2-3 AND Distinct dom=6-8 AND JSD high:")
    print("    → Fragments route to different expert subsets. 'Balanced' batch routing is")
    print("      an average. Reference genome 'collapse' is real content-dependent specialization.")
    print()
    print("  If Batch active=8 AND Frag active=7-8:")
    print("    → Each fragment genuinely uses all experts. Reference genome collapse is a")
    print("      distribution shift artifact — something about contiguous single-organism input")
    print("      causes the router to degrade.")
    print("=" * 70)


if __name__ == "__main__":
    main()
