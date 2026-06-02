#!/usr/bin/env python3
"""
Analyze expert specialization results from eval_expert_specialization.py.

Phase A (unsupervised): Expert differentiation scores, clustering, co-selection.
Phase B2 (annotation): Aggregates per-genome annotation-first enrichment
                       statistics (log2 enrichment, JS divergence, G-test) across
                       reference genomes and identifies the most specialized
                       (layer, class, expert) triples. This is the primary RQ2
                       output.

Reads JSON/TSV outputs from experiments/results/<pilot>/specialization/ and
produces analysis summaries consumed by generate_figures.py.

Usage:
    python scripts/analyze_specialization.py [--results-dir PATH] [--output-dir PATH]
"""

import argparse
import csv
import json
import logging
import math
import os
from pathlib import Path

import numpy as np

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


def load_json(path: str) -> dict | None:
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        logging.warning("Could not load %s: %s", path, e)
        return None


# ---------------------------------------------------------------------------
# Phase A: Unsupervised analysis
# ---------------------------------------------------------------------------


def compute_gc_divergence(gc_data: dict, num_experts: int) -> dict:
    """
    Compute inter-expert GC divergence per layer using Jensen-Shannon divergence.
    Returns per-layer JSD scores.
    """
    results = {}

    for layer_key, expert_gc in gc_data.items():
        histograms = []
        for e in range(num_experts):
            hist = expert_gc.get(str(e), {}).get("histogram")
            if hist is None:
                histograms.append(np.ones(20) / 20)
            else:
                h = np.array(hist, dtype=np.float64)
                h = h + 1e-10  # smoothing
                h /= h.sum()
                histograms.append(h)

        # Pairwise JSD
        jsds = []
        for i in range(num_experts):
            for j in range(i + 1, num_experts):
                m = 0.5 * (histograms[i] + histograms[j])
                kl_im = np.sum(histograms[i] * np.log2(histograms[i] / m))
                kl_jm = np.sum(histograms[j] * np.log2(histograms[j] / m))
                jsd = 0.5 * (kl_im + kl_jm)
                jsds.append(jsd)

        results[layer_key] = {
            "mean_jsd": float(np.mean(jsds)),
            "max_jsd": float(np.max(jsds)),
            "std_jsd": float(np.std(jsds)),
        }

    return results


def compute_dinucleotide_distance(dinuc_data: dict, num_experts: int) -> dict:
    """
    Compute inter-expert cosine distance between dinucleotide profiles per layer.
    """
    results = {}

    for layer_key, expert_dinuc in dinuc_data.items():
        profiles = []
        for e in range(num_experts):
            p = expert_dinuc.get(str(e), [0.0] * 16)
            profiles.append(np.array(p, dtype=np.float64))

        # Pairwise cosine distance
        distances = []
        for i in range(num_experts):
            for j in range(i + 1, num_experts):
                norm_i = np.linalg.norm(profiles[i])
                norm_j = np.linalg.norm(profiles[j])
                if norm_i > 0 and norm_j > 0:
                    cos_sim = np.dot(profiles[i], profiles[j]) / (norm_i * norm_j)
                    cos_dist = 1.0 - cos_sim
                else:
                    cos_dist = 1.0
                distances.append(cos_dist)

        results[layer_key] = {
            "mean_cosine_distance": float(np.mean(distances)),
            "max_cosine_distance": float(np.max(distances)),
            "std_cosine_distance": float(np.std(distances)),
        }

    return results


def compute_expert_feature_vectors(
    gc_data: dict, dinuc_data: dict, complexity_data: dict,
    homopolymer_data: dict, num_experts: int, num_layers: int,
) -> dict:
    """
    Build per-expert feature vectors for clustering:
    [mean_GC, std_GC, 16 dinucleotides, mean_complexity, mean_homopolymer] = 20 dims.
    Returns {layer_key: [num_experts, 20] array}.
    """
    result = {}

    for layer_idx in range(num_layers):
        lk = str(layer_idx)
        vectors = np.zeros((num_experts, 20), dtype=np.float64)

        for e in range(num_experts):
            ek = str(e)
            # GC
            gc_info = gc_data.get(lk, {}).get(ek, {})
            vectors[e, 0] = gc_info.get("mean", 0)
            vectors[e, 1] = gc_info.get("std", 0)

            # Dinucleotides (16 dims)
            dinuc = dinuc_data.get(lk, {}).get(ek, [0.0] * 16)
            vectors[e, 2:18] = dinuc

            # Complexity
            comp = complexity_data.get(lk, {}).get(ek, {})
            vectors[e, 18] = comp.get("mean", 0)

            # Homopolymer
            homo = homopolymer_data.get(lk, {}).get(ek, {})
            vectors[e, 19] = homo.get("mean", 0)

        result[lk] = vectors

    return result


def hierarchical_clustering(feature_vectors: dict, num_experts: int) -> dict:
    """
    Compute hierarchical clustering for expert feature vectors.
    Returns linkage matrices per layer.
    """
    from scipy.cluster.hierarchy import linkage
    from scipy.spatial.distance import pdist

    result = {}
    for layer_key, vectors in feature_vectors.items():
        if vectors.shape[0] < 2:
            continue
        # Normalize features
        stds = vectors.std(axis=0)
        stds[stds == 0] = 1.0
        normalized = (vectors - vectors.mean(axis=0)) / stds

        dist_matrix = pdist(normalized, metric="euclidean")
        Z = linkage(dist_matrix, method="ward")
        result[layer_key] = Z.tolist()

    return result


def compute_coselection_analysis(cosel_data: dict, num_experts: int) -> dict:
    """
    Analyze co-selection matrices: mutual information, dominant pairs.
    """
    results = {}

    for layer_key, matrix in cosel_data.items():
        mat = np.array(matrix, dtype=np.float64)
        total = mat.sum()
        if total == 0:
            results[layer_key] = {"mutual_information": 0.0, "top_pairs": []}
            continue

        # Normalize to joint probability
        p_joint = mat / total
        p_marginal_i = p_joint.sum(axis=1)
        p_marginal_j = p_joint.sum(axis=0)

        # Mutual information
        mi = 0.0
        for i in range(num_experts):
            for j in range(num_experts):
                if p_joint[i, j] > 0 and p_marginal_i[i] > 0 and p_marginal_j[j] > 0:
                    mi += p_joint[i, j] * math.log2(
                        p_joint[i, j] / (p_marginal_i[i] * p_marginal_j[j])
                    )

        # Top co-selected pairs (excluding diagonal)
        pairs = []
        for i in range(num_experts):
            for j in range(i + 1, num_experts):
                pairs.append({
                    "experts": [i, j],
                    "count": int(mat[i, j]),
                    "frequency": float(mat[i, j] / total) if total > 0 else 0,
                })
        pairs.sort(key=lambda p: p["count"], reverse=True)

        results[layer_key] = {
            "mutual_information": float(mi),
            "top_pairs": pairs[:5],
        }

    return results


def compute_feature_importance(
    gc_data: dict, dinuc_data: dict, complexity_data: dict,
    homopolymer_data: dict, length_data: dict,
    num_experts: int, num_layers: int,
) -> dict:
    """
    For each feature, compute 1-way ANOVA F-statistic across experts.
    Higher F = feature better discriminates experts.
    """
    results = {}

    for layer_idx in range(num_layers):
        lk = str(layer_idx)
        layer_f_stats = {}

        # GC
        gc_means = []
        gc_stds = []
        gc_counts = []
        for e in range(num_experts):
            info = gc_data.get(lk, {}).get(str(e), {})
            gc_means.append(info.get("mean", 0))
            gc_stds.append(max(info.get("std", 0.01), 0.01))
            gc_counts.append(max(info.get("count", 1), 1))

        # Approximate F-statistic from summary statistics
        # F = between-group variance / within-group variance
        grand_mean = np.average(gc_means, weights=gc_counts)
        between = np.sum(
            np.array(gc_counts) * (np.array(gc_means) - grand_mean) ** 2
        ) / (num_experts - 1)
        within = np.sum(
            np.array(gc_counts) * np.array(gc_stds) ** 2
        ) / (sum(gc_counts) - num_experts)
        layer_f_stats["GC content"] = float(between / within) if within > 0 else 0.0

        # Complexity
        comp_means = [complexity_data.get(lk, {}).get(str(e), {}).get("mean", 0) for e in range(num_experts)]
        comp_stds = [max(complexity_data.get(lk, {}).get(str(e), {}).get("std", 0.01), 0.01) for e in range(num_experts)]
        comp_counts = [max(complexity_data.get(lk, {}).get(str(e), {}).get("count", 1), 1) for e in range(num_experts)]

        grand_mean = np.average(comp_means, weights=comp_counts)
        between = np.sum(np.array(comp_counts) * (np.array(comp_means) - grand_mean) ** 2) / (num_experts - 1)
        within = np.sum(np.array(comp_counts) * np.array(comp_stds) ** 2) / (sum(comp_counts) - num_experts)
        layer_f_stats["Complexity"] = float(between / within) if within > 0 else 0.0

        # Homopolymer
        homo_means = [homopolymer_data.get(lk, {}).get(str(e), {}).get("mean", 0) for e in range(num_experts)]
        homo_stds = [max(homopolymer_data.get(lk, {}).get(str(e), {}).get("std", 0.01), 0.01) for e in range(num_experts)]
        homo_counts = [max(homopolymer_data.get(lk, {}).get(str(e), {}).get("count", 1), 1) for e in range(num_experts)]

        grand_mean = np.average(homo_means, weights=homo_counts)
        between = np.sum(np.array(homo_counts) * (np.array(homo_means) - grand_mean) ** 2) / (num_experts - 1)
        within = np.sum(np.array(homo_counts) * np.array(homo_stds) ** 2) / (sum(homo_counts) - num_experts)
        layer_f_stats["Homopolymer"] = float(between / within) if within > 0 else 0.0

        # Token length
        len_means = [length_data.get(lk, {}).get(str(e), {}).get("mean", 0) for e in range(num_experts)]
        len_stds = [max(length_data.get(lk, {}).get(str(e), {}).get("std", 0.01), 0.01) for e in range(num_experts)]
        len_counts = [max(length_data.get(lk, {}).get(str(e), {}).get("count", 1), 1) for e in range(num_experts)]

        grand_mean = np.average(len_means, weights=len_counts)
        between = np.sum(np.array(len_counts) * (np.array(len_means) - grand_mean) ** 2) / (num_experts - 1)
        within = np.sum(np.array(len_counts) * np.array(len_stds) ** 2) / (sum(len_counts) - num_experts)
        layer_f_stats["Token length"] = float(between / within) if within > 0 else 0.0

        results[lk] = layer_f_stats

    return results


def analyze_unsupervised(model_dir: str, model_label: str) -> dict:
    """Run all unsupervised analyses for a single model."""
    gc = load_json(os.path.join(model_dir, "expert_gc_distributions.json"))
    dinuc = load_json(os.path.join(model_dir, "expert_dinucleotide_profiles.json"))
    comp = load_json(os.path.join(model_dir, "expert_complexity_distributions.json"))
    homo = load_json(os.path.join(model_dir, "expert_homopolymer_distributions.json"))
    length = load_json(os.path.join(model_dir, "expert_token_length_stats.json"))
    cosel = load_json(os.path.join(model_dir, "expert_coselection_matrices.json"))

    if gc is None:
        logging.error("No GC distributions found for %s", model_label)
        return {}

    num_experts = gc.get("num_experts", 8)
    num_layers = gc.get("num_layers", 12)

    gc_data = gc.get("gc_distributions", {})
    dinuc_data = dinuc.get("dinucleotide_profiles", {}) if dinuc else {}
    comp_data = comp.get("complexity_distributions", {}) if comp else {}
    homo_data = homo.get("homopolymer_distributions", {}) if homo else {}
    length_data = length.get("token_length_stats", {}) if length else {}
    cosel_data = cosel.get("coselection_matrices", {}) if cosel else {}

    logging.info("Analyzing unsupervised results for %s...", model_label)

    # 1. GC divergence
    gc_div = compute_gc_divergence(gc_data, num_experts)
    logging.info("  GC divergence computed")

    # 2. Dinucleotide distance
    dinuc_dist = compute_dinucleotide_distance(dinuc_data, num_experts)
    logging.info("  Dinucleotide distance computed")

    # 3. Expert clustering
    feature_vectors = compute_expert_feature_vectors(
        gc_data, dinuc_data, comp_data, homo_data, num_experts, num_layers
    )
    clustering = hierarchical_clustering(feature_vectors, num_experts)
    logging.info("  Hierarchical clustering computed")

    # 4. Co-selection analysis
    cosel_analysis = compute_coselection_analysis(cosel_data, num_experts)
    logging.info("  Co-selection analysis computed")

    # 5. Feature importance
    feat_importance = compute_feature_importance(
        gc_data, dinuc_data, comp_data, homo_data, length_data,
        num_experts, num_layers,
    )
    logging.info("  Feature importance computed")

    return {
        "model_label": model_label,
        "num_experts": num_experts,
        "num_layers": num_layers,
        "gc_divergence": gc_div,
        "dinucleotide_distance": dinuc_dist,
        "clustering_linkage": clustering,
        "coselection_analysis": cosel_analysis,
        "feature_importance": feat_importance,
        "feature_vectors": {k: v.tolist() for k, v in feature_vectors.items()},
    }


# ---------------------------------------------------------------------------
# Phase B2: Annotation-first analysis — aggregate per-genome enrichment stats
# ---------------------------------------------------------------------------


DEFAULT_CLASS_NAMES = ["intergenic", "CDS", "ncRNA", "tRNA", "rRNA"]


def _load_enrichment_tsv(path: str, class_index: dict, num_layers: int, num_experts: int):
    """Return (log2_enrichment[L,C,E], p_e_given_c[L,C,E], count[L,C,E])."""
    num_classes = len(class_index)
    log2_e = np.full((num_layers, num_classes, num_experts), np.nan)
    p_e_c = np.full((num_layers, num_classes, num_experts), np.nan)
    counts = np.zeros((num_layers, num_classes, num_experts), dtype=np.int64)
    with open(path) as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            try:
                l = int(row["layer"])
                e = int(row["expert"])
            except (KeyError, ValueError):
                continue
            cname = row.get("class")
            if cname not in class_index:
                continue
            c = class_index[cname]
            if l >= num_layers or e >= num_experts:
                continue
            log2_e[l, c, e] = float(row["log2_enrichment"])
            p_e_c[l, c, e] = float(row["p_e_given_c"])
            counts[l, c, e] = int(row.get("count", 0))
    return log2_e, p_e_c, counts


def _load_js_tsv(path: str, class_index: dict, num_layers: int):
    """Return (js_divergence[L,C], padj[L,C], class_count[L,C])."""
    num_classes = len(class_index)
    js = np.full((num_layers, num_classes), np.nan)
    padj = np.full((num_layers, num_classes), np.nan)
    ccounts = np.zeros((num_layers, num_classes), dtype=np.int64)
    with open(path) as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            try:
                l = int(row["layer"])
            except (KeyError, ValueError):
                continue
            cname = row.get("class")
            if cname not in class_index:
                continue
            c = class_index[cname]
            if l >= num_layers:
                continue
            js[l, c] = float(row["js_divergence"])
            try:
                padj[l, c] = float(row["p_value_adj"])
            except ValueError:
                padj[l, c] = np.nan
            ccounts[l, c] = int(row.get("class_count", 0))
    return js, padj, ccounts


def analyze_annotation(annot_dir: str, model_label: str) -> dict:
    """
    Aggregate per-genome annotation-first enrichment TSVs and JS divergence TSVs.
    Returns summary used by generate_figures.py and paper tables.
    """
    summary_path = os.path.join(annot_dir, "annotation_summary.json")
    summary = load_json(summary_path)
    if summary is None:
        logging.warning("No annotation_summary.json in %s", annot_dir)
        return {}

    class_names = summary.get("class_names", DEFAULT_CLASS_NAMES)
    num_layers = int(summary.get("num_layers", 12))
    num_experts = int(summary.get("num_experts", 8))
    num_classes = len(class_names)
    class_index = {cname: i for i, cname in enumerate(class_names)}
    genomes = list(summary.get("genomes", {}).keys())

    if not genomes:
        logging.warning("annotation_summary.json has no genomes for %s", model_label)
        return {}

    per_genome_log2 = []
    per_genome_p_e_c = []
    per_genome_counts = []
    per_genome_js = []
    per_genome_padj = []
    per_genome_class_counts = []
    used_genomes = []

    for genome in genomes:
        enrich_path = os.path.join(annot_dir, f"{genome}_enrichment.tsv")
        js_path = os.path.join(annot_dir, f"{genome}_js_divergence.tsv")
        if not (os.path.exists(enrich_path) and os.path.exists(js_path)):
            logging.warning("Missing TSVs for %s; skipping", genome)
            continue
        log2_e, p_e_c, counts = _load_enrichment_tsv(
            enrich_path, class_index, num_layers, num_experts
        )
        js, padj, ccounts = _load_js_tsv(js_path, class_index, num_layers)
        per_genome_log2.append(log2_e)
        per_genome_p_e_c.append(p_e_c)
        per_genome_counts.append(counts)
        per_genome_js.append(js)
        per_genome_padj.append(padj)
        per_genome_class_counts.append(ccounts)
        used_genomes.append(genome)

    if not used_genomes:
        return {}

    # Cross-genome mean (nan-safe). Missing (l,c) rows are NaN and excluded.
    mean_log2 = np.nanmean(np.stack(per_genome_log2), axis=0)
    mean_p_e_c = np.nanmean(np.stack(per_genome_p_e_c), axis=0)
    mean_js = np.nanmean(np.stack(per_genome_js), axis=0)
    mean_padj = np.nanmean(np.stack(per_genome_padj), axis=0)
    total_counts = np.sum(np.stack(per_genome_counts), axis=0)
    total_class_counts = np.sum(np.stack(per_genome_class_counts), axis=0)

    # Replace NaNs with 0/-inf for downstream indexing, but mask first
    mean_log2_safe = np.where(np.isnan(mean_log2), -np.inf, mean_log2)
    js_safe = np.where(np.isnan(mean_js), -np.inf, mean_js)

    # Best layer per class (highest mean JS divergence across genomes)
    best_layer_per_class = {}
    for c, cname in enumerate(class_names):
        col = js_safe[:, c]
        if np.isfinite(col).any():
            best_layer_per_class[cname] = int(np.argmax(col))
        else:
            best_layer_per_class[cname] = -1

    # Top expert per (layer, class): argmax of mean_log2 enrichment
    top_expert_lc = np.full((num_layers, num_classes), -1, dtype=np.int64)
    top_log2_lc = np.full((num_layers, num_classes), np.nan)
    for l in range(num_layers):
        for c in range(num_classes):
            row = mean_log2_safe[l, c]
            if np.isfinite(row).any():
                e = int(np.argmax(row))
                top_expert_lc[l, c] = e
                top_log2_lc[l, c] = float(mean_log2[l, c, e])

    # Significance counts (mean padj < 0.05 averaged across genomes)
    sig_fdr05 = int(np.nansum(mean_padj < 0.05))
    total_lc = int(np.sum(~np.isnan(mean_padj)))

    # Per-class max log2 enrichment across (layer, expert)
    best_expert_per_class = {}
    for c, cname in enumerate(class_names):
        layer_slice = mean_log2_safe[:, c, :]
        if np.isfinite(layer_slice).any():
            flat_idx = int(np.argmax(layer_slice))
            l = flat_idx // num_experts
            e = flat_idx % num_experts
            best_expert_per_class[cname] = {
                "layer": int(l),
                "expert": int(e),
                "log2_enrichment": float(mean_log2[l, c, e]),
                "js_divergence_at_layer": float(mean_js[l, c]) if not np.isnan(mean_js[l, c]) else None,
            }
        else:
            best_expert_per_class[cname] = None

    return {
        "model_label": model_label,
        "class_names": class_names,
        "num_layers": num_layers,
        "num_experts": num_experts,
        "num_genomes": len(used_genomes),
        "genomes": used_genomes,
        "mean_log2_enrichment": mean_log2.tolist(),  # (L, C, E)
        "mean_p_e_given_c": mean_p_e_c.tolist(),  # (L, C, E)
        "mean_js_divergence": mean_js.tolist(),  # (L, C)
        "mean_p_value_adj": mean_padj.tolist(),  # (L, C)
        "total_hard_counts": total_counts.tolist(),  # (L, C, E)
        "total_class_counts": total_class_counts.tolist(),  # (L, C)
        "best_layer_per_class": best_layer_per_class,
        "top_expert_per_layer_class": top_expert_lc.tolist(),
        "top_log2_per_layer_class": top_log2_lc.tolist(),
        "best_expert_per_class": best_expert_per_class,
        "num_sig_lc_pairs_fdr05": sig_fdr05,
        "total_lc_pairs": total_lc,
    }



# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser(description="Analyze expert specialization")
    parser.add_argument(
        "--results-dir",
        type=str,
        default="experiments/results/specialization",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="experiments/results/specialization",
    )
    args = parser.parse_args()

    results_dir = args.results_dir
    output_dir = args.output_dir

    # Find model directories (any model with unsupervised or annotation outputs)
    model_labels = []
    for d in sorted(Path(results_dir).iterdir()):
        if d.is_dir() and d.name not in ("analysis",):
            has_data = any(
                (d / sub).is_dir() for sub in ("unsupervised", "annotation")
            )
            if has_data:
                model_labels.append(d.name)

    if not model_labels:
        logging.error("No model results found in %s", results_dir)
        return

    logging.info("Found models: %s", model_labels)

    all_unsupervised = {}
    all_annotation = {}

    # Phase A: unsupervised analysis per model
    for label in model_labels:
        unsup_dir = os.path.join(results_dir, label, "unsupervised")
        if os.path.isdir(unsup_dir):
            analysis = analyze_unsupervised(unsup_dir, label)
            if analysis:
                all_unsupervised[label] = analysis

        # Phase B2: annotation-first analysis (primary)
        annot_dir = os.path.join(results_dir, label, "annotation")
        if os.path.isdir(annot_dir):
            annot_analysis = analyze_annotation(annot_dir, label)
            if annot_analysis:
                all_annotation[label] = annot_analysis


    # Save outputs
    analysis_dir = os.path.join(output_dir, "analysis")
    os.makedirs(analysis_dir, exist_ok=True)

    for label, analysis in all_unsupervised.items():
        out_path = os.path.join(analysis_dir, f"unsupervised_{label}.json")
        with open(out_path, "w") as f:
            json.dump(analysis, f, indent=2)
        logging.info("Saved unsupervised analysis: %s", out_path)

    for label, annot in all_annotation.items():
        out_path = os.path.join(analysis_dir, f"annotation_{label}.json")
        with open(out_path, "w") as f:
            json.dump(annot, f, indent=2)
        logging.info("Saved annotation analysis: %s", out_path)


    # Print summary
    print("\n" + "=" * 70)
    print("Expert Specialization Analysis Summary")
    print("=" * 70)

    for label in model_labels:
        print(f"\n--- {label} ---")

        if label in all_unsupervised:
            analysis = all_unsupervised[label]
            gc_div = analysis.get("gc_divergence", {})
            dinuc_dist = analysis.get("dinucleotide_distance", {})

            # Find most differentiated layer
            best_layer = max(gc_div, key=lambda k: gc_div[k]["mean_jsd"]) if gc_div else "0"
            print(f"  Unsupervised:")
            print(f"    Most differentiated layer (GC JSD): {best_layer} "
                  f"(JSD={gc_div[best_layer]['mean_jsd']:.6f})" if gc_div else "    No GC data")

            if dinuc_dist:
                best_dinuc_layer = max(dinuc_dist, key=lambda k: dinuc_dist[k]["mean_cosine_distance"])
                print(f"    Most differentiated layer (dinuc): {best_dinuc_layer} "
                      f"(cos_dist={dinuc_dist[best_dinuc_layer]['mean_cosine_distance']:.6f})")

            # Feature importance for best layer
            feat_imp = analysis.get("feature_importance", {}).get(best_layer, {})
            if feat_imp:
                ranked = sorted(feat_imp.items(), key=lambda x: x[1], reverse=True)
                print(f"    Feature ranking (layer {best_layer}): " +
                      ", ".join(f"{name}(F={f:.1f})" for name, f in ranked))

        if label in all_annotation:
            annot = all_annotation[label]
            print(f"  Annotation (n={annot['num_genomes']} genomes):")
            print(f"    Significant (layer, class) pairs at FDR<0.05: "
                  f"{annot['num_sig_lc_pairs_fdr05']}/{annot['total_lc_pairs']}")
            for cname, info in annot["best_expert_per_class"].items():
                if info is None:
                    continue
                js_str = f"{info['js_divergence_at_layer']:.3f}" if info['js_divergence_at_layer'] is not None else "n/a"
                print(f"    {cname:10s}: best E{info['expert']} @ layer {info['layer']}, "
                      f"log2 enrich={info['log2_enrichment']:+.2f}, JS={js_str}")


    print("\n" + "=" * 70)
    logging.info("Analysis complete. Results in %s/", analysis_dir)


if __name__ == "__main__":
    main()
