#!/usr/bin/env python3
"""Shared coordinate-overlap matching: routing fingerprints ↔ cds_metadata.

Indexes route metadata by genome so align is O(n_cds × genes_per_genome)
instead of O(n_cds × n_route_all). Critical for Phase 2 (~150 genomes).
"""

from __future__ import annotations

from collections import defaultdict


def feature_type_match(a: str, b: str) -> bool:
    return a.upper() == "CDS" and b.upper() == "CDS"


def intervals_overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    return a_start <= b_end and b_start <= a_end


def index_route_meta_by_genome(
    route_meta: list[dict],
) -> dict[str, list[tuple[int, dict]]]:
    """Map genome_id → list of (global_index, route_row)."""
    by_genome: dict[str, list[tuple[int, dict]]] = defaultdict(list)
    for i, m in enumerate(route_meta):
        by_genome[m.get("genome", "")].append((i, m))
    return by_genome


def match_indices_indexed(
    row: dict,
    by_genome: dict[str, list[tuple[int, dict]]],
) -> list[int]:
    """Match one CDS metadata row to routing indices (genome-indexed)."""
    hits: list[int] = []
    s_start, s_end = int(row["start"]), int(row["end"])
    genome = row["genome_id"]
    for i, m in by_genome.get(genome, ()):
        if m["contig"] != row["contig_id"] or m["strand"] != row["strand"]:
            continue
        if not feature_type_match("CDS", m.get("feature_type", "CDS")):
            continue
        g_start = int(m["start"]) + 1
        g_end = int(m["end"])
        if intervals_overlap(g_start, g_end, s_start, s_end):
            hits.append(i)
    return hits


def build_match_lists(
    cds_rows: list[dict],
    route_meta: list[dict],
    *,
    log_every: int = 50000,
    log=None,
) -> list[list[int]]:
    """Precompute match index lists for every CDS row (reuse across views)."""
    by_genome = index_route_meta_by_genome(route_meta)
    n = len(cds_rows)
    out: list[list[int]] = []
    for i, row in enumerate(cds_rows):
        if log is not None and log_every and i > 0 and i % log_every == 0:
            log.info("  matching progress %d / %d (%.0f%%)", i, n, 100 * i / n)
        out.append(match_indices_indexed({
            "genome_id": row["genome_id"],
            "contig_id": row["contig_id"],
            "start": row["start"],
            "end": row["end"],
            "strand": row["strand"],
        }, by_genome))
    return out
