"""Dense per-gene embedding aggregation (mean pool hidden states).

Separate from MoE routing ``aggregate_gene_fingerprints*`` which returns
F1/F3/F4/F5/F9/pooling views — not compatible with dense (1, T, H) tensors.
"""

from __future__ import annotations

import numpy as np


def aggregate_gene_dense_embeddings(
    token_coords: list[tuple[int, int]],
    full_emb: np.ndarray,
    genes: list[dict],
    contig_name: str,
    min_tokens: int = 3,
) -> tuple[np.ndarray, list[dict]]:
    """Mean-pool (1, T, H) hidden states per gene on forward strand only."""
    if full_emb.ndim != 3 or full_emb.shape[0] != 1:
        raise ValueError(f"expected embeddings (1, T, H), got {full_emb.shape}")
    hidden_dim = full_emb.shape[2]
    emb = full_emb[0]

    if not token_coords:
        return np.zeros((0, hidden_dim), dtype=np.float32), []

    tok_starts = np.array([c[0] for c in token_coords])
    tok_ends = np.array([c[1] for c in token_coords])

    out_list: list[np.ndarray] = []
    kept: list[dict] = []
    for gene in genes:
        if gene.get("contig") != contig_name:
            continue
        g_start, g_end = gene["start"], gene["end"]
        candidates = np.where((tok_starts < g_end) & (tok_ends > g_start))[0]
        if len(candidates) < min_tokens:
            continue
        out_list.append(emb[candidates].mean(axis=0).astype(np.float32))
        kept.append({**gene, "num_tokens": int(len(candidates))})

    if not out_list:
        return np.zeros((0, hidden_dim), dtype=np.float32), []
    return np.stack(out_list).astype(np.float32), kept


def aggregate_gene_dense_embeddings_strand_corrected(
    fwd_coords: list[tuple[int, int]],
    fwd_emb: np.ndarray,
    rev_coords: list[tuple[int, int]],
    rev_emb: np.ndarray,
    genes: list[dict],
    contig_name: str,
    contig_length: int,
    min_tokens: int = 3,
) -> tuple[np.ndarray, list[dict]]:
    """Mean-pool hidden states using coding-strand embeddings per gene."""
    if fwd_emb.ndim != 3 or fwd_emb.shape[0] != 1:
        raise ValueError(f"expected fwd_emb (1, T, H), got {fwd_emb.shape}")
    if rev_emb.ndim != 3 or rev_emb.shape[0] != 1:
        raise ValueError(f"expected rev_emb (1, T, H), got {rev_emb.shape}")
    hidden_dim = fwd_emb.shape[2]
    fwd = fwd_emb[0]
    rev = rev_emb[0]

    fwd_starts = np.array([c[0] for c in fwd_coords]) if fwd_coords else np.array([])
    fwd_ends = np.array([c[1] for c in fwd_coords]) if fwd_coords else np.array([])
    rev_starts = np.array([c[0] for c in rev_coords]) if rev_coords else np.array([])
    rev_ends = np.array([c[1] for c in rev_coords]) if rev_coords else np.array([])

    out_list: list[np.ndarray] = []
    kept: list[dict] = []

    for gene in genes:
        if gene.get("contig") != contig_name:
            continue
        g_start, g_end = gene["start"], gene["end"]
        strand = gene.get("strand", "+")
        if strand == "-" and len(rev_starts) > 0:
            rc_start = contig_length - g_end
            rc_end = contig_length - g_start
            candidates = np.where((rev_starts < rc_end) & (rev_ends > rc_start))[0]
            mat = rev
        else:
            candidates = (
                np.where((fwd_starts < g_end) & (fwd_ends > g_start))[0]
                if len(fwd_starts) > 0 else np.array([])
            )
            mat = fwd
        if len(candidates) < min_tokens:
            continue
        out_list.append(mat[candidates].mean(axis=0).astype(np.float32))
        kept.append({**gene, "num_tokens": int(len(candidates))})

    if not out_list:
        return np.zeros((0, hidden_dim), dtype=np.float32), []
    return np.stack(out_list).astype(np.float32), kept
