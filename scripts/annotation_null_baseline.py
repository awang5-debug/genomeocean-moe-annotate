#!/usr/bin/env python3
"""
Canonical null baseline for annotation-first expert routing analysis.

For each model (moe_upcycled, moe_scratch), reads the per-genome
(layer, class, expert) hard counts from
  experiments/results/main/specialization/<model>/annotation/<genome>_enrichment.tsv
and computes:

  Observed JS divergence, pooled-counts aggregation:
    Pool the per-(layer, class, expert) counts across all 5 reference genomes,
    recompute P(e|c) and P(e) from the pooled counts, and take JS(P(e|c) || P(e))
    per (layer, class). This treats the 5 reference genomes as one dataset and
    matches the aggregation used in the paper's Table 2.

  Null JS divergence, class-independent per-genome simulation:
    For each (genome, layer, class) with observed N_c tokens, draw N_trials
    independent samples of size N_null = N_c * draw_factor from the empirical
    layer marginal P(e) (that same genome's P(e)), compute JS(emp || P(e)),
    and average across the N_trials draws. Then average the resulting null JS
    across the 5 genomes at each (layer, class). This holds per-class sample
    sizes and per-genome marginals fixed, so the only variability is noise
    under the null hypothesis "routing is independent of class".

    draw_factor defaults to 1.0 so the null sample size matches the observed
    N_c, giving a faithful per-cell noise floor. Setting draw_factor > 1 would
    artificially reduce null JS variance (scales as ~1/N) and inflate
    signal/null ratios.

Reports:
  * Per-model observed and null mean JS over all 60 (layer, class) cells.
  * Per-cell signal/null ratio and the number of cells above 5x and 10x null.
  * Full 12x5 matrices for both observed and null JS.

Writes a JSON summary to
  experiments/results/main/specialization/analysis/annotation_null_baseline.json

All aggregations are deterministic given the RNG seed.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

GENOMES = [
    "bsubtilis_168",
    "ecoli_k12",
    "mtb_h37rv",
    "paeruginosa_pao1",
    "saureus_nctc8325",
]
CLASSES = ["intergenic", "CDS", "ncRNA", "tRNA", "rRNA"]
NUM_LAYERS = 12
NUM_EXPERTS = 8


def js_divergence(p: np.ndarray, q: np.ndarray, eps: float = 1e-12) -> float:
    p = np.asarray(p, dtype=float) + eps
    p = p / p.sum()
    q = np.asarray(q, dtype=float) + eps
    q = q / q.sum()
    m = 0.5 * (p + q)
    kl_pm = float(np.sum(p * np.log2(p / m)))
    kl_qm = float(np.sum(q * np.log2(q / m)))
    return 0.5 * kl_pm + 0.5 * kl_qm


def load_per_genome_counts(spec_dir: Path, model_label: str) -> np.ndarray:
    """Returns float array of shape [num_genomes, L, C, E] with hard counts."""
    counts = np.zeros((len(GENOMES), NUM_LAYERS, len(CLASSES), NUM_EXPERTS), dtype=float)
    root = spec_dir / model_label / "annotation"
    for gi, genome in enumerate(GENOMES):
        tsv = root / f"{genome}_enrichment.tsv"
        with open(tsv) as f:
            reader = csv.DictReader(f, delimiter="\t")
            for row in reader:
                L = int(row["layer"])
                cname = row["class"]
                if cname not in CLASSES:
                    continue
                ci = CLASSES.index(cname)
                e = int(row["expert"])
                counts[gi, L, ci, e] += float(row["count"])
    return counts


def pooled_observed_js(counts: np.ndarray) -> np.ndarray:
    """Observed JS[L, C] from pooled counts across genomes."""
    pooled = counts.sum(axis=0)  # [L, C, E]
    js_mat = np.full((NUM_LAYERS, len(CLASSES)), np.nan)
    for L in range(NUM_LAYERS):
        layer_tot = pooled[L].sum()
        if layer_tot == 0:
            continue
        p_e = pooled[L].sum(axis=0) / layer_tot
        for ci in range(len(CLASSES)):
            n_c = pooled[L, ci].sum()
            if n_c <= 0:
                continue
            p_e_c = pooled[L, ci] / n_c
            js_mat[L, ci] = js_divergence(p_e_c, p_e)
    return js_mat


def per_genome_null_js(
    counts: np.ndarray, draw_factor: float, n_trials: int, seed: int
) -> np.ndarray:
    """Null JS[L, C], averaged across (genome, trial)."""
    rng = np.random.default_rng(seed)
    per_g = np.full((len(GENOMES), NUM_LAYERS, len(CLASSES)), np.nan)
    for gi in range(len(GENOMES)):
        for L in range(NUM_LAYERS):
            tot = counts[gi, L].sum()
            if tot == 0:
                continue
            p_e = counts[gi, L].sum(axis=0) / tot
            for ci in range(len(CLASSES)):
                n_c = int(round(counts[gi, L, ci].sum()))
                if n_c == 0:
                    continue
                n_draw = max(1, int(round(draw_factor * n_c)))
                trials = np.empty(n_trials, dtype=float)
                for t in range(n_trials):
                    draw = rng.multinomial(n_draw, p_e)
                    emp = draw / draw.sum()
                    trials[t] = js_divergence(emp, p_e)
                per_g[gi, L, ci] = float(trials.mean())
    return np.nanmean(per_g, axis=0)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--spec-dir",
        type=Path,
        default=Path("experiments/results/main/specialization"),
    )
    parser.add_argument("--models", nargs="+", default=["moe_upcycled", "moe_scratch"])
    parser.add_argument("--draw-factor", type=float, default=1.0)
    parser.add_argument("--n-trials", type=int, default=200)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    spec_dir = args.spec_dir
    output_path = args.output or (spec_dir / "analysis" / "annotation_null_baseline.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    summary: dict = {
        "config": {
            "draw_factor": args.draw_factor,
            "n_trials": args.n_trials,
            "seed": args.seed,
            "genomes": GENOMES,
            "classes": CLASSES,
            "observed_aggregation": "pooled-counts over 5 genomes",
            "null_aggregation": "per-genome simulation, mean over (genome, trial)",
        },
        "models": {},
    }

    for model in args.models:
        counts = load_per_genome_counts(spec_dir, model)
        obs_js = pooled_observed_js(counts)
        null_js = per_genome_null_js(counts, args.draw_factor, args.n_trials, args.seed)
        ratio = obs_js / null_js

        obs_mean = float(np.nanmean(obs_js))
        null_mean = float(np.nanmean(null_js))
        gt5 = int(np.nansum(ratio > 5))
        gt10 = int(np.nansum(ratio > 10))
        gt20 = int(np.nansum(ratio > 20))
        gt50 = int(np.nansum(ratio > 50))

        print(f"\n{model}")
        print(f"  observed mean JS (pooled) : {obs_mean:.5f}")
        print(f"  null mean JS              : {null_mean:.5f}")
        print(f"  signal/null ratio         : {obs_mean / null_mean:.1f}x")
        print(f"  cells > 5x  null (of 60)  : {gt5}")
        print(f"  cells > 10x null (of 60)  : {gt10}")
        print(f"  cells > 20x null (of 60)  : {gt20}")
        print(f"  cells > 50x null (of 60)  : {gt50}")

        print("  observed JS [L][C=intergenic CDS ncRNA tRNA rRNA]:")
        for L in range(NUM_LAYERS):
            print("    L{:2d}  ".format(L) + " ".join(f"{v:.4f}" for v in obs_js[L]))
        print("  null JS:")
        for L in range(NUM_LAYERS):
            print("    L{:2d}  ".format(L) + " ".join(f"{v:.4f}" for v in null_js[L]))

        summary["models"][model] = {
            "observed_mean_js": obs_mean,
            "null_mean_js": null_mean,
            "signal_to_null_ratio": obs_mean / null_mean,
            "cells_gt_5x_null": gt5,
            "cells_gt_10x_null": gt10,
            "cells_gt_20x_null": gt20,
            "cells_gt_50x_null": gt50,
            "observed_js_matrix": obs_js.tolist(),
            "null_js_matrix": null_js.tolist(),
        }

    with open(output_path, "w") as f:
        json.dump(summary, f, indent=2)
    print(f"\nWrote {output_path}")


if __name__ == "__main__":
    main()
