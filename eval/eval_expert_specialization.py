#!/usr/bin/env python3
"""
Expert specialization analysis: collect per-token expert assignments and
compositional features to study whether MoE experts develop biological
specialization.

Two modes:
  --mode unsupervised   Phase A: runs on Megatron training data, collects
                        expert assignments + token-level sequence features.
  --mode annotation     Phase B2 (primary): annotation-first analysis. For each
                        token, assigns a genomic class (CDS / rRNA / tRNA /
                        ncRNA / intergenic) from GFF annotations, then computes
                        per-layer P(expert | class), log2 enrichment over the
                        marginal P(expert), G-test of independence, and
                        Jensen-Shannon divergence. This mirrors the Mixtral
                        routing analysis (Jiang et al. 2024) and avoids the
                        ad-hoc smoothing hyperparameters.

Reuses model loading and hook patterns from eval_moe_experts.py and eval_utils.py.
"""

import argparse
import json
import logging
import os
from pathlib import Path

import numpy as np
import torch
from transformers import AutoTokenizer
from eval_utils import init_distributed, init_parallel_state, load_moe_model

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


# Phase B2: Annotation-first analysis
# ---------------------------------------------------------------------------
#
# Pipeline:
#   1. Load GFF-derived annotation TSV (contig, start, end, label)
#   2. Build per-bp class array with priority ordering (rRNA > tRNA > ncRNA > CDS)
#      Unannotated positions -> intergenic
#   3. Tokenize the genome and, for each BPE token, compute class fraction by
#      bp overlap. Keep tokens with purity >= threshold; drop boundary tokens.
#   4. Run model inference (chunked) and collect per-token expert indices AND
#      soft gate weights for every layer.
#   5. Aggregate per (layer, class, expert) using both hard (top-k indicator)
#      and soft (gate weight) assignments.
#   6. Compute enrichment = log2(P(e|c) / P(e)), G-test of independence, and
#      Jensen-Shannon divergence. Apply BH-FDR across (layer, class, expert).
#
# Classes use int8 codes for memory efficiency:
#   0 = intergenic, 1 = CDS, 2 = ncRNA, 3 = tRNA, 4 = rRNA, 255 = boundary/drop


CLASS_NAMES = ["intergenic", "CDS", "ncRNA", "tRNA", "rRNA"]
CLASS_TO_ID = {name: i for i, name in enumerate(CLASS_NAMES)}
# Higher priority wins when features overlap (structural RNA takes precedence)
CLASS_PRIORITY = {"intergenic": 0, "CDS": 1, "ncRNA": 2, "tRNA": 3, "rRNA": 4}
BOUNDARY_ID = 255


def load_annotations_tsv(tsv_path: str) -> dict[str, list[tuple[int, int, str]]]:
    """
    Load annotation TSV (header: contig start end label).
    Coordinates are 0-based, half-open as produced by preprocess_annotations.py.
    Returns {contig: [(start, end, label), ...]}.
    """
    annots: dict[str, list[tuple[int, int, str]]] = {}
    with open(tsv_path) as f:
        header = f.readline().strip().split("\t")
        try:
            i_contig = header.index("contig")
            i_start = header.index("start")
            i_end = header.index("end")
            i_label = header.index("label")
        except ValueError:
            raise RuntimeError(f"Unexpected TSV header in {tsv_path}: {header}")

        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 4:
                continue
            label = parts[i_label]
            if label not in CLASS_TO_ID:
                # Unknown feature (not in our 5-class schema) -> skip; leaves position as intergenic
                continue
            contig = parts[i_contig]
            start = int(parts[i_start])
            end = int(parts[i_end])
            annots.setdefault(contig, []).append((start, end, label))

    for c in annots:
        annots[c].sort(key=lambda x: (x[0], x[1]))
    return annots


def build_bp_class_array(
    contig_len: int, annotations: list[tuple[int, int, str]]
) -> np.ndarray:
    """
    Build a per-bp class-id array for a single contig. Overlapping annotations
    are resolved by priority (structural RNA > CDS > intergenic).
    """
    arr = np.zeros(contig_len, dtype=np.uint8)  # all intergenic (id=0)
    priority = np.zeros(contig_len, dtype=np.int8)  # priority of current label
    for start, end, label in annotations:
        s = max(0, start)
        e = min(contig_len, end)
        if s >= e:
            continue
        new_id = CLASS_TO_ID[label]
        new_pri = CLASS_PRIORITY[label]
        # Only overwrite positions whose current priority is lower
        region = priority[s:e]
        mask = new_pri > region
        if mask.any():
            arr[s:e][mask] = new_id
            priority[s:e][mask] = new_pri
    return arr


def assign_token_classes(
    token_coords: list[tuple[int, int]],
    bp_class: np.ndarray,
    purity_threshold: float,
) -> tuple[np.ndarray, np.ndarray]:
    """
    For each token, compute the fraction of its bp that belong to each class
    and assign the majority class. Tokens whose majority class covers less than
    `purity_threshold` of the token are marked BOUNDARY_ID (to be dropped).

    Returns:
        class_labels: (N,) uint8, with BOUNDARY_ID for mixed tokens
        purity: (N,) float32, the fraction of bp in the majority class
    """
    n_tok = len(token_coords)
    labels = np.full(n_tok, BOUNDARY_ID, dtype=np.uint8)
    purity = np.zeros(n_tok, dtype=np.float32)
    n_classes = len(CLASS_NAMES)

    for i, (s, e) in enumerate(token_coords):
        if e <= s:
            continue
        s_clip = max(0, s)
        e_clip = min(len(bp_class), e)
        if s_clip >= e_clip:
            continue
        segment = bp_class[s_clip:e_clip]
        counts = np.bincount(segment, minlength=n_classes)
        top = int(counts.argmax())
        top_count = int(counts[top])
        frac = top_count / (e_clip - s_clip)
        purity[i] = frac
        if frac >= purity_threshold:
            labels[i] = top
    return labels, purity


def _collect_genome_routing(
    model,
    tokenizer,
    sequence: str,
    device,
    seq_length: int,
    num_layers: int,
    num_experts: int,
    top_k: int,
    capture_full_probs: bool = False,
) -> tuple[list[tuple[int, int]], np.ndarray, np.ndarray, np.ndarray | None]:
    """
    Run chunked inference over a single contig and collect:
      - token_coords: list of (bp_start, bp_end) in the contig
      - indices: (num_layers, n_tokens, top_k) int8
      - weights: (num_layers, n_tokens, top_k) float32
      - full_probs: (num_layers, n_tokens, num_experts) float16 if capture_full_probs, else None
    Central tokens only (boundary windows discarded to avoid edge artifacts).
    """
    chunks = chunk_genome(sequence, tokenizer, window=seq_length, stride=seq_length // 2)
    if not chunks:
        empty_i = np.zeros((num_layers, 0, top_k), dtype=np.int8)
        empty_w = np.zeros((num_layers, 0, top_k), dtype=np.float32)
        empty_fp = np.zeros((num_layers, 0, num_experts), dtype=np.float16) if capture_full_probs else None
        return [], empty_i, empty_w, empty_fp

    chunk_indices = [[] for _ in range(num_layers)]
    chunk_weights = [[] for _ in range(num_layers)]
    chunk_full_probs = [[] for _ in range(num_layers)] if capture_full_probs else None

    def make_hook(layer_idx):
        def hook(module, inp, outp):
            # Capture full softmax from the gating linear layer
            if capture_full_probs and hasattr(module, "gating"):
                hidden = inp[0] if isinstance(inp, tuple) else inp
                if isinstance(hidden, torch.Tensor):
                    logits = module.gating(hidden.reshape(-1, hidden.shape[-1]))
                    full_sm = torch.softmax(logits.float(), dim=-1)
                    chunk_full_probs[layer_idx].append(full_sm.cpu().to(torch.float16))

            if isinstance(outp, tuple) and len(outp) >= 2:
                probs, routing_map = outp[0], outp[1]
                if isinstance(probs, torch.Tensor) and isinstance(routing_map, torch.Tensor):
                    if routing_map.dtype in (torch.long, torch.int32, torch.int64):
                        idx = routing_map.reshape(-1, top_k).cpu().to(torch.int8)
                        w = probs.reshape(-1, top_k).cpu().to(torch.float32)
                        chunk_indices[layer_idx].append(idx)
                        chunk_weights[layer_idx].append(w)
                    elif routing_map.dim() == 2 and routing_map.shape[-1] == num_experts:
                        top_w, top_idx = probs.float().topk(top_k, dim=-1)
                        chunk_indices[layer_idx].append(top_idx.cpu().to(torch.int8))
                        chunk_weights[layer_idx].append(top_w.cpu().to(torch.float32))
                    elif routing_map.dim() == 2 and routing_map.shape[-1] == top_k:
                        idx = routing_map.long().reshape(-1, top_k).cpu().to(torch.int8)
                        w = probs.reshape(-1, top_k).cpu().to(torch.float32)
                        chunk_indices[layer_idx].append(idx)
                        chunk_weights[layer_idx].append(w)
            elif isinstance(outp, torch.Tensor) and outp.dim() == 2 and outp.shape[-1] == num_experts:
                probs_sm = torch.softmax(outp.float(), dim=-1)
                top_w, top_idx = probs_sm.topk(top_k, dim=-1)
                chunk_indices[layer_idx].append(top_idx.cpu().to(torch.int8))
                chunk_weights[layer_idx].append(top_w.cpu().to(torch.float32))
                if capture_full_probs:
                    chunk_full_probs[layer_idx].append(probs_sm.cpu().to(torch.float16))
        return hook

    hooks = []
    mc = model.module if hasattr(model, "module") else model
    for i, layer in enumerate(mc.decoder.layers):
        if hasattr(layer, "mlp") and hasattr(layer.mlp, "router"):
            hooks.append(layer.mlp.router.register_forward_hook(make_hook(i)))

    contig_coords: list[tuple[int, int]] = []
    try:
        with torch.no_grad():
            for chunk in chunks:
                input_ids = torch.tensor(
                    chunk["token_ids"], dtype=torch.long, device=device
                ).unsqueeze(0)
                if input_ids.shape[1] < seq_length:
                    pad = torch.zeros(
                        1, seq_length - input_ids.shape[1], dtype=torch.long, device=device
                    )
                    input_ids = torch.cat([input_ids, pad], dim=1)
                seq_len = input_ids.shape[1]
                batch = {
                    "tokens": input_ids,
                    "position_ids": torch.arange(seq_len, dtype=torch.long, device=device).unsqueeze(0),
                    "labels": input_ids.clone(),
                    "loss_mask": torch.ones(1, seq_len, dtype=torch.float32, device=device),
                    "attention_mask": torch.ones(1, seq_len, dtype=torch.long, device=device),
                }
                _ = model.validation_step(batch, 0)
                contig_coords.extend(chunk["coords"])
    finally:
        for h in hooks:
            h.remove()

    # Keep only central tokens
    indices_out = np.zeros((num_layers, len(contig_coords), top_k), dtype=np.int8)
    weights_out = np.zeros((num_layers, len(contig_coords), top_k), dtype=np.float32)
    full_probs_out = (
        np.zeros((num_layers, len(contig_coords), num_experts), dtype=np.float16)
        if capture_full_probs else None
    )
    for layer_idx in range(num_layers):
        if not chunk_indices[layer_idx]:
            continue
        layer_idx_all = torch.cat(chunk_indices[layer_idx], dim=0)
        layer_w_all = torch.cat(chunk_weights[layer_idx], dim=0)
        layer_fp_all = (
            torch.cat(chunk_full_probs[layer_idx], dim=0)
            if capture_full_probs and chunk_full_probs[layer_idx] else None
        )
        central_idx_parts = []
        central_w_parts = []
        central_fp_parts = []
        pos = 0
        for chunk in chunks:
            c_start, c_end = chunk["central_range"]
            chunk_len = max(len(chunk["token_ids"]), seq_length)
            central_idx_parts.append(layer_idx_all[pos + c_start : pos + c_end])
            central_w_parts.append(layer_w_all[pos + c_start : pos + c_end])
            if layer_fp_all is not None:
                central_fp_parts.append(layer_fp_all[pos + c_start : pos + c_end])
            pos += chunk_len
        if central_idx_parts:
            cat_idx = torch.cat(central_idx_parts, dim=0).numpy()
            cat_w = torch.cat(central_w_parts, dim=0).numpy()
            n = min(len(contig_coords), cat_idx.shape[0])
            indices_out[layer_idx, :n] = cat_idx[:n]
            weights_out[layer_idx, :n] = cat_w[:n]
            if central_fp_parts and full_probs_out is not None:
                cat_fp = torch.cat(central_fp_parts, dim=0).numpy()
                full_probs_out[layer_idx, :n] = cat_fp[:n]

    return contig_coords, indices_out, weights_out, full_probs_out


def _g_test(observed: np.ndarray, expected: np.ndarray) -> float:
    """Likelihood-ratio (G) statistic. Returns G = 2 * sum(O * log(O/E))."""
    mask = (observed > 0) & (expected > 0)
    if not mask.any():
        return 0.0
    return 2.0 * float(np.sum(observed[mask] * np.log(observed[mask] / expected[mask])))


def _js_divergence(p: np.ndarray, q: np.ndarray) -> float:
    """Jensen-Shannon divergence in bits. p, q are probability vectors."""
    p = np.asarray(p, dtype=np.float64)
    q = np.asarray(q, dtype=np.float64)
    p = p / (p.sum() + 1e-12)
    q = q / (q.sum() + 1e-12)
    m = 0.5 * (p + q)

    def _kl(a, b):
        mask = (a > 0) & (b > 0)
        return float(np.sum(a[mask] * (np.log2(a[mask]) - np.log2(b[mask]))))

    return 0.5 * _kl(p, m) + 0.5 * _kl(q, m)


def _bh_fdr(pvals: np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg FDR adjustment."""
    p = np.asarray(pvals, dtype=np.float64)
    n = len(p)
    if n == 0:
        return p
    order = np.argsort(p)
    ranks = np.arange(1, n + 1)
    adj = np.empty(n, dtype=np.float64)
    adj[order] = np.minimum.accumulate((p[order] * n / ranks)[::-1])[::-1]
    return np.clip(adj, 0.0, 1.0)


def compute_enrichment_stats(
    hard_counts: np.ndarray,  # (num_layers, num_classes, num_experts)
    soft_weights: np.ndarray,  # (num_layers, num_classes, num_experts)
    class_token_counts: np.ndarray,  # (num_classes,)
    num_layers: int,
    num_classes: int,
    num_experts: int,
) -> dict:
    """
    Compute per-(layer, class, expert) enrichment, G-test p-values with
    BH-FDR correction, and per-(layer, class) Jensen-Shannon divergence.
    """
    try:
        from scipy.stats import chi2
    except ImportError:
        chi2 = None

    total_tokens = float(class_token_counts.sum())
    p_class = class_token_counts / max(total_tokens, 1.0)

    # --- Hard (top-k indicator) analysis ---
    # Marginal P(e) over all kept tokens across classes
    layer_marginal = hard_counts.sum(axis=1)  # (layers, experts)
    # Hard sums to k * N because of top-k. Normalize by per-layer total.
    layer_total = layer_marginal.sum(axis=1, keepdims=True).clip(min=1)
    p_e_marginal = layer_marginal / layer_total  # (layers, experts)

    # Conditional P(e | c)
    class_layer_total = hard_counts.sum(axis=2, keepdims=True).clip(min=1)
    p_e_given_c = hard_counts / class_layer_total  # (layers, classes, experts)

    # log2 enrichment
    denom = p_e_marginal[:, None, :] + 1e-12
    log2_enrichment = np.log2((p_e_given_c + 1e-12) / denom)

    # G-test per (layer, class) 1xE contingency vs expected = marginal * N_c
    pvals = np.ones((num_layers, num_classes), dtype=np.float64)
    gstats = np.zeros((num_layers, num_classes), dtype=np.float64)
    js = np.zeros((num_layers, num_classes), dtype=np.float64)
    for l in range(num_layers):
        for c in range(num_classes):
            obs = hard_counts[l, c].astype(np.float64)
            n_c = obs.sum()
            if n_c < 1:
                continue
            exp = p_e_marginal[l] * n_c
            g = _g_test(obs, exp)
            gstats[l, c] = g
            if chi2 is not None and g > 0:
                pvals[l, c] = float(chi2.sf(g, df=num_experts - 1))
            else:
                pvals[l, c] = float("nan")
            js[l, c] = _js_divergence(p_e_given_c[l, c], p_e_marginal[l])

    # FDR across all (layer, class) tests
    flat_p = pvals.ravel()
    valid = ~np.isnan(flat_p)
    padj = np.full_like(flat_p, np.nan)
    if valid.any():
        padj[valid] = _bh_fdr(flat_p[valid])
    padj = padj.reshape(pvals.shape)

    # --- Soft (gate weight) analysis: analogous but using soft_weights ---
    s_layer_marg = soft_weights.sum(axis=1)  # (layers, experts)
    s_layer_total = s_layer_marg.sum(axis=1, keepdims=True).clip(min=1e-12)
    s_p_e_marg = s_layer_marg / s_layer_total
    s_class_total = soft_weights.sum(axis=2, keepdims=True).clip(min=1e-12)
    s_p_e_given_c = soft_weights / s_class_total
    s_log2_enrichment = np.log2((s_p_e_given_c + 1e-12) / (s_p_e_marg[:, None, :] + 1e-12))

    return {
        "p_e_marginal": p_e_marginal,  # (layers, experts)
        "p_e_given_c": p_e_given_c,  # (layers, classes, experts)
        "log2_enrichment": log2_enrichment,  # (layers, classes, experts)
        "g_statistic": gstats,  # (layers, classes)
        "p_value": pvals,
        "p_value_adj": padj,
        "js_divergence": js,  # (layers, classes)
        "p_class": p_class,  # (classes,)
        "class_token_counts": class_token_counts,
        # Soft variants
        "soft_p_e_marginal": s_p_e_marg,
        "soft_p_e_given_c": s_p_e_given_c,
        "soft_log2_enrichment": s_log2_enrichment,
    }


def run_annotation_analysis(
    model,
    tokenizer,
    genome_dir: str,
    device,
    seq_length: int = 1024,
    purity_threshold: float = 0.8,
    save_full_probs: bool = False,
) -> dict:
    """
    Phase B2: annotation-first expert routing analysis on reference genomes.

    Returns per-genome dict with:
      - hard_counts: (layers, classes, experts) int64
      - soft_weights: (layers, classes, experts) float64
      - class_token_counts: (classes,) int64
      - stats: dict from compute_enrichment_stats
      - per_token_labels, per_token_coords (for optional NPZ dump)
    """
    num_experts = model.config.num_moe_experts
    num_layers = model.config.num_layers
    top_k = model.config.moe_router_topk
    num_classes = len(CLASS_NAMES)

    fasta_dir = os.path.join(genome_dir, "fasta")
    annot_dir = os.path.join(genome_dir, "annotations")
    fasta_files = sorted(Path(fasta_dir).glob("*.fna")) + sorted(Path(fasta_dir).glob("*.fasta"))
    if not fasta_files:
        logging.error("No FASTA files found in %s", fasta_dir)
        return {}

    results: dict = {}

    for fasta_path in fasta_files:
        genome_name = fasta_path.stem
        annot_path = os.path.join(annot_dir, f"{genome_name}.tsv")
        if not os.path.exists(annot_path):
            logging.warning("No annotation TSV for %s; skipping", genome_name)
            continue

        logging.info("Processing genome: %s", genome_name)
        contigs = load_fasta(str(fasta_path))
        annotations = load_annotations_tsv(annot_path)

        hard_counts = np.zeros((num_layers, num_classes, num_experts), dtype=np.int64)
        soft_weights = np.zeros((num_layers, num_classes, num_experts), dtype=np.float64)
        class_token_counts = np.zeros(num_classes, dtype=np.int64)

        # Optional per-token dump (all contigs concatenated)
        per_token_labels_all: list[np.ndarray] = []
        per_token_purity_all: list[np.ndarray] = []
        per_token_contig_all: list[np.ndarray] = []
        per_token_bp_all: list[np.ndarray] = []
        per_token_idx_all = [[] for _ in range(num_layers)]
        per_token_w_all = [[] for _ in range(num_layers)]
        per_token_fp_all = [[] for _ in range(num_layers)]
        contig_name_list: list[str] = []

        kept_total = 0
        boundary_total = 0

        for ci, (contig_name, sequence) in enumerate(contigs.items()):
            if len(sequence) < 100:
                continue
            contig_name_list.append(contig_name)

            contig_annots = annotations.get(contig_name, [])
            bp_class = build_bp_class_array(len(sequence), contig_annots)

            token_coords, indices, weights, full_probs = _collect_genome_routing(
                model, tokenizer, sequence, device,
                seq_length=seq_length,
                num_layers=num_layers,
                num_experts=num_experts,
                top_k=top_k,
                capture_full_probs=save_full_probs,
            )
            if not token_coords:
                continue

            labels, purity = assign_token_classes(token_coords, bp_class, purity_threshold)
            kept_mask = labels != BOUNDARY_ID
            kept = int(kept_mask.sum())
            boundary = int((~kept_mask).sum())
            kept_total += kept
            boundary_total += boundary

            if kept == 0:
                continue

            kept_labels = labels[kept_mask]
            kept_indices = indices[:, kept_mask, :]  # (layers, kept, top_k)
            kept_weights = weights[:, kept_mask, :]

            for c in range(num_classes):
                cmask = kept_labels == c
                if not cmask.any():
                    continue
                n_c = int(cmask.sum())
                class_token_counts[c] += n_c

                # Hard top-k indicator: count each (expert, class) occurrence
                c_idx = kept_indices[:, cmask, :]  # (layers, n_c, top_k)
                for e in range(num_experts):
                    hard_counts[:, c, e] += (c_idx == e).sum(axis=(1, 2))

                # Soft gate weights: sum top-k weight per expert
                c_w = kept_weights[:, cmask, :]  # (layers, n_c, top_k)
                for e in range(num_experts):
                    mask_e = (c_idx == e)
                    soft_weights[:, c, e] += (c_w * mask_e).sum(axis=(1, 2))

            # Store per-token outputs for optional NPZ dump (central tokens only)
            coords_arr = np.array(token_coords, dtype=np.int32)
            per_token_labels_all.append(labels)
            per_token_purity_all.append(purity)
            per_token_bp_all.append(coords_arr)
            per_token_contig_all.append(np.full(len(token_coords), ci, dtype=np.int32))
            for l in range(num_layers):
                per_token_idx_all[l].append(indices[l])
                per_token_w_all[l].append(weights[l])
                if full_probs is not None:
                    per_token_fp_all[l].append(full_probs[l])

        if kept_total == 0:
            logging.warning("No kept tokens for %s", genome_name)
            continue

        stats = compute_enrichment_stats(
            hard_counts, soft_weights, class_token_counts,
            num_layers, num_classes, num_experts,
        )

        # Concatenate per-token arrays for optional dump
        per_token_labels_cat = np.concatenate(per_token_labels_all)
        per_token_purity_cat = np.concatenate(per_token_purity_all)
        per_token_bp_cat = np.concatenate(per_token_bp_all, axis=0)
        per_token_contig_cat = np.concatenate(per_token_contig_all)
        per_token_indices_cat = np.stack(
            [np.concatenate(per_token_idx_all[l], axis=0) for l in range(num_layers)]
        )
        per_token_weights_cat = np.stack(
            [np.concatenate(per_token_w_all[l], axis=0) for l in range(num_layers)]
        )
        per_token_full_probs_cat = None
        if per_token_fp_all[0]:
            per_token_full_probs_cat = np.stack(
                [np.concatenate(per_token_fp_all[l], axis=0) for l in range(num_layers)]
            )

        results[genome_name] = {
            "hard_counts": hard_counts,
            "soft_weights": soft_weights,
            "class_token_counts": class_token_counts,
            "stats": stats,
            "kept_tokens": kept_total,
            "boundary_tokens": boundary_total,
            "per_token_labels": per_token_labels_cat,
            "per_token_purity": per_token_purity_cat,
            "per_token_bp": per_token_bp_cat,
            "per_token_contig": per_token_contig_cat,
            "per_token_indices": per_token_indices_cat,
            "per_token_weights": per_token_weights_cat,
            "per_token_full_probs": per_token_full_probs_cat,
            "contig_names": contig_name_list,
        }

        # Per-class token breakdown in log
        class_breakdown = ", ".join(
            f"{CLASS_NAMES[c]}={int(class_token_counts[c])}" for c in range(num_classes)
        )
        logging.info(
            "  %s: kept %d (boundary %d). Class counts: %s",
            genome_name, kept_total, boundary_total, class_breakdown,
        )

    return results


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main():
    init_distributed()
    init_parallel_state()

    parser = argparse.ArgumentParser(description="Expert specialization analysis")
    parser.add_argument(
        "--mode", type=str, required=True,
        choices=["unsupervised", "annotation"],
    )
    parser.add_argument("--checkpoint", type=str, required=True)
    parser.add_argument("--config", type=str, required=True)
    parser.add_argument("--tokenizer", type=str, default="DOEJGI/GenomeOcean-4B")
    parser.add_argument("--data-path", type=str, default=None, help="Megatron data path (unsupervised mode)")
    parser.add_argument("--genome-dir", type=str, default=None, help="Reference genome FASTA directory (annotation mode)")
    parser.add_argument("--seq-length", type=int, default=1024)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--num-batches", type=int, default=200)
    parser.add_argument(
        "--purity-threshold", type=float, default=0.8,
        help="Min fraction of bp in majority class for a token to be kept (annotation mode)",
    )
    parser.add_argument(
        "--save-per-token", action="store_true",
        help="Save per-token routing NPZ in annotation mode (can be large)",
    )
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

    elif args.mode == "annotation":
        if args.genome_dir is None:
            parser.error("--genome-dir required for annotation mode")

        logging.info("Running annotation-first expert analysis on reference genomes...")
        genome_results = run_annotation_analysis(
            model, tokenizer, args.genome_dir, device,
            seq_length=args.seq_length,
            purity_threshold=args.purity_threshold,
            save_full_probs=args.save_per_token,
        )

        if not genome_results:
            logging.error("No genome results collected")
            return

        num_classes = len(CLASS_NAMES)
        summary = {
            "model_label": args.model_label,
            "checkpoint": args.checkpoint,
            "purity_threshold": args.purity_threshold,
            "seq_length": args.seq_length,
            "num_layers": num_layers,
            "num_experts": num_experts,
            "top_k": top_k,
            "class_names": CLASS_NAMES,
            "genomes": {},
        }

        for genome_name, gdata in genome_results.items():
            stats = gdata["stats"]
            hard_counts = gdata["hard_counts"]
            class_counts = gdata["class_token_counts"]

            # Per (layer, class, expert) enrichment TSV
            enrich_path = os.path.join(
                args.output_dir, f"{genome_name}_enrichment.tsv"
            )
            with open(enrich_path, "w") as f:
                f.write(
                    "layer\tclass\texpert\tcount\tp_e_given_c\tp_e_marginal\t"
                    "log2_enrichment\tsoft_p_e_given_c\tsoft_log2_enrichment\t"
                    "g_statistic\tp_value\tp_value_adj\n"
                )
                for l in range(num_layers):
                    for c in range(num_classes):
                        if class_counts[c] == 0:
                            continue
                        for e in range(num_experts):
                            f.write(
                                f"{l}\t{CLASS_NAMES[c]}\t{e}\t"
                                f"{int(hard_counts[l, c, e])}\t"
                                f"{stats['p_e_given_c'][l, c, e]:.6f}\t"
                                f"{stats['p_e_marginal'][l, e]:.6f}\t"
                                f"{stats['log2_enrichment'][l, c, e]:.6f}\t"
                                f"{stats['soft_p_e_given_c'][l, c, e]:.6f}\t"
                                f"{stats['soft_log2_enrichment'][l, c, e]:.6f}\t"
                                f"{stats['g_statistic'][l, c]:.4f}\t"
                                f"{stats['p_value'][l, c]:.6e}\t"
                                f"{stats['p_value_adj'][l, c]:.6e}\n"
                            )
            logging.info("Saved %s", enrich_path)

            # Per (layer, class) JS divergence TSV
            js_path = os.path.join(args.output_dir, f"{genome_name}_js_divergence.tsv")
            with open(js_path, "w") as f:
                f.write("layer\tclass\tclass_count\tjs_divergence\tg_statistic\tp_value_adj\n")
                for l in range(num_layers):
                    for c in range(num_classes):
                        if class_counts[c] == 0:
                            continue
                        f.write(
                            f"{l}\t{CLASS_NAMES[c]}\t{int(class_counts[c])}\t"
                            f"{stats['js_divergence'][l, c]:.6f}\t"
                            f"{stats['g_statistic'][l, c]:.4f}\t"
                            f"{stats['p_value_adj'][l, c]:.6e}\n"
                        )
            logging.info("Saved %s", js_path)

            # Per-genome summary block
            summary["genomes"][genome_name] = {
                "kept_tokens": int(gdata["kept_tokens"]),
                "boundary_tokens": int(gdata["boundary_tokens"]),
                "num_contigs": len(gdata["contig_names"]),
                "class_token_counts": {
                    CLASS_NAMES[c]: int(class_counts[c]) for c in range(num_classes)
                },
                "mean_js_divergence_per_layer": [
                    float(np.nanmean(stats["js_divergence"][l, class_counts > 0]))
                    if (class_counts > 0).any() else 0.0
                    for l in range(num_layers)
                ],
                "num_sig_layer_class_pairs_fdr05": int(
                    (stats["p_value_adj"] < 0.05).sum()
                ),
            }

            # Optional per-token NPZ
            if args.save_per_token:
                npz_path = os.path.join(args.output_dir, f"{genome_name}_per_token.npz")
                save_dict = dict(
                    labels=gdata["per_token_labels"],
                    purity=gdata["per_token_purity"],
                    bp_coords=gdata["per_token_bp"],
                    contig_ids=gdata["per_token_contig"],
                    contig_names=np.array(gdata["contig_names"]),
                    expert_indices=gdata["per_token_indices"],
                    expert_weights=gdata["per_token_weights"],
                    class_names=np.array(CLASS_NAMES),
                )
                if gdata["per_token_full_probs"] is not None:
                    save_dict["full_probs"] = gdata["per_token_full_probs"]
                np.savez_compressed(npz_path, **save_dict)
                logging.info("Saved %s", npz_path)

        summary_path = os.path.join(args.output_dir, "annotation_summary.json")
        with open(summary_path, "w") as f:
            json.dump(summary, f, indent=2)
        logging.info("Saved summary to %s", summary_path)

        # Print summary
        print("\n" + "=" * 70)
        print("Expert Specialization — Annotation-First Analysis (RQ2)")
        print("=" * 70)
        print(f"Genomes: {len(genome_results)}  |  Purity threshold: {args.purity_threshold}  |  Classes: {', '.join(CLASS_NAMES)}")
        for genome_name, gdata in genome_results.items():
            stats = gdata["stats"]
            class_counts = gdata["class_token_counts"]
            n_sig = int((stats["p_value_adj"] < 0.05).sum())
            mean_js = float(np.nanmean(stats["js_divergence"][:, class_counts > 0])) if (class_counts > 0).any() else 0.0
            print(f"\n  {genome_name}: kept {gdata['kept_tokens']} tokens "
                  f"(boundary {gdata['boundary_tokens']})")
            breakdown = "  ".join(
                f"{CLASS_NAMES[c]}={int(class_counts[c])}" for c in range(num_classes)
            )
            print(f"    Class counts: {breakdown}")
            print(f"    Mean JS divergence (layer x class): {mean_js:.4f}")
            print(f"    Significant (layer, class) pairs at FDR<0.05: {n_sig}/{num_layers * (class_counts > 0).sum()}")
        print("=" * 70)

    logging.info("Done.")


if __name__ == "__main__":
    main()
