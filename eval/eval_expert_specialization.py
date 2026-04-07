#!/usr/bin/env python3
"""
Expert specialization analysis: collect per-token expert assignments and
compositional features to study whether MoE experts develop biological
specialization.

Two modes:
  --mode unsupervised   Phase A: runs on Megatron training data, collects
                        expert assignments + token-level sequence features.
  --mode discovery      Phase B (RQ2 Step 2): runs on FASTA reference genomes,
                        labels each token by its primary expert, applies windowed
                        smoothing, and finds contiguous expert-dominated segments
                        with genomic coordinates.

Reuses model loading and hook patterns from eval_moe_experts.py and eval_utils.py.
"""

import argparse
import json
import logging
import os
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
from transformers import AutoTokenizer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


# ---------------------------------------------------------------------------
# Compositional feature computation (from decoded DNA token strings)
# ---------------------------------------------------------------------------

DINUCLEOTIDES = [a + b for a in "ACGT" for b in "ACGT"]  # 16 dinucleotides


def gc_content(seq: str) -> float:
    """Fraction of G+C bases in a DNA string."""
    if not seq:
        return 0.0
    seq = seq.upper()
    gc = sum(1 for c in seq if c in "GC")
    total = sum(1 for c in seq if c in "ACGT")
    return gc / total if total > 0 else 0.0


def dinucleotide_frequencies(seq: str) -> np.ndarray:
    """Compute 16-dimensional dinucleotide frequency vector."""
    seq = seq.upper()
    counts = np.zeros(16, dtype=np.float32)
    di_to_idx = {d: i for i, d in enumerate(DINUCLEOTIDES)}
    total = 0
    for i in range(len(seq) - 1):
        di = seq[i : i + 2]
        if di in di_to_idx:
            counts[di_to_idx[di]] += 1
            total += 1
    if total > 0:
        counts /= total
    return counts


def linguistic_complexity(seq: str, k: int = 3) -> float:
    """Linguistic complexity: unique k-mers / possible k-mers."""
    seq = seq.upper()
    if len(seq) < k:
        return 0.0
    observed = len(set(seq[i : i + k] for i in range(len(seq) - k + 1)))
    possible = min(4**k, len(seq) - k + 1)
    return observed / possible if possible > 0 else 0.0


def homopolymer_content(seq: str, min_run: int = 3) -> float:
    """Fraction of bases in homopolymer runs of >= min_run identical bases."""
    seq = seq.upper()
    if not seq:
        return 0.0
    in_run = 0
    i = 0
    while i < len(seq):
        j = i + 1
        while j < len(seq) and seq[j] == seq[i]:
            j += 1
        run_len = j - i
        if run_len >= min_run and seq[i] in "ACGT":
            in_run += run_len
        i = j
    total = sum(1 for c in seq if c in "ACGT")
    return in_run / total if total > 0 else 0.0


def compute_token_features(token_str: str) -> dict:
    """Compute all compositional features for a single token's DNA string."""
    seq = token_str.upper().replace(" ", "")
    # Filter to only ACGT characters for feature computation
    dna_only = "".join(c for c in seq if c in "ACGT")
    return {
        "gc": gc_content(dna_only),
        "length": len(dna_only),
        "dinucleotides": dinucleotide_frequencies(dna_only),
        "complexity": linguistic_complexity(dna_only),
        "homopolymer": homopolymer_content(dna_only),
    }


# ---------------------------------------------------------------------------
# Model loading (reuse patterns from eval_moe_experts.py / eval_utils.py)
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
    """Load MoE model from distributed checkpoint. Same as eval_moe_experts.py."""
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

    # Try both prefix conventions
    param_map = dict(mc_model.named_parameters())
    buf_map = dict(mc_model.named_buffers())
    is_upcycle_style = (
        "iter_0000001" in args.checkpoint or "upcycled" in args.checkpoint
    )
    prefix_order = ("", "module.") if is_upcycle_style else ("module.", "")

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


# ---------------------------------------------------------------------------
# Phase A: Unsupervised — Per-token expert assignment collection
# ---------------------------------------------------------------------------


def collect_per_token_expert_assignments(
    model, dataloader, tokenizer, num_batches: int, device
):
    """
    Register hooks on MoE routers to capture per-token expert assignments.
    Returns:
        expert_indices: [num_layers, total_tokens, top_k] int8
        expert_weights: [num_layers, total_tokens, top_k] float16
        token_ids: [total_tokens] int32
    """
    num_experts = model.config.num_moe_experts
    num_layers = model.config.num_layers
    top_k = model.config.moe_router_topk

    # Accumulate per-batch results
    all_indices = [[] for _ in range(num_layers)]  # per layer
    all_weights = [[] for _ in range(num_layers)]
    all_token_ids = []

    captured = {"logged_format": False}

    def make_router_hook(layer_idx):
        def hook(module, inp, outp):
            if not captured["logged_format"]:
                captured["logged_format"] = True
                if isinstance(outp, tuple):
                    fmt = [
                        (type(x).__name__, getattr(x, "shape", None), getattr(x, "dtype", None))
                        for x in outp
                    ]
                    logging.info("Router output format (layer %d): tuple of %d: %s", layer_idx, len(outp), fmt)
                else:
                    logging.info(
                        "Router output format (layer %d): %s shape=%s",
                        layer_idx, type(outp).__name__, getattr(outp, "shape", None),
                    )

            if isinstance(outp, tuple) and len(outp) >= 2:
                probs, routing_map = outp[0], outp[1]
                if isinstance(probs, torch.Tensor) and isinstance(routing_map, torch.Tensor):
                    # Case 1: integer expert indices [batch*seq, top_k] or [batch, seq, top_k]
                    if routing_map.dtype in (torch.long, torch.int32, torch.int64):
                        indices = routing_map.reshape(-1, top_k).cpu().to(torch.int8)
                        weights = probs.reshape(-1, top_k).cpu().to(torch.float16)
                        all_indices[layer_idx].append(indices)
                        all_weights[layer_idx].append(weights)

                    # Case 2: binary routing map [tokens, experts]
                    elif routing_map.dim() == 2 and routing_map.shape[-1] == num_experts:
                        # Vectorized: use probs to get top-k indices and weights
                        top_weights, top_idx = probs.float().topk(top_k, dim=-1)
                        all_indices[layer_idx].append(
                            top_idx.cpu().to(torch.int8)
                        )
                        all_weights[layer_idx].append(
                            top_weights.cpu().to(torch.float16)
                        )

                    # Case 3: float indices [tokens, top_k]
                    elif routing_map.dim() == 2 and routing_map.shape[-1] == top_k:
                        indices = routing_map.long().reshape(-1, top_k).cpu().to(torch.int8)
                        weights = probs.reshape(-1, top_k).cpu().to(torch.float16)
                        all_indices[layer_idx].append(indices)
                        all_weights[layer_idx].append(weights)

            # Case 4: single tensor — router logits
            elif isinstance(outp, torch.Tensor) and outp.dim() == 2 and outp.shape[-1] == num_experts:
                probs_softmax = torch.softmax(outp.float(), dim=-1)
                top_weights, top_idx = probs_softmax.topk(top_k, dim=-1)
                all_indices[layer_idx].append(top_idx.cpu().to(torch.int8))
                all_weights[layer_idx].append(top_weights.cpu().to(torch.float16))

        return hook

    # Register hooks
    hooks = []
    mc = model.module if hasattr(model, "module") else model
    for i, layer in enumerate(mc.decoder.layers):
        if hasattr(layer, "mlp") and hasattr(layer.mlp, "router"):
            h = layer.mlp.router.register_forward_hook(make_router_hook(i))
            hooks.append(h)
        elif hasattr(layer, "mlp"):
            h = layer.mlp.register_forward_hook(make_router_hook(i))
            hooks.append(h)

    # Run forward passes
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

                # Extract token IDs before forward pass
                if isinstance(batch, dict):
                    tokens = batch.get("tokens")
                    if tokens is None:
                        tokens = batch.get("input_ids")
                else:
                    tokens = batch[0] if batch else None
                if tokens is not None:
                    all_token_ids.append(tokens.cpu().flatten().to(torch.int32))

                _ = model.validation_step(batch, bi)

                if (bi + 1) % 50 == 0:
                    logging.info("Processed batch %d / %d", bi + 1, num_batches)
    finally:
        for h in hooks:
            h.remove()

    # Concatenate results
    token_ids = torch.cat(all_token_ids) if all_token_ids else torch.tensor([], dtype=torch.int32)
    expert_indices = []
    expert_weights = []
    for layer_idx in range(num_layers):
        if all_indices[layer_idx]:
            expert_indices.append(torch.cat(all_indices[layer_idx], dim=0))
            expert_weights.append(torch.cat(all_weights[layer_idx], dim=0))
        else:
            expert_indices.append(torch.zeros(0, top_k, dtype=torch.int8))
            expert_weights.append(torch.zeros(0, top_k, dtype=torch.float16))

    return expert_indices, expert_weights, token_ids


def decode_tokens_to_dna(token_ids: torch.Tensor, tokenizer) -> list[str]:
    """Decode token IDs back to DNA strings."""
    ids = token_ids.tolist()
    strings = []
    for tid in ids:
        try:
            s = tokenizer.convert_ids_to_tokens(tid)
            if s is None:
                s = ""
            # HF tokenizers may return special prefix characters
            s = s.replace("▁", "").replace("Ġ", "").strip()
            strings.append(s)
        except Exception:
            strings.append("")
    return strings


def compute_unsupervised_stats(
    expert_indices: list[torch.Tensor],
    expert_weights: list[torch.Tensor],
    token_strings: list[str],
    num_experts: int,
    num_layers: int,
    top_k: int,
):
    """
    Compute per-expert aggregated statistics from token-level data.
    Returns dict of JSON-serializable results.
    """
    logging.info("Computing token-level features for %d tokens...", len(token_strings))

    # Pre-compute features for all tokens
    gc_values = np.zeros(len(token_strings), dtype=np.float32)
    complexity_values = np.zeros(len(token_strings), dtype=np.float32)
    homopolymer_values = np.zeros(len(token_strings), dtype=np.float32)
    length_values = np.zeros(len(token_strings), dtype=np.int32)
    dinuc_matrix = np.zeros((len(token_strings), 16), dtype=np.float32)

    for i, s in enumerate(token_strings):
        feats = compute_token_features(s)
        gc_values[i] = feats["gc"]
        complexity_values[i] = feats["complexity"]
        homopolymer_values[i] = feats["homopolymer"]
        length_values[i] = feats["length"]
        dinuc_matrix[i] = feats["dinucleotides"]
        if (i + 1) % 100000 == 0:
            logging.info("  Features computed for %d / %d tokens", i + 1, len(token_strings))

    results = {
        "gc_distributions": {},
        "dinucleotide_profiles": {},
        "complexity_distributions": {},
        "token_length_stats": {},
        "homopolymer_distributions": {},
        "coselection_matrices": {},
    }

    for layer_idx in range(num_layers):
        indices = expert_indices[layer_idx].numpy()  # [N, top_k]
        n_tokens = indices.shape[0]
        if n_tokens == 0:
            continue

        layer_key = str(layer_idx)

        # Per-expert GC, complexity, homopolymer, length distributions
        gc_per_expert = {}
        dinuc_per_expert = {}
        complexity_per_expert = {}
        length_per_expert = {}
        homopolymer_per_expert = {}

        for e in range(num_experts):
            # Find all tokens routed to this expert (across top-k slots)
            mask = np.zeros(n_tokens, dtype=bool)
            for k in range(top_k):
                mask |= indices[:, k] == e

            count = mask.sum()
            if count == 0:
                gc_per_expert[str(e)] = {"mean": 0, "std": 0, "count": 0}
                dinuc_per_expert[str(e)] = [0.0] * 16
                complexity_per_expert[str(e)] = {"mean": 0, "std": 0, "count": 0}
                length_per_expert[str(e)] = {"mean": 0, "std": 0, "count": 0}
                homopolymer_per_expert[str(e)] = {"mean": 0, "std": 0, "count": 0}
                continue

            gc_sel = gc_values[:n_tokens][mask]
            gc_per_expert[str(e)] = {
                "mean": float(gc_sel.mean()),
                "std": float(gc_sel.std()),
                "count": int(count),
                "histogram": np.histogram(gc_sel, bins=20, range=(0, 1))[0].tolist(),
            }

            dinuc_sel = dinuc_matrix[:n_tokens][mask]
            dinuc_per_expert[str(e)] = dinuc_sel.mean(axis=0).tolist()

            comp_sel = complexity_values[:n_tokens][mask]
            complexity_per_expert[str(e)] = {
                "mean": float(comp_sel.mean()),
                "std": float(comp_sel.std()),
                "count": int(count),
            }

            len_sel = length_values[:n_tokens][mask].astype(np.float64)
            length_per_expert[str(e)] = {
                "mean": float(len_sel.mean()),
                "std": float(len_sel.std()),
                "count": int(count),
            }

            homo_sel = homopolymer_values[:n_tokens][mask]
            homopolymer_per_expert[str(e)] = {
                "mean": float(homo_sel.mean()),
                "std": float(homo_sel.std()),
                "count": int(count),
            }

        results["gc_distributions"][layer_key] = gc_per_expert
        results["dinucleotide_profiles"][layer_key] = dinuc_per_expert
        results["complexity_distributions"][layer_key] = complexity_per_expert
        results["token_length_stats"][layer_key] = length_per_expert
        results["homopolymer_distributions"][layer_key] = homopolymer_per_expert

        # Co-selection matrix: how often is expert i selected alongside expert j?
        coselection = np.zeros((num_experts, num_experts), dtype=np.int64)
        if top_k >= 2:
            for t in range(n_tokens):
                selected = set()
                for k in range(top_k):
                    eidx = int(indices[t, k])
                    if 0 <= eidx < num_experts:
                        selected.add(eidx)
                for ei in selected:
                    for ej in selected:
                        if ei != ej:
                            coselection[ei, ej] += 1

        results["coselection_matrices"][layer_key] = coselection.tolist()

    # Add global summary
    results["num_tokens"] = len(token_strings)
    results["num_layers"] = num_layers
    results["num_experts"] = num_experts
    results["top_k"] = top_k
    results["overall_gc_mean"] = float(gc_values.mean())
    results["overall_gc_std"] = float(gc_values.std())
    results["dinucleotide_names"] = DINUCLEOTIDES

    return results


# ---------------------------------------------------------------------------
# Phase B: Annotated — Reference genome inference
# ---------------------------------------------------------------------------


def load_fasta(fasta_path: str) -> dict[str, str]:
    """Load a FASTA file into {contig_name: sequence} dict."""
    contigs = {}
    current_name = None
    current_seq = []
    with open(fasta_path) as f:
        for line in f:
            line = line.strip()
            if line.startswith(">"):
                if current_name is not None:
                    contigs[current_name] = "".join(current_seq)
                current_name = line[1:].split()[0]
                current_seq = []
            else:
                current_seq.append(line.upper())
    if current_name is not None:
        contigs[current_name] = "".join(current_seq)
    return contigs


def build_token_coordinate_map(
    sequence: str, tokenizer
) -> list[tuple[int, int]]:
    """
    Tokenize a raw DNA string and map each token to (bp_start, bp_end).
    Each BPE token string is a literal DNA substring.
    """
    # Clean sequence
    sequence = sequence.upper()
    sequence = "".join(c for c in sequence if c in "ACGTN")

    token_ids = tokenizer.encode(sequence, add_special_tokens=False)
    token_strings = [tokenizer.convert_ids_to_tokens(tid) for tid in token_ids]

    coords = []
    bp_pos = 0
    for ts in token_strings:
        # Clean token string
        clean = ts.replace("▁", "").replace("Ġ", "").strip().upper()
        clean = "".join(c for c in clean if c in "ACGTN")
        token_len = len(clean)
        coords.append((bp_pos, bp_pos + token_len))
        bp_pos += token_len

    # Validate: sum of token lengths should approximately match sequence length
    total_bp = sum(end - start for start, end in coords)
    if abs(total_bp - len(sequence)) > len(sequence) * 0.01:
        logging.warning(
            "Token coordinate mismatch: %d token bp vs %d sequence bp (%.1f%%)",
            total_bp, len(sequence), 100 * abs(total_bp - len(sequence)) / max(len(sequence), 1),
        )

    return coords, token_ids


def chunk_genome(
    sequence: str,
    tokenizer,
    window: int = 1024,
    stride: int = 512,
) -> list[dict]:
    """
    Sliding window over a genome sequence.
    Returns list of chunks, each with token_ids and coordinate info.
    Only keeps central tokens (discards boundary tokens).
    """
    coords, token_ids = build_token_coordinate_map(sequence, tokenizer)
    if len(token_ids) == 0:
        return []

    chunks = []
    margin = (window - stride) // 2  # tokens to discard on each side

    for start in range(0, len(token_ids), stride):
        end = min(start + window, len(token_ids))
        chunk_ids = token_ids[start:end]

        # Determine which tokens are "central" (not boundary)
        if start == 0:
            # First chunk: keep everything except right margin
            central_start = 0
            central_end = min(stride, len(chunk_ids))
        elif end == len(token_ids):
            # Last chunk: keep everything except left margin
            central_start = margin
            central_end = len(chunk_ids)
        else:
            # Middle chunk: keep only central stride tokens
            central_start = margin
            central_end = margin + stride

        central_end = min(central_end, len(chunk_ids))

        if central_start >= central_end:
            continue

        # Global token indices for coordinate lookup
        global_central_start = start + central_start
        global_central_end = start + central_end

        chunks.append({
            "token_ids": chunk_ids,
            "central_range": (central_start, central_end),
            "global_range": (global_central_start, global_central_end),
            "coords": coords[global_central_start:global_central_end],
        })

        if end >= len(token_ids):
            break

    return chunks


def mode_filter(values: np.ndarray, window: int, num_classes: int) -> np.ndarray:
    """Apply a sliding-window mode filter to smooth categorical assignments."""
    if window <= 1:
        return values.copy()
    n = len(values)
    filtered = np.empty(n, dtype=values.dtype)
    half = window // 2
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        counts = np.bincount(values[lo:hi], minlength=num_classes)
        filtered[i] = counts.argmax()
    return filtered


def discover_segments(
    expert_primary: np.ndarray,
    token_coords: list[tuple[int, int]],
    contig_name: str,
    window: int = 50,
    min_tokens: int = 20,
    num_experts: int = 8,
) -> list[dict]:
    """
    Find contiguous genome segments dominated by the same expert.

    1. Smooth raw per-token primary expert assignments with a mode filter.
    2. Run-length encode the smoothed sequence into segments.
    3. Filter segments shorter than min_tokens.

    Returns list of segment dicts with genomic coordinates.
    """
    if len(expert_primary) == 0:
        return []

    smoothed = mode_filter(expert_primary, window, num_experts)

    segments = []
    seg_start = 0
    current_expert = int(smoothed[0])

    for i in range(1, len(smoothed)):
        if int(smoothed[i]) != current_expert:
            if i - seg_start >= min_tokens:
                bp_start = token_coords[seg_start][0]
                bp_end = token_coords[i - 1][1]
                raw_seg = expert_primary[seg_start:i]
                counts = np.bincount(raw_seg, minlength=num_experts)
                total = counts.sum()
                dominant_share = counts[current_expert] / total if total > 0 else 0
                counts_copy = counts.copy()
                counts_copy[current_expert] = 0
                secondary = int(counts_copy.argmax())
                secondary_share = counts_copy[secondary] / total if total > 0 else 0

                segments.append({
                    "contig": contig_name,
                    "start_bp": int(bp_start),
                    "end_bp": int(bp_end),
                    "length_bp": int(bp_end - bp_start),
                    "num_tokens": i - seg_start,
                    "dominant_expert": current_expert,
                    "dominant_share": round(float(dominant_share), 4),
                    "secondary_expert": secondary,
                    "secondary_share": round(float(secondary_share), 4),
                })

            seg_start = i
            current_expert = int(smoothed[i])

    # Last segment
    i = len(smoothed)
    if i - seg_start >= min_tokens:
        bp_start = token_coords[seg_start][0]
        bp_end = token_coords[i - 1][1]
        raw_seg = expert_primary[seg_start:i]
        counts = np.bincount(raw_seg, minlength=num_experts)
        total = counts.sum()
        dominant_share = counts[current_expert] / total if total > 0 else 0
        counts_copy = counts.copy()
        counts_copy[current_expert] = 0
        secondary = int(counts_copy.argmax())
        secondary_share = counts_copy[secondary] / total if total > 0 else 0

        segments.append({
            "contig": contig_name,
            "start_bp": int(bp_start),
            "end_bp": int(bp_end),
            "length_bp": int(bp_end - bp_start),
            "num_tokens": i - seg_start,
            "dominant_expert": current_expert,
            "dominant_share": round(float(dominant_share), 4),
            "secondary_expert": secondary,
            "secondary_share": round(float(secondary_share), 4),
        })

    return segments


def run_genome_discovery(
    model, tokenizer, genome_dir: str, device,
    seq_length: int = 1024, segment_window: int = 50, min_segment_tokens: int = 20,
):
    """
    Phase B (RQ2 Step 2): Run inference on reference genomes, label each token
    by its primary expert, and discover contiguous expert-dominated segments.

    Returns per-genome dict with segments per layer and raw expert assignments.
    """
    num_experts = model.config.num_moe_experts
    num_layers = model.config.num_layers
    top_k = model.config.moe_router_topk

    fasta_dir = os.path.join(genome_dir, "fasta")
    fasta_files = sorted(Path(fasta_dir).glob("*.fna")) + sorted(Path(fasta_dir).glob("*.fasta"))
    if not fasta_files:
        logging.error("No FASTA files found in %s", fasta_dir)
        return {}

    results = {}

    for fasta_path in fasta_files:
        genome_name = fasta_path.stem
        logging.info("Processing genome: %s", genome_name)

        contigs = load_fasta(str(fasta_path))

        # Per-contig data: list of (contig_name, expert_indices_per_layer, token_coords)
        contig_data = []

        for contig_name, sequence in contigs.items():
            if len(sequence) < 100:
                continue

            chunks = chunk_genome(sequence, tokenizer, window=seq_length, stride=seq_length // 2)
            if not chunks:
                continue

            chunk_indices = [[] for _ in range(num_layers)]

            def make_hook(layer_idx):
                def hook(module, inp, outp):
                    if isinstance(outp, tuple) and len(outp) >= 2:
                        probs, routing_map = outp[0], outp[1]
                        if isinstance(probs, torch.Tensor) and isinstance(routing_map, torch.Tensor):
                            if routing_map.dtype in (torch.long, torch.int32, torch.int64):
                                chunk_indices[layer_idx].append(
                                    routing_map.reshape(-1, top_k).cpu().to(torch.int8)
                                )
                            elif routing_map.dim() == 2 and routing_map.shape[-1] == num_experts:
                                _, top_idx = probs.float().topk(top_k, dim=-1)
                                chunk_indices[layer_idx].append(
                                    top_idx.cpu().to(torch.int8)
                                )
                            elif routing_map.dim() == 2 and routing_map.shape[-1] == top_k:
                                chunk_indices[layer_idx].append(
                                    routing_map.long().reshape(-1, top_k).cpu().to(torch.int8)
                                )
                    elif isinstance(outp, torch.Tensor) and outp.dim() == 2 and outp.shape[-1] == num_experts:
                        _, top_idx = outp.topk(top_k, dim=-1)
                        chunk_indices[layer_idx].append(top_idx.cpu().to(torch.int8))
                return hook

            hooks = []
            mc = model.module if hasattr(model, "module") else model
            for i, layer in enumerate(mc.decoder.layers):
                if hasattr(layer, "mlp") and hasattr(layer.mlp, "router"):
                    h = layer.mlp.router.register_forward_hook(make_hook(i))
                    hooks.append(h)

            contig_coords = []
            try:
                with torch.no_grad():
                    for chunk in chunks:
                        input_ids = torch.tensor(
                            chunk["token_ids"], dtype=torch.long, device=device
                        ).unsqueeze(0)

                        if input_ids.shape[1] < seq_length:
                            pad = torch.zeros(
                                1, seq_length - input_ids.shape[1],
                                dtype=torch.long, device=device,
                            )
                            input_ids = torch.cat([input_ids, pad], dim=1)

                        seq_len = input_ids.shape[1]
                        position_ids = torch.arange(
                            seq_len, dtype=torch.long, device=device
                        ).unsqueeze(0)
                        labels = input_ids.clone()
                        loss_mask = torch.ones(
                            1, seq_len, dtype=torch.float32, device=device
                        )
                        attention_mask = torch.ones(
                            1, seq_len, dtype=torch.long, device=device
                        )
                        batch = {
                            "tokens": input_ids,
                            "position_ids": position_ids,
                            "labels": labels,
                            "loss_mask": loss_mask,
                            "attention_mask": attention_mask,
                        }
                        _ = model.validation_step(batch, 0)
                        contig_coords.extend(chunk["coords"])
            finally:
                for h in hooks:
                    h.remove()

            # Extract central token indices from hook captures
            contig_expert_indices = []
            for layer_idx in range(num_layers):
                if chunk_indices[layer_idx]:
                    layer_all = torch.cat(chunk_indices[layer_idx], dim=0)
                    central_tokens = []
                    pos = 0
                    for chunk in chunks:
                        c_start, c_end = chunk["central_range"]
                        chunk_len = len(chunk["token_ids"])
                        if chunk_len < seq_length:
                            chunk_len = seq_length
                        central = layer_all[pos + c_start : pos + c_end]
                        central_tokens.append(central)
                        pos += chunk_len
                    if central_tokens:
                        contig_expert_indices.append(
                            torch.cat(central_tokens, dim=0).numpy()
                        )
                    else:
                        contig_expert_indices.append(
                            np.zeros((len(contig_coords), top_k), dtype=np.int8)
                        )
                else:
                    contig_expert_indices.append(
                        np.zeros((len(contig_coords), top_k), dtype=np.int8)
                    )

            if contig_coords:
                contig_data.append((contig_name, contig_expert_indices, contig_coords))

        if not contig_data:
            logging.warning("No tokens collected for %s", genome_name)
            continue

        # Discover segments per layer
        all_segments = {}  # layer_idx -> list of segment dicts
        total_tokens = sum(len(cd[2]) for cd in contig_data)

        for layer_idx in range(num_layers):
            layer_segments = []
            for contig_name, expert_indices_list, coords in contig_data:
                layer_indices = expert_indices_list[layer_idx]
                n = min(len(coords), layer_indices.shape[0])
                primary = layer_indices[:n, 0].astype(np.int32)
                segs = discover_segments(
                    primary, coords[:n], contig_name,
                    window=segment_window,
                    min_tokens=min_segment_tokens,
                    num_experts=num_experts,
                )
                layer_segments.extend(segs)
            all_segments[layer_idx] = layer_segments

        # Save raw expert assignments (stacked across contigs) for NPZ output
        all_indices = [[] for _ in range(num_layers)]
        all_coords = []
        all_contig_ids = []
        contig_names = []
        for ci, (contig_name, expert_indices_list, coords) in enumerate(contig_data):
            contig_names.append(contig_name)
            n = len(coords)
            all_coords.extend(coords)
            all_contig_ids.extend([ci] * n)
            for layer_idx in range(num_layers):
                all_indices[layer_idx].append(expert_indices_list[layer_idx][:n])

        expert_assignments = np.stack(
            [np.concatenate(layer, axis=0) for layer in all_indices]
        )  # [layers, tokens, top_k]

        results[genome_name] = {
            "segments": all_segments,
            "expert_assignments": expert_assignments,
            "token_coords": np.array(all_coords, dtype=np.int32),
            "contig_ids": np.array(all_contig_ids, dtype=np.int32),
            "contig_names": contig_names,
            "num_tokens": total_tokens,
        }

        total_segs = sum(len(s) for s in all_segments.values())
        logging.info(
            "  %s: %d tokens, %d total segments across %d layers",
            genome_name, total_tokens, total_segs, num_layers,
        )

    return results


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main():
    init_distributed()
    init_parallel_state()

    parser = argparse.ArgumentParser(description="Expert specialization analysis")
    parser.add_argument("--mode", type=str, required=True, choices=["unsupervised", "discovery"])
    parser.add_argument("--checkpoint", type=str, required=True)
    parser.add_argument("--config", type=str, required=True)
    parser.add_argument("--tokenizer", type=str, default="DOEJGI/GenomeOcean-4B")
    parser.add_argument("--data-path", type=str, default=None, help="Megatron data path (unsupervised mode)")
    parser.add_argument("--genome-dir", type=str, default=None, help="Reference genome FASTA directory (discovery mode)")
    parser.add_argument("--seq-length", type=int, default=1024)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--num-batches", type=int, default=200)
    parser.add_argument("--segment-window", type=int, default=50, help="Mode filter window size in tokens (discovery mode)")
    parser.add_argument("--min-segment-tokens", type=int, default=20, help="Minimum segment length in tokens (discovery mode)")
    parser.add_argument("--output-dir", type=str, required=True)
    parser.add_argument("--model-label", type=str, default="model", help="Label for output files")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    logging.info("Loading MoE model from %s", args.checkpoint)
    model, tokenizer = load_moe_model(args)
    device = next(model.parameters()).device

    num_experts = model.config.num_moe_experts
    num_layers = model.config.num_layers
    top_k = model.config.moe_router_topk

    if args.mode == "unsupervised":
        if args.data_path is None:
            parser.error("--data-path required for unsupervised mode")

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

        logging.info("Collecting per-token expert assignments (%d batches)...", args.num_batches)
        expert_indices, expert_weights, token_ids = collect_per_token_expert_assignments(
            model, val_loader, tokenizer, args.num_batches, device
        )

        logging.info("Decoding %d tokens to DNA strings...", len(token_ids))
        token_strings = decode_tokens_to_dna(token_ids, tokenizer)

        logging.info("Computing unsupervised statistics...")
        stats = compute_unsupervised_stats(
            expert_indices, expert_weights, token_strings,
            num_experts, num_layers, top_k,
        )
        stats["model_label"] = args.model_label
        stats["checkpoint"] = args.checkpoint

        # Save results
        out_base = args.output_dir
        for key in ["gc_distributions", "dinucleotide_profiles", "complexity_distributions",
                     "token_length_stats", "homopolymer_distributions", "coselection_matrices"]:
            out_path = os.path.join(out_base, f"expert_{key}.json")
            payload = {
                key: stats[key],
                "num_tokens": stats["num_tokens"],
                "num_layers": stats["num_layers"],
                "num_experts": stats["num_experts"],
                "top_k": stats["top_k"],
                "model_label": stats["model_label"],
            }
            if key == "dinucleotide_profiles":
                payload["dinucleotide_names"] = DINUCLEOTIDES
            if key == "gc_distributions":
                payload["overall_gc_mean"] = stats["overall_gc_mean"]
                payload["overall_gc_std"] = stats["overall_gc_std"]
            with open(out_path, "w") as f:
                json.dump(payload, f, indent=2)
            logging.info("Saved %s", out_path)

        # Save sampled raw assignments for detailed analysis
        sample_size = min(10000, len(token_ids))
        sample_idx = np.random.RandomState(42).choice(len(token_ids), sample_size, replace=False)
        raw_path = os.path.join(out_base, "raw_assignments.npz")
        np.savez_compressed(
            raw_path,
            sample_indices=sample_idx,
            token_ids=token_ids.numpy()[sample_idx],
            expert_indices=np.stack([ei.numpy()[sample_idx] for ei in expert_indices]),
            expert_weights=np.stack([ew.numpy()[sample_idx] for ew in expert_weights]),
        )
        logging.info("Saved raw assignments sample to %s", raw_path)

    elif args.mode == "discovery":
        if args.genome_dir is None:
            parser.error("--genome-dir required for discovery mode")

        logging.info("Running segment discovery on reference genomes...")
        genome_results = run_genome_discovery(
            model, tokenizer, args.genome_dir, device,
            seq_length=args.seq_length,
            segment_window=args.segment_window,
            min_segment_tokens=args.min_segment_tokens,
        )

        if not genome_results:
            logging.error("No genome results collected")
            return

        # Save per-genome outputs
        for genome_name, gdata in genome_results.items():
            # NPZ with raw expert assignments and coordinates
            npz_path = os.path.join(args.output_dir, f"{genome_name}.npz")
            np.savez_compressed(
                npz_path,
                expert_assignments=gdata["expert_assignments"],
                token_coords=gdata["token_coords"],
                contig_ids=gdata["contig_ids"],
                contig_names=np.array(gdata["contig_names"]),
            )
            logging.info("Saved %s", npz_path)

            # Per-layer segment TSVs
            for layer_idx, segments in gdata["segments"].items():
                if not segments:
                    continue
                tsv_path = os.path.join(
                    args.output_dir, f"{genome_name}_layer{layer_idx}_segments.tsv"
                )
                with open(tsv_path, "w") as f:
                    f.write("contig\tstart_bp\tend_bp\tlength_bp\tnum_tokens\t"
                            "dominant_expert\tdominant_share\tsecondary_expert\tsecondary_share\n")
                    for seg in segments:
                        f.write(
                            f"{seg['contig']}\t{seg['start_bp']}\t{seg['end_bp']}\t"
                            f"{seg['length_bp']}\t{seg['num_tokens']}\t"
                            f"{seg['dominant_expert']}\t{seg['dominant_share']}\t"
                            f"{seg['secondary_expert']}\t{seg['secondary_share']}\n"
                        )
                logging.info("Saved %s (%d segments)", tsv_path, len(segments))

        # Save summary JSON
        summary = {
            "model_label": args.model_label,
            "checkpoint": args.checkpoint,
            "segment_window": args.segment_window,
            "min_segment_tokens": args.min_segment_tokens,
            "genomes": {},
        }
        for genome_name, gdata in genome_results.items():
            per_layer = {}
            for layer_idx, segments in gdata["segments"].items():
                expert_counts = np.bincount(
                    [s["dominant_expert"] for s in segments], minlength=num_experts
                ).tolist() if segments else [0] * num_experts
                per_layer[str(layer_idx)] = {
                    "num_segments": len(segments),
                    "segments_per_expert": expert_counts,
                    "mean_segment_bp": int(np.mean([s["length_bp"] for s in segments])) if segments else 0,
                    "mean_dominant_share": round(float(np.mean([s["dominant_share"] for s in segments])), 4) if segments else 0,
                }
            summary["genomes"][genome_name] = {
                "num_tokens": gdata["num_tokens"],
                "num_contigs": len(gdata["contig_names"]),
                "per_layer": per_layer,
            }

        summary_path = os.path.join(args.output_dir, "discovery_summary.json")
        with open(summary_path, "w") as f:
            json.dump(summary, f, indent=2)
        logging.info("Saved summary to %s", summary_path)

        # Print summary
        print("\n" + "=" * 70)
        print("Expert Specialization — Segment Discovery (RQ2 Step 2)")
        print("=" * 70)
        print(f"Genomes: {len(genome_results)}  |  Window: {args.segment_window} tokens  |  Min: {args.min_segment_tokens} tokens")
        for genome_name, gdata in genome_results.items():
            print(f"\n  {genome_name}: {gdata['num_tokens']} tokens")
            for layer_idx in sorted(gdata["segments"].keys()):
                segs = gdata["segments"][layer_idx]
                if segs:
                    experts_used = len(set(s["dominant_expert"] for s in segs))
                    mean_bp = int(np.mean([s["length_bp"] for s in segs]))
                    mean_share = np.mean([s["dominant_share"] for s in segs])
                    print(f"    Layer {layer_idx:2d}: {len(segs):4d} segments, "
                          f"{experts_used} experts, mean {mean_bp:,}bp, "
                          f"mean share {mean_share:.1%}")
        print("=" * 70)

    logging.info("Done.")


if __name__ == "__main__":
    main()
