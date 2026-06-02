#!/usr/bin/env python3
"""
Per-cluster hypergeometric enrichment of COG categories from eggNOG-mapper.

Inputs:
  - gene_clusters.json: per-gene metadata with cluster labels
  - emapper.annotations: eggNOG-mapper TSV (header line starts with '#query')
  - GFF3 dir: to map our (genome, contig, start, end) -> protein_id

Output:
  - per_cluster_enrichment.tsv: cluster, category, k, K, n, N, p, q (BH-FDR)
  - cluster_summary.tsv: cluster, n_genes, top_categories
"""

import argparse
import json
import logging
import os
import sys
from collections import Counter, defaultdict

import numpy as np

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


COG_NAMES = {
    # Information storage and processing
    "J": "Translation, ribosomal structure and biogenesis",
    "A": "RNA processing and modification",
    "K": "Transcription",
    "L": "Replication, recombination and repair",
    "B": "Chromatin structure and dynamics",
    # Cellular processes and signaling
    "D": "Cell cycle control, cell division, chromosome partitioning",
    "Y": "Nuclear structure",
    "V": "Defense mechanisms",
    "T": "Signal transduction mechanisms",
    "M": "Cell wall/membrane/envelope biogenesis",
    "N": "Cell motility",
    "Z": "Cytoskeleton",
    "W": "Extracellular structures",
    "U": "Intracellular trafficking, secretion, vesicular transport",
    "O": "Posttranslational modification, protein turnover, chaperones",
    "X": "Mobilome: prophages, transposons",
    # Metabolism
    "C": "Energy production and conversion",
    "G": "Carbohydrate transport and metabolism",
    "E": "Amino acid transport and metabolism",
    "F": "Nucleotide transport and metabolism",
    "H": "Coenzyme transport and metabolism",
    "I": "Lipid transport and metabolism",
    "P": "Inorganic ion transport and metabolism",
    "Q": "Secondary metabolites biosynthesis, transport and catabolism",
    # Poorly characterized
    "R": "General function prediction only",
    "S": "Function unknown",
}


def parse_gff_protein_map(gff_path: str) -> dict:
    """Map (contig, start, end, strand) -> protein_id from a GFF3 file."""
    out = {}
    with open(gff_path) as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 9 or parts[2] != "CDS":
                continue
            contig, _, _, start, end, _, strand, _, attrs = parts
            attr_d = dict(
                kv.split("=", 1)
                for kv in attrs.split(";")
                if "=" in kv
            )
            pid = attr_d.get("protein_id")
            if pid:
                out[(contig, int(start), int(end), strand)] = pid
    return out


def parse_emapper(emapper_path: str) -> dict:
    """Parse emapper.annotations -> {query: {cog, kegg_ko, kegg_pathway, pfam, ...}}."""
    out = {}
    with open(emapper_path) as f:
        header = None
        for line in f:
            if line.startswith("#query"):
                header = line.lstrip("#").rstrip("\n").split("\t")
                continue
            if line.startswith("#") or not line.strip():
                continue
            if header is None:
                continue
            row = dict(zip(header, line.rstrip("\n").split("\t")))
            q = row["query"]
            out[q] = {
                "cog": row.get("COG_category", "-"),
                "desc": row.get("Description", "-"),
                "preferred": row.get("Preferred_name", "-"),
                "gos": row.get("GOs", "-"),
                "kegg_ko": row.get("KEGG_ko", "-"),
                "kegg_pathway": row.get("KEGG_Pathway", "-"),
                "pfam": row.get("PFAMs", "-"),
            }
    return out


def get_categories(meta_entry: dict, ontology: str) -> list[str]:
    """Return list of category labels for a gene under the given ontology."""
    if ontology == "cog":
        s = meta_entry.get("cog", "-")
        if s in ("-", ""):
            return []
        return [c for c in s if c in COG_NAMES]
    if ontology == "pfam":
        s = meta_entry.get("pfam", "-")
        if s in ("-", ""):
            return []
        return [p for p in s.split(",") if p and p != "-"]
    if ontology == "kegg_pathway":
        # eggNOG emits both ko* and map* prefixes for the same pathway; keep map* only
        s = meta_entry.get("kegg_pathway", "-")
        if s in ("-", ""):
            return []
        return [p for p in s.split(",") if p.startswith("map")]
    if ontology == "kegg_ko":
        s = meta_entry.get("kegg_ko", "-")
        if s in ("-", ""):
            return []
        return [k.replace("ko:", "") for k in s.split(",") if k and k != "-"]
    raise ValueError(f"unknown ontology: {ontology}")


CATEGORY_NAMES = {"cog": COG_NAMES}  # Pfam/KEGG names are passthrough


def hypergeom_test(k, K, N, n):
    """One-sided right-tail P(X >= k); Fisher's exact in compositional form.
    k: hits in cluster
    K: hits in universe
    N: cluster size
    n: universe size
    """
    from scipy.stats import hypergeom

    return float(hypergeom.sf(k - 1, n, K, N))


def bh_fdr(pvals: np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg FDR. Returns adjusted q-values."""
    p = np.asarray(pvals, dtype=float)
    m = len(p)
    order = np.argsort(p)
    ranked = p[order] * m / (np.arange(m) + 1)
    # Enforce monotonicity
    q = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty_like(q)
    out[order] = np.minimum(q, 1.0)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--gene-clusters", required=True)
    parser.add_argument("--cluster-col", default="cluster_leiden_res1.00")
    parser.add_argument("--emapper", required=True,
                        help="path to emapper.annotations TSV")
    parser.add_argument("--gff-dir", default="data/reference_genomes/gff3")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--ontology", choices=["cog", "pfam", "kegg_pathway", "kegg_ko"],
                        default="cog",
                        help="functional ontology to test enrichment against")
    parser.add_argument("--min-cluster-size", type=int, default=20,
                        help="skip clusters with fewer genes than this")
    parser.add_argument("--min-category-size", type=int, default=1,
                        help="skip categories with fewer total hits in universe")
    parser.add_argument("--qcut", type=float, default=0.05)
    parser.add_argument("--shuffle-clusters", action="store_true",
                        help="randomize cluster labels (null baseline)")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    # 1. Build (genome,contig,start,end,strand) -> protein_id map for all genomes
    logging.info("Parsing GFF3s for protein_id mapping...")
    coord_to_pid: dict = {}
    for gff in sorted(os.listdir(args.gff_dir)):
        if not gff.endswith(".gff"):
            continue
        genome = gff[:-4]
        m = parse_gff_protein_map(os.path.join(args.gff_dir, gff))
        for (contig, s, e, strand), pid in m.items():
            coord_to_pid[(genome, contig, s, e, strand)] = pid
    logging.info("  %d CDS protein_id entries", len(coord_to_pid))

    # 2. Load gene clusters
    with open(args.gene_clusters) as f:
        meta = json.load(f)
    logging.info("Loaded %d genes", len(meta))

    # 3. Load eggNOG annotations (keyed by "genome|protein_id")
    logging.info("Parsing emapper annotations...")
    emap = parse_emapper(args.emapper)
    logging.info("  %d annotated proteins", len(emap))

    # 4. Attach all eggNOG annotations to each gene
    n_matched = n_unmatched = n_no_ann = 0
    for m in meta:
        for k in ("cog", "pfam", "kegg_ko", "kegg_pathway"):
            m[k] = "-"
        if m["feature_type"] != "CDS":
            continue
        # Metadata is 0-based half-open (Python); GFF3 is 1-based closed.
        # Convert metadata start to GFF3 convention. End coords already align.
        key = (m["genome"], m["contig"], m["start"] + 1, m["end"], m["strand"])
        pid = coord_to_pid.get(key)
        if pid is None:
            n_unmatched += 1
            continue
        n_matched += 1
        emap_key = f"{m['genome']}|{pid}"
        ann = emap.get(emap_key)
        if ann is None:
            n_no_ann += 1
            continue
        for k in ("cog", "pfam", "kegg_ko", "kegg_pathway"):
            m[k] = ann.get(k, "-")
    logging.info("  matched=%d, unmatched=%d, no_eggnog=%d",
                 n_matched, n_unmatched, n_no_ann)

    # 5. Build category -> gene-set under the chosen ontology.
    universe_idx = list(range(len(meta)))
    cat_universe: dict[str, set[int]] = defaultdict(set)
    for i, m in enumerate(meta):
        for cat in get_categories(m, args.ontology):
            cat_universe[cat].add(i)
    if args.min_category_size > 1:
        cat_universe = {
            c: ix for c, ix in cat_universe.items()
            if len(ix) >= args.min_category_size
        }
    n_total = len(universe_idx)
    logging.info("Universe: %d genes, %d distinct %s categories (min_size=%d)",
                 n_total, len(cat_universe), args.ontology, args.min_category_size)

    # 6. Cluster -> gene set (optionally shuffled for null baseline)
    cluster_labels = [int(m[args.cluster_col]) for m in meta]
    if args.shuffle_clusters:
        rng = np.random.default_rng(args.seed)
        cluster_labels = list(cluster_labels)
        rng.shuffle(cluster_labels)
        logging.info("[NULL] cluster labels shuffled with seed=%d", args.seed)
    cluster_idx: dict[int, set[int]] = defaultdict(set)
    for i, c in enumerate(cluster_labels):
        cluster_idx[c].add(i)

    # 7. Hypergeometric test for every (cluster, category) pair
    logging.info("Running enrichment on %d clusters x %d categories",
                 len(cluster_idx), len(cat_universe))
    name_lookup = CATEGORY_NAMES.get(args.ontology, {})
    rows = []
    for cid, members in cluster_idx.items():
        N = len(members)
        if N < args.min_cluster_size or cid < 0:
            continue
        for cat, hits in cat_universe.items():
            K = len(hits)
            k = len(members & hits)
            if k == 0:
                continue
            p = hypergeom_test(k, K, N, n_total)
            rows.append({
                "cluster": cid,
                "category": cat,
                "category_name": name_lookup.get(cat, cat),
                "k_in_cluster": k,
                "N_cluster": N,
                "K_universe": K,
                "n_universe": n_total,
                "frac_in_cluster": k / N,
                "frac_in_universe": K / n_total,
                "log2_enrich": float(np.log2((k / N) / (K / n_total))),
                "p_value": p,
            })

    # 8. BH-FDR across all tests
    pvals = np.array([r["p_value"] for r in rows])
    qvals = bh_fdr(pvals)
    for r, q in zip(rows, qvals):
        r["q_value"] = float(q)

    # 9. Write outputs
    out_tsv = os.path.join(args.output_dir, "per_cluster_enrichment.tsv")
    cols = ["cluster", "category", "category_name", "k_in_cluster", "N_cluster",
            "K_universe", "n_universe", "frac_in_cluster",
            "frac_in_universe", "log2_enrich", "p_value", "q_value"]
    with open(out_tsv, "w") as f:
        f.write("\t".join(cols) + "\n")
        for r in sorted(rows, key=lambda x: (x["cluster"], x["q_value"])):
            f.write("\t".join(str(r[c]) for c in cols) + "\n")
    logging.info("Saved %s (%d rows)", out_tsv, len(rows))

    # 10. Per-cluster summary: top 3 enriched categories at q<qcut
    summary_tsv = os.path.join(args.output_dir, "cluster_summary.tsv")
    sig_per_cluster = defaultdict(list)
    for r in rows:
        if r["q_value"] < args.qcut and r["log2_enrich"] > 0:
            sig_per_cluster[r["cluster"]].append(r)
    n_sig_clusters = len(sig_per_cluster)
    n_eligible = sum(
        1 for cid, members in cluster_idx.items()
        if cid >= 0 and len(members) >= args.min_cluster_size
    )
    logging.info("%d/%d clusters have at least one significantly enriched %s category "
                 "(q<%.2f, log2_enrich>0)",
                 n_sig_clusters, n_eligible, args.ontology, args.qcut)

    with open(summary_tsv, "w") as f:
        f.write("cluster\tN\ttop_enriched\n")
        for cid in sorted(cluster_idx):
            if cid < 0:
                continue
            N = len(cluster_idx[cid])
            if N < args.min_cluster_size:
                continue
            sigs = sorted(sig_per_cluster.get(cid, []),
                          key=lambda r: -r["log2_enrich"])[:3]
            top_str = "; ".join(
                f"{r['category']}({r['category_name'][:30]}, log2={r['log2_enrich']:.1f}, q={r['q_value']:.1e}, k={r['k_in_cluster']}/{N})"
                for r in sigs
            ) if sigs else "(no significant enrichment)"
            f.write(f"{cid}\t{N}\t{top_str}\n")
    logging.info("Saved %s", summary_tsv)


if __name__ == "__main__":
    main()
