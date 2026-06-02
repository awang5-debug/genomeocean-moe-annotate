#!/usr/bin/env python3
"""
Compare MoE routing fingerprints vs k-mer frequency for functional prediction.

Q: Does MoE routing capture biological function beyond raw sequence similarity?

Method:
1. Extract gene sequences from FASTA+GFF3
2. Compute 4-mer frequency per gene (256-dim, standard genomics baseline)
3. Use existing routing fingerprints (96-dim)
4. Assign functional labels from product annotations (keyword-based categories)
5. Train linear classifiers on both representations → compare accuracy
6. Also compare: UMAP cluster AMI against functional labels

Usage:
    python scripts/compare_routing_vs_kmer.py \
        --fingerprints experiments/results/main/routing_clusters_umap/moe_upcycled_fingerprints.npz \
        --metadata experiments/results/main/routing_clusters_umap/gene_clusters.json \
        --fasta-dir data/reference_genomes/fasta \
        --gff-dir data/reference_genomes/gff3 \
        --output-dir experiments/results/main/routing_vs_kmer
"""

import argparse
import json
import logging
import os
import re
from collections import Counter
from itertools import product as iter_product

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import adjusted_mutual_info_score, f1_score
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import LabelEncoder, StandardScaler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


# --- Functional category assignment from product names ---

FUNCTIONAL_CATEGORIES = {
    "ribosomal_protein": [r"ribosomal protein", r"30S ribosomal", r"50S ribosomal"],
    "trna_ligase": [r"tRNA ligase", r"tRNA synthetase", r"aminoacyl-tRNA"],
    "transposase": [r"transposase", r"IS\d+ family", r"IS\d+\b", r"insertion element"],
    "integrase": [r"integrase", r"site-specific recombinase", r"recombinase family"],
    "abc_transporter": [r"ABC transporter"],
    "mfs_transporter": [r"MFS transporter"],
    "dna_replication": [r"DNA polymerase", r"DNA helicase", r"DNA gyrase", r"topoisomerase",
                        r"primase", r"DnaB", r"DnaG"],
    "dna_repair": [r"DNA repair", r"recombinase RecA", r"UvrA", r"UvrB", r"UvrC",
                   r"mismatch repair", r"endonuclease"],
    "transcription": [r"RNA polymerase", r"sigma factor", r"transcription factor",
                      r"transcriptional regulator", r"anti-sigma"],
    "two_component": [r"response regulator", r"sensor histidine kinase",
                      r"two-component", r"signal transduction"],
    "oxidoreductase": [r"oxidoreductase", r"dehydrogenase", r"reductase",
                       r"SDR family", r"cytochrome"],
    "transferase": [r"acetyltransferase", r"methyltransferase", r"glycosyltransferase",
                    r"phosphotransferase", r"GNAT family"],
    "protease": [r"protease", r"peptidase", r"endopeptidase", r"metalloprotease"],
    "cell_wall": [r"peptidoglycan", r"murein", r"penicillin-binding",
                  r"cell wall", r"lipopolysaccharide", r"MurA", r"MurB"],
    "flagella_motility": [r"flagell", r"chemotaxis", r"motility", r"cheY", r"cheA"],
    "secretion": [r"secretion", r"type II secretion", r"type III secretion",
                  r"type IV secretion", r"Sec-", r"Tat pathway", r"TatA"],
    "phage": [r"phage", r"prophage", r"bacteriophage"],
    "hypothetical": [r"^hypothetical protein$"],
}


def assign_functional_category(product: str) -> str:
    """Assign a gene to a functional category based on product name."""
    if not product:
        return "unknown"
    for category, patterns in FUNCTIONAL_CATEGORIES.items():
        for pat in patterns:
            if re.search(pat, product, re.IGNORECASE):
                return category
    return "other"


# --- K-mer frequency computation ---

def compute_kmer_freq(seq: str, k: int = 4) -> np.ndarray:
    """Compute normalized k-mer frequency vector."""
    bases = "ACGT"
    kmers = ["".join(x) for x in iter_product(bases, repeat=k)]
    kmer_to_idx = {km: i for i, km in enumerate(kmers)}
    counts = np.zeros(len(kmers), dtype=np.float32)

    seq = seq.upper().replace("N", "")
    for i in range(len(seq) - k + 1):
        kmer = seq[i:i + k]
        if kmer in kmer_to_idx:
            counts[kmer_to_idx[kmer]] += 1

    total = counts.sum()
    if total > 0:
        counts /= total
    return counts


def load_fasta(path: str) -> dict[str, str]:
    """Load FASTA file as dict of seq_id -> sequence."""
    seqs = {}
    current_id = None
    current_seq = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line.startswith(">"):
                if current_id:
                    seqs[current_id] = "".join(current_seq)
                current_id = line[1:].split()[0]
                current_seq = []
            else:
                current_seq.append(line)
    if current_id:
        seqs[current_id] = "".join(current_seq)
    return seqs


def extract_gene_sequence(genome_seqs: dict[str, str], contig: str,
                          start: int, end: int, strand: str) -> str:
    """Extract gene sequence from genome, reverse-complement if minus strand."""
    if contig not in genome_seqs:
        return ""
    seq = genome_seqs[contig][start - 1:end]  # GFF is 1-based
    if strand == "-":
        comp = str.maketrans("ACGTacgt", "TGCAtgca")
        seq = seq.translate(comp)[::-1]
    return seq


def run_classification(X: np.ndarray, y: np.ndarray, name: str,
                       n_splits: int = 5) -> dict:
    """5-fold stratified cross-validation with logistic regression."""
    scaler = StandardScaler()
    skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)

    f1_scores = []
    acc_scores = []

    for fold, (train_idx, test_idx) in enumerate(skf.split(X, y)):
        X_train = scaler.fit_transform(X[train_idx])
        X_test = scaler.transform(X[test_idx])
        y_train, y_test = y[train_idx], y[test_idx]

        clf = LogisticRegression(max_iter=1000, random_state=42, n_jobs=-1,
                                 C=1.0, solver="lbfgs")
        clf.fit(X_train, y_train)
        y_pred = clf.predict(X_test)

        f1 = f1_score(y_test, y_pred, average="weighted")
        acc = (y_pred == y_test).mean()
        f1_scores.append(f1)
        acc_scores.append(acc)

    return {
        "name": name,
        "f1_mean": float(np.mean(f1_scores)),
        "f1_std": float(np.std(f1_scores)),
        "acc_mean": float(np.mean(acc_scores)),
        "acc_std": float(np.std(acc_scores)),
        "f1_folds": [float(x) for x in f1_scores],
    }


def run_clustering_ami(X: np.ndarray, y: np.ndarray, name: str) -> dict:
    """Cluster with HDBSCAN and measure AMI against functional labels."""
    try:
        from umap import UMAP
        X_umap = UMAP(n_components=15, n_neighbors=30, min_dist=0.0,
                       random_state=42).fit_transform(X)
    except ImportError:
        from sklearn.decomposition import PCA
        X_umap = PCA(n_components=15, random_state=42).fit_transform(X)

    try:
        from hdbscan import HDBSCAN
    except ImportError:
        from sklearn.cluster import HDBSCAN

    labels = HDBSCAN(min_cluster_size=50, min_samples=10).fit_predict(X_umap)
    n_clusters = len(set(labels)) - (1 if -1 in labels else 0)

    # AMI excluding noise points
    mask = labels != -1
    if mask.sum() > 100:
        ami = adjusted_mutual_info_score(y[mask], labels[mask])
    else:
        ami = 0.0

    return {
        "name": name,
        "n_clusters": n_clusters,
        "n_noise": int((labels == -1).sum()),
        "ami": float(ami),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fingerprints", type=str, required=True)
    parser.add_argument("--metadata", type=str, required=True)
    parser.add_argument("--fasta-dir", type=str, required=True)
    parser.add_argument("--gff-dir", type=str, required=True)
    parser.add_argument("--output-dir", type=str, required=True)
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    # Load routing fingerprints and metadata
    data = np.load(args.fingerprints)
    fingerprints = data["fingerprints"]
    with open(args.metadata) as f:
        metadata = json.load(f)

    logging.info("Loaded %d fingerprints (dim=%d)", len(metadata), fingerprints.shape[1])

    # Load all genome sequences
    logging.info("Loading genome FASTA files...")
    genome_seqs = {}
    for m in set(m_["genome"] for m_ in metadata):
        fasta_path = os.path.join(args.fasta_dir, f"{m}.fna")
        if os.path.exists(fasta_path):
            genome_seqs[m] = load_fasta(fasta_path)
            logging.info("  %s: %d contigs", m, len(genome_seqs[m]))

    # Extract gene sequences and compute k-mer frequencies
    logging.info("Computing 4-mer frequencies for %d genes...", len(metadata))
    kmer_features = []
    valid_indices = []
    func_labels = []

    for i, m in enumerate(metadata):
        genome = m["genome"]
        if genome not in genome_seqs:
            continue

        seq = extract_gene_sequence(
            genome_seqs[genome], m["contig"],
            m["start"], m["end"], m["strand"]
        )

        if len(seq) < 10:  # skip very short sequences
            continue

        kmer_vec = compute_kmer_freq(seq, k=4)
        kmer_features.append(kmer_vec)
        valid_indices.append(i)

        # Assign functional category
        if m["feature_type"] == "tRNA":
            func_labels.append("tRNA")
        elif m["feature_type"] == "rRNA":
            func_labels.append("rRNA")
        elif m["feature_type"] in ("ncRNA", "tmRNA"):
            func_labels.append(m["feature_type"])
        else:
            func_labels.append(assign_functional_category(m.get("product", "")))

    kmer_features = np.array(kmer_features)
    valid_indices = np.array(valid_indices)
    routing_features = fingerprints[valid_indices]

    logging.info("Valid genes: %d, k-mer dim: %d, routing dim: %d",
                 len(valid_indices), kmer_features.shape[1], routing_features.shape[1])

    # Functional category distribution
    label_counts = Counter(func_labels)
    logging.info("Functional categories (%d unique):", len(label_counts))
    for cat, cnt in label_counts.most_common():
        logging.info("  %-25s %6d (%.1f%%)", cat, cnt, cnt / len(func_labels) * 100)

    # Filter to categories with enough samples for classification
    min_samples = 50
    valid_cats = {cat for cat, cnt in label_counts.items()
                  if cnt >= min_samples and cat not in ("hypothetical", "unknown")}
    logging.info("Categories with >= %d samples (excl. hypothetical/unknown): %d",
                 min_samples, len(valid_cats))

    cat_mask = np.array([fl in valid_cats for fl in func_labels])
    filtered_labels = [fl for fl, m in zip(func_labels, cat_mask) if m]

    le = LabelEncoder()
    y = le.fit_transform(filtered_labels)
    X_kmer = kmer_features[cat_mask]
    X_routing = routing_features[cat_mask]

    # Also try combined features
    X_combined = np.hstack([X_kmer, X_routing])

    logging.info("Classification dataset: %d genes, %d classes", len(y), len(le.classes_))
    for i, cls in enumerate(le.classes_):
        logging.info("  %s: %d", cls, (y == i).sum())

    # --- Supervised comparison: logistic regression ---
    logging.info("=" * 60)
    logging.info("SUPERVISED COMPARISON: 5-fold stratified logistic regression")
    logging.info("=" * 60)

    results = {}
    for name, X in [("kmer_4mer", X_kmer), ("routing_fingerprint", X_routing),
                     ("combined", X_combined)]:
        logging.info("Running %s (dim=%d)...", name, X.shape[1])
        res = run_classification(X, y, name)
        results[name] = res
        logging.info("  %s: F1=%.4f +/- %.4f, Acc=%.4f +/- %.4f",
                     name, res["f1_mean"], res["f1_std"], res["acc_mean"], res["acc_std"])

    # --- Unsupervised comparison: HDBSCAN cluster AMI ---
    logging.info("=" * 60)
    logging.info("UNSUPERVISED COMPARISON: HDBSCAN cluster AMI")
    logging.info("=" * 60)

    # Use ALL genes (including hypothetical) for clustering AMI
    all_labels = func_labels
    le_all = LabelEncoder()
    y_all = le_all.fit_transform(all_labels)

    for name, X in [("kmer_4mer", kmer_features), ("routing_fingerprint", routing_features)]:
        logging.info("Clustering %s (n=%d, dim=%d)...", name, X.shape[0], X.shape[1])
        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X)
        ami_res = run_clustering_ami(X_scaled, y_all, name)
        results[f"{name}_clustering"] = ami_res
        logging.info("  %s: %d clusters, AMI=%.4f",
                     name, ami_res["n_clusters"], ami_res["ami"])

    # --- Strand-controlled analysis ---
    logging.info("=" * 60)
    logging.info("STRAND-CONTROLLED: classification on plus-strand CDS only")
    logging.info("=" * 60)

    strand_info = [metadata[i]["strand"] for i in valid_indices]
    ft_info = [metadata[i]["feature_type"] for i in valid_indices]
    plus_cds_mask = np.array([s == "+" and ft == "CDS" for s, ft in zip(strand_info, ft_info)])
    plus_cat_mask = plus_cds_mask & cat_mask

    if plus_cat_mask.sum() > 200:
        filtered_plus = [fl for fl, m in zip(func_labels, plus_cat_mask) if m]
        # Re-filter to categories with enough samples in plus-strand only
        plus_counts = Counter(filtered_plus)
        valid_plus_cats = {cat for cat, cnt in plus_counts.items() if cnt >= 30}
        final_mask = np.array([fl in valid_plus_cats for fl in filtered_plus])

        if final_mask.sum() > 100:
            le_plus = LabelEncoder()
            y_plus = le_plus.fit_transform([fl for fl, m in zip(filtered_plus, final_mask) if m])
            X_kmer_plus = X_kmer[plus_cat_mask[cat_mask]][final_mask]
            X_routing_plus = X_routing[plus_cat_mask[cat_mask]][final_mask]

            logging.info("Plus-strand CDS: %d genes, %d classes", len(y_plus), len(le_plus.classes_))

            for name, X in [("kmer_plus_strand", X_kmer_plus),
                             ("routing_plus_strand", X_routing_plus)]:
                res = run_classification(X, y_plus, name)
                results[name] = res
                logging.info("  %s: F1=%.4f +/- %.4f", name, res["f1_mean"], res["f1_std"])

    # --- Save results ---
    output_path = os.path.join(args.output_dir, "routing_vs_kmer_results.json")
    with open(output_path, "w") as f:
        json.dump(results, f, indent=2)
    logging.info("Results saved to %s", output_path)

    # Summary table
    logging.info("=" * 60)
    logging.info("SUMMARY")
    logging.info("=" * 60)
    logging.info("%-30s %10s %10s", "Representation", "F1 (mean)", "Acc (mean)")
    logging.info("-" * 52)
    for key in ["kmer_4mer", "routing_fingerprint", "combined",
                "kmer_plus_strand", "routing_plus_strand"]:
        if key in results:
            r = results[key]
            logging.info("%-30s %10.4f %10.4f", key, r["f1_mean"], r["acc_mean"])


if __name__ == "__main__":
    main()
