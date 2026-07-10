#!/usr/bin/env python3
"""
Extract per-gene mean-pooled final-hidden-state embeddings from a dense
HuggingFace genomic FM (e.g. GenomeOcean-100M) on the same reference genomes
used for MoE routing fingerprints.

Used as the dense baseline for the MoE-routing functional-clustering analysis:
does Leiden on dense embeddings recover the same Pfam/COG structure?

Pipeline mirrors eval_routing_fingerprint.py — same sliding window, same GFF3
parsing, same strand-corrected aggregation. Only difference: per-token vector
is the model's last-hidden-state (H=768 for GO-100M) instead of router softmax.

Output:
  <output_dir>/<model_name>_fingerprints.npz  — (N_genes, hidden_dim)
  <output_dir>/<model_name>_metadata.json     — per-gene metadata, same schema
"""

import argparse
import json
import logging
import os
from pathlib import Path

import numpy as np
import torch

from eval_expert_specialization import (
    build_token_coordinate_map,
    chunk_genome,
    load_fasta,
)
from eval_dense_gene_aggregate import (
    aggregate_gene_dense_embeddings,
    aggregate_gene_dense_embeddings_strand_corrected,
)
from eval_routing_fingerprint import (
    parse_gff3_genes,
    reverse_complement,
)
from eval_utils import load_dense_model

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


def extract_contig_embeddings(
    model, sequence: str, tokenizer, device, seq_length: int, hidden_dim: int,
) -> tuple[list[tuple[int, int]], np.ndarray]:
    """
    Sliding-window forward pass collecting last-hidden states for central tokens.

    Returns:
        coords: list of (bp_start, bp_end) per central token
        embeddings: (1, num_central_tokens, hidden_dim) — leading dim mimics
            the (num_layers, num_tokens, num_experts) shape used by the
            aggregation helpers.
    """
    chunks = chunk_genome(sequence, tokenizer, window=seq_length, stride=seq_length // 2)
    if not chunks:
        return [], np.zeros((1, 0, hidden_dim), dtype=np.float32)

    central_coords: list[tuple[int, int]] = []
    central_vecs: list[np.ndarray] = []

    with torch.no_grad():
        for chunk in chunks:
            ids = torch.tensor(chunk["token_ids"], dtype=torch.long, device=device).unsqueeze(0)
            attn = torch.ones_like(ids)
            outputs = model(
                input_ids=ids,
                attention_mask=attn,
                output_hidden_states=True,
            )
            # hidden_states: tuple(L+1) of (B=1, T, H); -1 = last layer
            hidden = outputs.hidden_states[-1].squeeze(0).float().cpu().numpy()
            c_start, c_end = chunk["central_range"]
            central_vecs.append(hidden[c_start:c_end])
            central_coords.extend(chunk["coords"])

    if not central_vecs:
        return [], np.zeros((1, 0, hidden_dim), dtype=np.float32)

    embed = np.concatenate(central_vecs, axis=0)  # (T_central, H)
    n = min(len(central_coords), embed.shape[0])
    out = np.zeros((1, n, hidden_dim), dtype=np.float32)
    out[0, :n] = embed[:n]
    return central_coords[:n], out


def main():
    parser = argparse.ArgumentParser(
        description="Extract dense per-gene embedding fingerprints"
    )
    parser.add_argument("--model", type=str, required=True,
                        help="HF model id, e.g. DOEJGI/GenomeOcean-100M")
    parser.add_argument("--device", type=str, default="cuda")
    parser.add_argument("--genomes-dir", type=str, required=True)
    parser.add_argument("--gff-dir", type=str, required=True)
    parser.add_argument("--seq-length", type=int, default=1024)
    parser.add_argument("--min-tokens", type=int, default=3)
    parser.add_argument("--output-dir", type=str, required=True)
    parser.add_argument("--model-name", type=str, default="dense")
    parser.add_argument("--strand-correct", action="store_true",
                        help="Use coding-strand embedding for each gene "
                             "(forward for plus, RC for minus).")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    model, tokenizer = load_dense_model(args)
    device = next(model.parameters()).device
    hidden_dim = model.config.hidden_size
    fp_dim = hidden_dim
    logging.info("Dense model loaded: hidden_dim=%d", hidden_dim)

    fasta_files = sorted(Path(args.genomes_dir).glob("*.fna"))
    gff_files = {p.stem: p for p in Path(args.gff_dir).glob("*.gff")}
    logging.info("Found %d FASTA, %d GFF", len(fasta_files), len(gff_files))

    all_fingerprints: list[np.ndarray] = []
    all_metadata: list[dict] = []

    for fasta_path in fasta_files:
        genome_name = fasta_path.stem
        gff_path = gff_files.get(genome_name)
        if gff_path is None:
            logging.warning("No GFF for %s, skipping", genome_name)
            continue

        logging.info("=" * 60)
        logging.info("Processing %s", genome_name)

        contigs = load_fasta(str(fasta_path))
        genes = parse_gff3_genes(str(gff_path))
        logging.info("  %d contigs, %d annotated features", len(contigs), len(genes))

        genome_fps: list[np.ndarray] = []
        genome_meta: list[dict] = []

        for contig_name, sequence in contigs.items():
            if len(sequence) < 100:
                continue
            logging.info("  Contig %s (%d bp)", contig_name, len(sequence))

            fwd_coords, fwd_emb = extract_contig_embeddings(
                model, sequence, tokenizer, device, args.seq_length, hidden_dim,
            )
            if fwd_emb.shape[1] == 0:
                logging.warning("    no tokens, skipping")
                continue
            logging.info("    fwd: %d tokens", len(fwd_coords))

            if args.strand_correct:
                rc_seq = reverse_complement(sequence)
                rev_coords, rev_emb = extract_contig_embeddings(
                    model, rc_seq, tokenizer, device, args.seq_length, hidden_dim,
                )
                logging.info("    rc:  %d tokens", len(rev_coords))
                fps, kept = aggregate_gene_dense_embeddings_strand_corrected(
                    fwd_coords, fwd_emb,
                    rev_coords, rev_emb,
                    genes, contig_name, len(sequence),
                    min_tokens=args.min_tokens,
                )
                del rev_emb
            else:
                fps, kept = aggregate_gene_dense_embeddings(
                    fwd_coords, fwd_emb, genes, contig_name,
                    min_tokens=args.min_tokens,
                )
            del fwd_emb

            if len(kept):
                for g in kept:
                    g["genome"] = genome_name
                genome_fps.append(fps)
                genome_meta.extend(kept)
            logging.info("    %d genes with fingerprints", len(kept))

        if genome_fps:
            all_fingerprints.append(np.concatenate(genome_fps, axis=0))
            all_metadata.extend(genome_meta)
        logging.info("  Total genes for %s: %d", genome_name, len(genome_meta))

    if all_fingerprints:
        fingerprints = np.concatenate(all_fingerprints, axis=0)
    else:
        fingerprints = np.zeros((0, fp_dim), dtype=np.float32)

    logging.info("=" * 60)
    logging.info("TOTAL: %d genes, fingerprint dim=%d", len(all_metadata), fp_dim)

    fp_path = os.path.join(args.output_dir, f"{args.model_name}_fingerprints.npz")
    np.savez_compressed(fp_path, fingerprints=fingerprints)
    meta_path = os.path.join(args.output_dir, f"{args.model_name}_metadata.json")
    with open(meta_path, "w") as f:
        json.dump(all_metadata, f)
    logging.info("Saved %s and %s", fp_path, meta_path)


if __name__ == "__main__":
    main()
