#!/usr/bin/env python3
"""
Extract per-gene routing fingerprints from MoE model on reference genomes.

For each annotated gene/feature in the GFF3 files, computes a 96-dim routing
fingerprint: the mean router softmax probability vector (8 experts) at each of
12 layers, concatenated. These fingerprints are used for unsupervised clustering
to discover whether MoE routing reflects biological function.

Pipeline:
  1. Load MoE model, hook all 12 router layers to capture full softmax
  2. For each genome: tokenize, sliding-window forward pass, collect per-token
     routing probabilities with genomic coordinates
  3. Parse raw GFF3 to get per-gene metadata (product, gene name, feature type)
  4. Aggregate: mean routing fingerprint over all tokens within each gene
  5. Save fingerprints (N_genes x 96) + metadata JSON

Output:
  <output_dir>/routing_fingerprints.npz  — fingerprints array
  <output_dir>/routing_metadata.json     — per-gene metadata

Reuses token-coordinate mapping and chunking from eval_expert_specialization.py.
"""

import argparse
import json
import logging
import os
import sys
from pathlib import Path

import numpy as np
import torch

_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "phase0"))
from lib.atomic_io import atomic_savez_compressed, atomic_write_json  # noqa: E402
from lib.moe_feature_views import (  # noqa: E402
    F9_WINDOW_BP,
    POOLING_F1_NPZ_KEYS,
    POOLING_MODES_NON_MEAN,
    f1_from_token_block,
    views_from_token_block,
)

POOLING_SAVE_KEYS = POOLING_MODES_NON_MEAN

from eval_expert_specialization import (
    build_token_coordinate_map,
    chunk_genome,
    init_distributed,
    init_parallel_state,
    load_fasta,
    load_moe_model,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


# ---------------------------------------------------------------------------
# GFF3 parsing — extract rich per-gene metadata
# ---------------------------------------------------------------------------

# Feature types to extract from GFF3
FEATURE_TYPES = {"CDS", "rRNA", "tRNA", "ncRNA", "tmRNA"}


def parse_gff3_attributes(attr_str: str) -> dict[str, str]:
    """Parse GFF3 column 9 attributes into a dict."""
    attrs = {}
    for field in attr_str.split(";"):
        field = field.strip()
        if "=" in field:
            key, val = field.split("=", 1)
            attrs[key] = val
    return attrs


def parse_gff3_genes(gff_path: str) -> list[dict]:
    """
    Parse GFF3 and extract annotated features with rich metadata.

    Returns list of dicts with keys:
        contig, start, end, strand, feature_type, gene, product, locus_tag
    Coordinates are 0-based half-open (converted from GFF3 1-based inclusive).
    """
    genes = []
    seen = set()

    with open(gff_path) as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            parts = line.strip().split("\t")
            if len(parts) < 9:
                continue

            feature_type = parts[2]
            if feature_type not in FEATURE_TYPES:
                continue

            contig = parts[0]
            start = int(parts[3]) - 1  # 0-based
            end = int(parts[4])  # half-open
            strand = parts[6]

            attrs = parse_gff3_attributes(parts[8])
            gene = attrs.get("gene", "")
            product = attrs.get("product", "")
            locus_tag = attrs.get("locus_tag", "")

            # Deduplicate by (contig, start, end, feature_type)
            key = (contig, start, end, feature_type)
            if key in seen:
                continue
            seen.add(key)

            genes.append({
                "contig": contig,
                "start": start,
                "end": end,
                "strand": strand,
                "feature_type": feature_type,
                "gene": gene,
                "product": product,
                "locus_tag": locus_tag,
            })

    genes.sort(key=lambda g: (g["contig"], g["start"]))
    return genes


def load_subset_rows(subset_tsv: str) -> tuple[set[str], list[dict]]:
    """Load smoke-subset entities from `07_select_smoke_subset.py` output."""
    import csv

    genome_ids: set[str] = set()
    rows: list[dict] = []
    with open(subset_tsv) as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            genome_ids.add(row["genome_id"])
            rows.append(row)
    return genome_ids, rows


def _feature_type_match(subset_ft: str, gene_ft: str) -> bool:
    a = subset_ft.upper()
    b = gene_ft.upper()
    if a == "CDS":
        return b == "CDS"
    return a == b


def _intervals_overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    """Overlap test on 1-based inclusive coordinates."""
    return a_start <= b_end and b_start <= a_end


def filter_genes_to_subset(
    genes: list[dict], genome_id: str, subset_rows: list[dict],
) -> list[dict]:
    """Keep genes overlapping any subset entity on this genome.

    CDS metadata uses merged exon spans; eval parses individual GFF rows.
    Overlap matching keeps multi-exon genes in the smoke subset.
    """
    genome_rows = [r for r in subset_rows if r["genome_id"] == genome_id]
    if not genome_rows:
        return []

    kept = []
    for g in genes:
        g_start_1 = g["start"] + 1
        g_end_1 = g["end"]
        for row in genome_rows:
            if row["contig_id"] != g["contig"] or row["strand"] != g["strand"]:
                continue
            if not _feature_type_match(row.get("gff_feature_type", "CDS"),
                                       g["feature_type"]):
                continue
            if _intervals_overlap(
                g_start_1, g_end_1, int(row["start"]), int(row["end"]),
            ):
                kept.append(g)
                break
    return kept


# ---------------------------------------------------------------------------
# Routing extraction
# ---------------------------------------------------------------------------


def extract_contig_routing(
    model, sequence: str, tokenizer, device, seq_length: int,
    num_layers: int, num_experts: int, top_k: int,
) -> tuple[list[tuple[int, int]], np.ndarray]:
    """
    Run a contig through the model and capture full router softmax at all layers.

    Returns:
        token_coords: list of (bp_start, bp_end) per token
        full_probs: (num_layers, num_tokens, num_experts) float32
    """
    coords, token_ids = build_token_coordinate_map(sequence, tokenizer)
    chunks = chunk_genome(sequence, tokenizer, window=seq_length, stride=seq_length // 2)
    if not chunks:
        return [], np.zeros((num_layers, 0, num_experts), dtype=np.float32)

    chunk_probs = [[] for _ in range(num_layers)]

    def make_hook(layer_idx):
        def hook(module, inp, outp):
            # Try to get full softmax from router output
            if isinstance(outp, tuple) and len(outp) >= 2:
                probs = outp[0]
                if isinstance(probs, torch.Tensor) and probs.dim() == 2 and probs.shape[-1] == num_experts:
                    chunk_probs[layer_idx].append(probs.float().cpu())
                    return
                # If probs is top-k only, compute full softmax from gating
                if hasattr(module, "gating"):
                    hidden = inp[0] if isinstance(inp, tuple) else inp
                    if isinstance(hidden, torch.Tensor):
                        logits = module.gating(hidden.reshape(-1, hidden.shape[-1]))
                        chunk_probs[layer_idx].append(
                            torch.softmax(logits.float(), dim=-1).cpu()
                        )
                        return
                # Fallback: reconstruct from top-k probs + indices
                probs_tk, routing_map = outp[0], outp[1]
                if isinstance(routing_map, torch.Tensor):
                    n_tokens = probs_tk.reshape(-1, top_k).shape[0]
                    full = torch.zeros(n_tokens, num_experts)
                    if routing_map.dtype in (torch.long, torch.int32, torch.int64):
                        idx = routing_map.reshape(-1, top_k)
                        w = probs_tk.reshape(-1, top_k).float()
                    elif routing_map.dim() == 2 and routing_map.shape[-1] == top_k:
                        idx = routing_map.long().reshape(-1, top_k)
                        w = probs_tk.reshape(-1, top_k).float()
                    else:
                        return
                    full.scatter_(1, idx.cpu(), w.cpu())
                    chunk_probs[layer_idx].append(full)
            elif isinstance(outp, torch.Tensor) and outp.dim() == 2 and outp.shape[-1] == num_experts:
                chunk_probs[layer_idx].append(
                    torch.softmax(outp.float(), dim=-1).cpu()
                )
        return hook

    # Install hooks
    mc = model.module if hasattr(model, "module") else model
    hooks = []
    for i, layer in enumerate(mc.decoder.layers):
        if hasattr(layer, "mlp") and hasattr(layer.mlp, "router"):
            hooks.append(layer.mlp.router.register_forward_hook(make_hook(i)))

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

    # Extract central tokens only
    n_central = len(contig_coords)
    full_probs_out = np.zeros((num_layers, n_central, num_experts), dtype=np.float32)

    for layer_idx in range(num_layers):
        if not chunk_probs[layer_idx]:
            continue
        all_probs = torch.cat(chunk_probs[layer_idx], dim=0)
        # Extract central tokens from each chunk
        parts = []
        pos = 0
        for chunk in chunks:
            c_start, c_end = chunk["central_range"]
            chunk_len = max(len(chunk["token_ids"]), seq_length)
            parts.append(all_probs[pos + c_start : pos + c_end])
            pos += chunk_len
        if parts:
            central = torch.cat(parts, dim=0).numpy()
            n = min(n_central, central.shape[0])
            full_probs_out[layer_idx, :n] = central[:n]

    return contig_coords, full_probs_out


def _aggregate_gene_views_from_probs(
    token_probs: np.ndarray,
    num_layers: int,
    num_experts: int,
    *,
    tok_starts: np.ndarray | None = None,
    tok_ends: np.ndarray | None = None,
    gene_start: int | None = None,
    gene_end: int | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, dict[str, np.ndarray]]:
    """F1/F3/F4/F5 for one gene token block (layers, n_tokens, experts)."""
    f1, f3, f4, f5 = views_from_token_block(token_probs, num_layers, num_experts)
    extras = {
        npz_key: f1_from_token_block(
            token_probs, num_layers, num_experts, pooling=mode,
            tok_starts=tok_starts, tok_ends=tok_ends,
            gene_start=gene_start, gene_end=gene_end,
        )
        for mode, npz_key in zip(POOLING_SAVE_KEYS, POOLING_F1_NPZ_KEYS)
    }
    return f1, f3, f4, f5, extras


def _centered_window_token_indices(
    tok_starts: np.ndarray,
    tok_ends: np.ndarray,
    gene_start: int,
    gene_end: int,
    window_bp: int,
    fallback_candidates: np.ndarray,
) -> np.ndarray:
    """Token indices overlapping centered bp window inside a gene."""
    gene_center = (gene_start + gene_end) / 2.0
    half = window_bp / 2.0
    w_start = max(gene_start, int(np.floor(gene_center - half)))
    w_end = min(gene_end, int(np.ceil(gene_center + half)))
    sel = np.where((tok_starts < w_end) & (tok_ends > w_start))[0]
    if len(sel) == 0:
        return fallback_candidates
    return sel


def aggregate_gene_fingerprints(
    token_coords: list[tuple[int, int]],
    full_probs: np.ndarray,
    genes: list[dict],
    contig_name: str,
    min_tokens: int = 3,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, dict[int, np.ndarray], list[dict]]:
    """
    Aggregate per-token routing probabilities into per-gene MoE feature views.

    Returns F1, F3, F4, F5, F9 window arrays and kept gene metadata.
    """
    num_layers, num_tokens, num_experts = full_probs.shape
    fp_dim = num_layers * num_experts

    if not token_coords:
        empty = np.zeros((0, fp_dim), dtype=np.float32)
        f9 = {bp: np.zeros((0, fp_dim), dtype=np.float32) for bp in F9_WINDOW_BP}
        empty_pool = {k: np.zeros((0, fp_dim), dtype=np.float32) for k in POOLING_F1_NPZ_KEYS}
        return empty, empty, empty, np.zeros((0, 716), dtype=np.float32), f9, empty_pool, []

    tok_starts = np.array([c[0] for c in token_coords])
    tok_ends = np.array([c[1] for c in token_coords])

    f1_list: list[np.ndarray] = []
    f3_list: list[np.ndarray] = []
    f4_list: list[np.ndarray] = []
    f5_list: list[np.ndarray] = []
    pooling_lists: dict[str, list[np.ndarray]] = {k: [] for k in POOLING_F1_NPZ_KEYS}
    f9_lists: dict[int, list[np.ndarray]] = {bp: [] for bp in F9_WINDOW_BP}
    kept_genes: list[dict] = []

    contig_genes = [g for g in genes if g["contig"] == contig_name]

    for gene in contig_genes:
        g_start, g_end = gene["start"], gene["end"]
        candidates = np.where((tok_starts < g_end) & (tok_ends > g_start))[0]
        if len(candidates) < min_tokens:
            continue

        token_probs = full_probs[:, candidates, :]
        f1, f3, f4, f5, extras = _aggregate_gene_views_from_probs(
            token_probs, num_layers, num_experts,
            tok_starts=tok_starts[candidates],
            tok_ends=tok_ends[candidates],
            gene_start=g_start,
            gene_end=g_end,
        )
        f1_list.append(f1)
        f3_list.append(f3)
        f4_list.append(f4)
        f5_list.append(f5)
        for key, vec in extras.items():
            pooling_lists[key].append(vec)
        for bp in F9_WINDOW_BP:
            w_candidates = _centered_window_token_indices(
                tok_starts, tok_ends, g_start, g_end, bp, candidates,
            )
            w_probs = full_probs[:, w_candidates, :]
            f9_lists[bp].append(f1_from_token_block(w_probs, num_layers, num_experts))
        kept_genes.append({**gene, "num_tokens": int(len(candidates))})

    if f1_list:
        f9_out = {bp: np.stack(v).astype(np.float32) for bp, v in f9_lists.items()}
        pooling_out = {
            k: np.stack(v).astype(np.float32) for k, v in pooling_lists.items() if v
        }
        return (
            np.stack(f1_list).astype(np.float32),
            np.stack(f3_list).astype(np.float32),
            np.stack(f4_list).astype(np.float32),
            np.stack(f5_list).astype(np.float32),
            f9_out,
            pooling_out,
            kept_genes,
        )
    empty_f9 = {bp: np.zeros((0, fp_dim), dtype=np.float32) for bp in F9_WINDOW_BP}
    empty_pool = {k: np.zeros((0, fp_dim), dtype=np.float32) for k in POOLING_F1_NPZ_KEYS}
    return (
        np.zeros((0, fp_dim), dtype=np.float32),
        np.zeros((0, fp_dim), dtype=np.float32),
        np.zeros((0, num_layers * 28), dtype=np.float32),
        np.zeros((0, 716), dtype=np.float32),
        empty_f9,
        empty_pool,
        [],
    )


def reverse_complement(seq: str) -> str:
    """Return the reverse complement of a DNA sequence."""
    comp = str.maketrans("ACGTacgtNn", "TGCAtgcaNn")
    return seq.translate(comp)[::-1]


def aggregate_gene_fingerprints_strand_corrected(
    fwd_token_coords: list[tuple[int, int]],
    fwd_full_probs: np.ndarray,
    rev_token_coords: list[tuple[int, int]],
    rev_full_probs: np.ndarray,
    genes: list[dict],
    contig_name: str,
    contig_length: int,
    min_tokens: int = 3,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, dict[int, np.ndarray], list[dict]]:
    """
    Strand-corrected aggregation: use forward-strand routing for plus-strand
    genes and reverse-complement routing for minus-strand genes.
    """
    num_layers, _, num_experts = fwd_full_probs.shape
    fp_dim = num_layers * num_experts

    contig_genes = [g for g in genes if g["contig"] == contig_name]
    if not contig_genes:
        empty_f5 = np.zeros((0, 716), dtype=np.float32)
        empty = np.zeros((0, fp_dim), dtype=np.float32)
        empty_f9 = {bp: np.zeros((0, fp_dim), dtype=np.float32) for bp in F9_WINDOW_BP}
        empty_pool = {k: np.zeros((0, fp_dim), dtype=np.float32) for k in POOLING_F1_NPZ_KEYS}
        return empty, empty, np.zeros((0, num_layers * 28), dtype=np.float32), empty_f5, empty_f9, empty_pool, []

    fwd_starts = np.array([c[0] for c in fwd_token_coords]) if fwd_token_coords else np.array([])
    fwd_ends = np.array([c[1] for c in fwd_token_coords]) if fwd_token_coords else np.array([])
    rev_starts = np.array([c[0] for c in rev_token_coords]) if rev_token_coords else np.array([])
    rev_ends = np.array([c[1] for c in rev_token_coords]) if rev_token_coords else np.array([])

    f1_list: list[np.ndarray] = []
    f3_list: list[np.ndarray] = []
    f4_list: list[np.ndarray] = []
    f5_list: list[np.ndarray] = []
    pooling_lists: dict[str, list[np.ndarray]] = {k: [] for k in POOLING_F1_NPZ_KEYS}
    f9_lists: dict[int, list[np.ndarray]] = {bp: [] for bp in F9_WINDOW_BP}
    kept_genes: list[dict] = []

    for gene in contig_genes:
        g_start, g_end = gene["start"], gene["end"]
        strand = gene.get("strand", "+")

        if strand == "-" and len(rev_starts) > 0:
            rc_start = contig_length - g_end
            rc_end = contig_length - g_start
            candidates = np.where((rev_starts < rc_end) & (rev_ends > rc_start))[0]
            probs = rev_full_probs
            starts = rev_starts
            ends = rev_ends
            win_start, win_end = rc_start, rc_end
        else:
            candidates = (
                np.where((fwd_starts < g_end) & (fwd_ends > g_start))[0]
                if len(fwd_starts) > 0 else np.array([])
            )
            probs = fwd_full_probs
            starts = fwd_starts
            ends = fwd_ends
            win_start, win_end = g_start, g_end

        if len(candidates) < min_tokens:
            continue

        token_probs = probs[:, candidates, :]
        f1, f3, f4, f5, extras = _aggregate_gene_views_from_probs(
            token_probs, num_layers, num_experts,
            tok_starts=starts[candidates],
            tok_ends=ends[candidates],
            gene_start=win_start,
            gene_end=win_end,
        )
        f1_list.append(f1)
        f3_list.append(f3)
        f4_list.append(f4)
        f5_list.append(f5)
        for key, vec in extras.items():
            pooling_lists[key].append(vec)
        for bp in F9_WINDOW_BP:
            w_candidates = _centered_window_token_indices(
                starts, ends, win_start, win_end, bp, candidates,
            )
            w_probs = probs[:, w_candidates, :]
            f9_lists[bp].append(f1_from_token_block(w_probs, num_layers, num_experts))
        kept_genes.append({**gene, "num_tokens": int(len(candidates))})

    if f1_list:
        f9_out = {bp: np.stack(v).astype(np.float32) for bp, v in f9_lists.items()}
        pooling_out = {
            k: np.stack(v).astype(np.float32) for k, v in pooling_lists.items() if v
        }
        return (
            np.stack(f1_list).astype(np.float32),
            np.stack(f3_list).astype(np.float32),
            np.stack(f4_list).astype(np.float32),
            np.stack(f5_list).astype(np.float32),
            f9_out,
            pooling_out,
            kept_genes,
        )
    empty_f5 = np.zeros((0, 716), dtype=np.float32)
    empty = np.zeros((0, fp_dim), dtype=np.float32)
    empty_f9 = {bp: np.zeros((0, fp_dim), dtype=np.float32) for bp in F9_WINDOW_BP}
    empty_pool = {k: np.zeros((0, fp_dim), dtype=np.float32) for k in POOLING_F1_NPZ_KEYS}
    return empty, empty, np.zeros((0, num_layers * 28), dtype=np.float32), empty_f5, empty_f9, empty_pool, []


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser(
        description="Extract per-gene routing fingerprints from MoE model"
    )
    parser.add_argument("--checkpoint", type=str, required=True)
    parser.add_argument("--config", type=str, required=True)
    parser.add_argument("--tokenizer", type=str, default="DOEJGI/GenomeOcean-4B")
    parser.add_argument("--genomes-dir", type=str, required=True,
                        help="Directory containing FASTA files")
    parser.add_argument("--gff-dir", type=str, required=True,
                        help="Directory containing GFF3 files")
    parser.add_argument("--seq-length", type=int, default=1024)
    parser.add_argument("--min-tokens", type=int, default=3,
                        help="Minimum tokens per gene to include")
    parser.add_argument("--output-dir", type=str, required=True)
    parser.add_argument("--model-name", type=str, default="moe")
    parser.add_argument("--strand-correct", action="store_true",
                        help="Process each contig in both directions; use coding-strand "
                             "routing for each gene (removes strand artifact)")
    parser.add_argument("--rc-only", action="store_true",
                        help="Only extract reverse-complement routing (for minus-strand "
                             "genes). Merge with existing forward results afterwards.")
    parser.add_argument("--subset-tsv", type=str, default="",
                        help="Optional smoke-subset TSV from 07_select_smoke_subset.py; "
                             "only extract fingerprints for listed entities.")
    parser.add_argument("--genome", type=str, default="",
                        help="Comma-separated genome stems to process (for SLURM array "
                             "sharding). Default: all FASTA files in --genomes-dir.")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    genome_filter: set[str] | None = None
    if args.genome.strip():
        genome_filter = {g.strip() for g in args.genome.split(",") if g.strip()}
        logging.info("Genome filter: %s", sorted(genome_filter))

    subset_genomes: set[str] | None = None
    subset_rows: list[dict] | None = None
    if args.subset_tsv:
        subset_genomes, subset_rows = load_subset_rows(args.subset_tsv)
        logging.info(
            "Subset mode: %d genomes, %d entity keys from %s",
            len(subset_genomes), len(subset_rows), args.subset_tsv,
        )

    # Load model
    init_distributed()
    init_parallel_state()
    model, tokenizer = load_moe_model(args)
    device = next(model.parameters()).device

    cfg = model.config if hasattr(model, "config") else model.module.config
    num_layers = cfg.num_layers
    num_experts = cfg.num_moe_experts
    top_k = cfg.moe_router_topk
    fp_dim = num_layers * num_experts

    logging.info(
        "Model loaded: %d layers, %d experts, top-%d, fingerprint dim=%d",
        num_layers, num_experts, top_k, fp_dim,
    )

    # Find genome files
    fasta_files = sorted(Path(args.genomes_dir).glob("*.fna"))
    gff_files = {p.stem: p for p in Path(args.gff_dir).glob("*.gff")}

    logging.info("Found %d FASTA files, %d GFF files", len(fasta_files), len(gff_files))

    all_fingerprints = []
    all_f3 = []
    all_f4 = []
    all_f5 = []
    all_f9 = {bp: [] for bp in F9_WINDOW_BP}
    all_pooling: dict[str, list] = {k: [] for k in POOLING_F1_NPZ_KEYS}
    all_metadata = []

    for fasta_path in fasta_files:
        genome_name = fasta_path.stem
        if genome_filter is not None and genome_name not in genome_filter:
            continue
        if subset_genomes is not None and genome_name not in subset_genomes:
            continue
        gff_path = gff_files.get(genome_name)
        if gff_path is None:
            logging.warning("No GFF for %s, skipping", genome_name)
            continue

        logging.info("=" * 60)
        logging.info("Processing %s", genome_name)

        # Load genome and annotations
        contigs = load_fasta(str(fasta_path))
        genes = parse_gff3_genes(str(gff_path))
        if subset_rows is not None:
            genes = filter_genes_to_subset(genes, genome_name, subset_rows)
        if not genes:
            logging.info("  No subset features for %s, skipping", genome_name)
            continue
        logging.info("  %d contigs, %d annotated features", len(contigs), len(genes))
        contigs_needed = {g["contig"] for g in genes}

        genome_fps = []
        genome_f3 = []
        genome_f4 = []
        genome_f5 = []
        genome_f9 = {bp: [] for bp in F9_WINDOW_BP}
        genome_pooling = {k: [] for k in POOLING_F1_NPZ_KEYS}
        genome_meta = []

        for contig_name, sequence in contigs.items():
            if contigs_needed and contig_name not in contigs_needed:
                continue
            if len(sequence) < 100:
                continue

            logging.info("  Contig %s (%d bp)", contig_name, len(sequence))

            if args.rc_only:
                # Only process reverse complement for minus-strand genes
                rc_seq = reverse_complement(sequence)
                rev_coords, rev_probs = extract_contig_routing(
                    model, rc_seq, tokenizer, device, args.seq_length,
                    num_layers, num_experts, top_k,
                )

                if rev_probs.shape[1] == 0:
                    logging.warning("    No RC tokens extracted, skipping")
                    continue

                logging.info("    RC: %d tokens, routing shape %s", len(rev_coords), rev_probs.shape)

                # Only aggregate minus-strand genes
                minus_genes = [g for g in genes if g.get("strand") == "-"]
                empty_fwd = ([], np.zeros((num_layers, 0, num_experts), dtype=np.float32))
                fps, f3, f4, f5, f9_views, pool_views, kept = aggregate_gene_fingerprints_strand_corrected(
                    empty_fwd[0], empty_fwd[1],
                    rev_coords, rev_probs,
                    minus_genes, contig_name, len(sequence),
                    min_tokens=args.min_tokens,
                )
                del rev_probs
            else:
                # Extract per-token routing probabilities (forward strand)
                token_coords, full_probs = extract_contig_routing(
                    model, sequence, tokenizer, device, args.seq_length,
                    num_layers, num_experts, top_k,
                )

                if full_probs.shape[1] == 0:
                    logging.warning("    No tokens extracted, skipping")
                    continue

                logging.info("    %d tokens, routing shape %s", len(token_coords), full_probs.shape)

                if args.strand_correct:
                    # Also process reverse complement
                    rc_seq = reverse_complement(sequence)
                    rev_coords, rev_probs = extract_contig_routing(
                        model, rc_seq, tokenizer, device, args.seq_length,
                        num_layers, num_experts, top_k,
                    )
                    logging.info("    RC: %d tokens", len(rev_coords))

                    fps, f3, f4, f5, f9_views, pool_views, kept = aggregate_gene_fingerprints_strand_corrected(
                        token_coords, full_probs,
                        rev_coords, rev_probs,
                        genes, contig_name, len(sequence),
                        min_tokens=args.min_tokens,
                    )
                    del rev_probs
                else:
                    fps, f3, f4, f5, f9_views, pool_views, kept = aggregate_gene_fingerprints(
                        token_coords, full_probs, genes, contig_name,
                        min_tokens=args.min_tokens,
                    )

            if len(kept) > 0:
                for g in kept:
                    g["genome"] = genome_name
                genome_fps.append(fps)
                genome_f3.append(f3)
                genome_f4.append(f4)
                genome_f5.append(f5)
                for bp in F9_WINDOW_BP:
                    genome_f9[bp].append(f9_views[bp])
                for key, arr in pool_views.items():
                    genome_pooling[key].append(arr)
                genome_meta.extend(kept)

            logging.info("    %d genes with fingerprints", len(kept))

            # Free memory
            if not args.rc_only:
                del full_probs

        if genome_fps:
            all_fingerprints.append(np.concatenate(genome_fps, axis=0))
            all_f3.append(np.concatenate(genome_f3, axis=0))
            all_f4.append(np.concatenate(genome_f4, axis=0))
            all_f5.append(np.concatenate(genome_f5, axis=0))
            for bp in F9_WINDOW_BP:
                all_f9[bp].append(np.concatenate(genome_f9[bp], axis=0))
            for key in all_pooling:
                if genome_pooling[key]:
                    all_pooling[key].append(np.concatenate(genome_pooling[key], axis=0))
            all_metadata.extend(genome_meta)

        logging.info("  Total genes for %s: %d", genome_name, len(genome_meta))

    # Concatenate and save
    if all_fingerprints:
        fingerprints = np.concatenate(all_fingerprints, axis=0)
        f3_arr = np.concatenate(all_f3, axis=0)
        f4_arr = np.concatenate(all_f4, axis=0)
        f5_arr = np.concatenate(all_f5, axis=0)
        f9_arr = {bp: np.concatenate(all_f9[bp], axis=0) for bp in F9_WINDOW_BP}
        pooling_arr = {
            k: np.concatenate(v, axis=0) for k, v in all_pooling.items() if v
        }
        missing_pool = [k for k in POOLING_F1_NPZ_KEYS if k not in pooling_arr]
        if missing_pool:
            raise ValueError(
                f"pooling extraction incomplete — missing NPZ keys: {missing_pool}. "
                "This usually indicates a key mismatch in aggregate_gene_fingerprints."
            )
    else:
        fingerprints = np.zeros((0, fp_dim), dtype=np.float32)
        f3_arr = np.zeros((0, fp_dim), dtype=np.float32)
        f4_arr = np.zeros((0, num_layers * 28), dtype=np.float32)
        f5_arr = np.zeros((0, 716), dtype=np.float32)
        f9_arr = {bp: np.zeros((0, fp_dim), dtype=np.float32) for bp in F9_WINDOW_BP}
        pooling_arr = {}

    logging.info("=" * 60)
    logging.info(
        "TOTAL: %d genes — F1 dim=%d F3=%d F4=%d F5=%d F9_300=%d F9_600=%d F9_900=%d",
        len(all_metadata), fp_dim, f3_arr.shape[1] if f3_arr.size else 0,
        f4_arr.shape[1] if f4_arr.size else 0,
        f5_arr.shape[1] if f5_arr.size else 0,
        f9_arr[300].shape[1] if f9_arr[300].size else 0,
        f9_arr[600].shape[1] if f9_arr[600].size else 0,
        f9_arr[900].shape[1] if f9_arr[900].size else 0,
    )

    # Feature type distribution
    ft_counts = {}
    for m in all_metadata:
        ft = m["feature_type"]
        ft_counts[ft] = ft_counts.get(ft, 0) + 1
    for ft, count in sorted(ft_counts.items(), key=lambda x: -x[1]):
        logging.info("  %s: %d genes", ft, count)

    # Save (use *.tmp.npz staging — numpy appends .npz to paths not ending in .npz)
    save_kwargs = dict(
        fingerprints=fingerprints,
        f3=f3_arr,
        f4=f4_arr,
        f5=f5_arr,
        f9_300=f9_arr[300],
        f9_600=f9_arr[600],
        f9_900=f9_arr[900],
        **pooling_arr,
    )
    fp_path = os.path.join(args.output_dir, f"{args.model_name}_fingerprints.npz")
    atomic_savez_compressed(
        fp_path,
        required_keys=(
            "fingerprints", "f3", "f4", "f5", "f9_300", "f9_600", "f9_900",
            *POOLING_F1_NPZ_KEYS,
        ),
        **save_kwargs,
    )
    pool_keys = ", ".join(sorted(pooling_arr)) if pooling_arr else "(none)"
    logging.info(
        "Fingerprints saved to %s (pooling keys: %s)",
        fp_path, pool_keys,
    )

    n_genes = len(fingerprints)
    if len(all_metadata) != n_genes:
        raise ValueError(
            f"metadata rows {len(all_metadata)} != fingerprints {n_genes}"
        )

    meta_path = os.path.join(args.output_dir, f"{args.model_name}_metadata.json")
    atomic_write_json(meta_path, all_metadata)
    logging.info("Metadata saved to %s (%d entries)", meta_path, len(all_metadata))


if __name__ == "__main__":
    main()
