#!/usr/bin/env python3
"""
Generate publication-quality figures from pilot3 evaluation results.

Reads JSON files from experiments/results/pilot3/ (and pilot2/ for baselines)
and produces PDF figures in experiments/figures/ and paper/figures/.

Usage:
    python scripts/generate_figures.py
    python scripts/generate_figures.py --pilot pilot3
"""

import argparse
import csv
import json
import logging
import os
import shutil
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import numpy as np

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Publication style
# ---------------------------------------------------------------------------
plt.rcParams.update({
    "font.size": 10,
    "font.family": "serif",
    "axes.labelsize": 11,
    "axes.titlesize": 12,
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
    "legend.fontsize": 9,
    "figure.dpi": 300,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "axes.spines.top": False,
    "axes.spines.right": False,
})

# ---------------------------------------------------------------------------
# Model registry (order, labels, colors)
# ---------------------------------------------------------------------------
MODEL_META = {
    "go_100m":      {"label": "GO-100M",       "color": "#4878CF", "params": "120M"},
    "dense_active": {"label": "Dense-Active",   "color": "#6ACC65", "params": "205M"},
    "go_500m":      {"label": "GO-500M",        "color": "#B8860B", "params": "500M"},
    "moe_upcycled": {"label": "MoE-Upcycled",   "color": "#D65F5F", "params": "205M active / 714M total"},
    "moe_scratch":  {"label": "MoE-Scratch",    "color": "#B47CC7", "params": "205M active / 714M total"},
}

# Display order used in most figures
DISPLAY_ORDER = ["go_100m", "dense_active", "go_500m", "moe_upcycled", "moe_scratch"]


def _color(key):
    return MODEL_META[key]["color"]


def _label(key):
    return MODEL_META[key]["label"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def load_json(path: str) -> dict | None:
    """Load a JSON file, returning None on failure."""
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        log.warning("Could not load %s: %s", path, e)
        return None


def save_figure(fig, figures_dir: str, name: str):
    """Save figure and close it."""
    out = os.path.join(figures_dir, name)
    fig.savefig(out)
    plt.close(fig)
    log.info("Saved %s", out)


# ---------------------------------------------------------------------------
# Figure 1: Training dynamics (val_loss vs step)
# ---------------------------------------------------------------------------
def fig_training_dynamics(pilot_dir: str, pilot2_dir: str, figures_dir: str):
    """Line plot of validation loss vs training step for MoE models with GO baselines."""
    data = load_json(os.path.join(pilot_dir, "training_dynamics.json"))
    if data is None:
        log.warning("No training_dynamics.json found, skipping training_dynamics")
        return

    # Reference lines: GO dense model final val losses
    ref_lines = {
        "GO-100M": 5.856,
        "GO-500M": 5.732,
        "GO-4B":   5.437,
    }

    # Try to load GO-100M val loss from pilot2 data
    d100 = load_json(os.path.join(pilot2_dir, "val_loss", "dense_100m.json"))
    if d100 and "val_loss" in d100:
        ref_lines["GO-100M"] = d100["val_loss"]

    fig, ax = plt.subplots(figsize=(7, 3.5))

    # Plot each MoE model
    for model_key in ["moe_upcycled", "moe_scratch"]:
        entries = data.get(model_key, [])
        if not entries:
            log.warning("No data for %s in training_dynamics.json", model_key)
            continue

        # Filter to entries that have val_loss
        entries = [e for e in entries if "val_loss" in e]
        if not entries:
            continue

        steps = np.array([e["step"] for e in entries])
        vals = np.array([e["val_loss"] for e in entries])

        # Subsample to ~500 points max for cleaner rendering
        stride = max(1, len(steps) // 500)
        idx = list(range(0, len(steps), stride))
        if idx[-1] != len(steps) - 1:
            idx.append(len(steps) - 1)

        ax.plot(
            steps[idx], vals[idx],
            color=_color(model_key),
            label=_label(model_key),
            linewidth=1.3,
        )

    # Reference horizontal lines for GO dense models
    ref_gray_styles = [
        ("GO-100M", "dotted"),
        ("GO-500M", "dashed"),
        ("GO-4B",   "dashdot"),
    ]
    for ref_label, lstyle in ref_gray_styles:
        val = ref_lines[ref_label]
        ax.axhline(
            y=val, color="gray", linestyle=lstyle, linewidth=0.9, alpha=0.7,
        )
        # Place label at the right edge
        ax.text(
            ax.get_xlim()[1] if ax.get_xlim()[1] > 0 else 50000,
            val, f"  {ref_label} ({val:.3f})",
            va="center", ha="left", fontsize=7, color="gray",
        )

    ax.set_xlabel("Training Step")
    ax.set_ylabel("Validation Loss")
    ax.legend(loc="upper right", fontsize=9)
    ax.grid(True, alpha=0.15)

    # Adjust x-limits so reference labels are visible
    xlim = ax.get_xlim()
    ax.set_xlim(xlim[0], xlim[1] * 1.18)

    plt.tight_layout()
    save_figure(fig, figures_dir, "training_dynamics.pdf")


# ---------------------------------------------------------------------------
# Figure 2: Validation loss comparison (horizontal bar chart)
# ---------------------------------------------------------------------------
def fig_val_loss(pilot_dir: str, pilot2_dir: str, figures_dir: str):
    """Horizontal bar chart of validation loss across all models."""
    # Collect val_loss values
    losses = {}

    # Hardcoded: GO-4B
    losses["go_4b"] = {"val_loss": 5.437, "active_params": "4B"}

    # pilot3 val_loss_hf
    for fname, key in [
        ("moe_upcycled_hf.json", "moe_upcycled"),
        ("moe_scratch_hf.json", "moe_scratch"),
        ("dense_active_hf.json", "dense_active"),
    ]:
        d = load_json(os.path.join(pilot_dir, "val_loss_hf", fname))
        if d:
            losses[key] = {"val_loss": d["val_loss"], "active_params": MODEL_META[key]["params"]}

    # pilot2 baselines
    d = load_json(os.path.join(pilot2_dir, "val_loss", "dense_100m.json"))
    if d:
        losses["go_100m"] = {"val_loss": d["val_loss"], "active_params": "120M"}

    # GO-500M hardcoded from pilot2
    losses["go_500m"] = {"val_loss": 5.732, "active_params": "500M"}

    if not losses:
        log.warning("No val_loss data found, skipping val_loss_comparison")
        return

    # Sort by ascending loss (best at top for horizontal bar)
    sorted_keys = sorted(losses.keys(), key=lambda k: losses[k]["val_loss"])

    labels_map = {
        "go_4b": "GO-4B",
        "go_100m": "GO-100M",
        "go_500m": "GO-500M",
        "dense_active": "Dense-Active",
        "moe_upcycled": "MoE-Upcycled",
        "moe_scratch": "MoE-Scratch",
    }
    colors_map = {
        "go_4b": "#2F4F4F",
        "go_100m": "#4878CF",
        "go_500m": "#B8860B",
        "dense_active": "#6ACC65",
        "moe_upcycled": "#D65F5F",
        "moe_scratch": "#B47CC7",
    }

    fig, ax = plt.subplots(figsize=(7, 3.0))
    y = np.arange(len(sorted_keys))
    vals = [losses[k]["val_loss"] for k in sorted_keys]
    colors = [colors_map.get(k, "#888888") for k in sorted_keys]
    ylabels = [labels_map.get(k, k) for k in sorted_keys]

    bars = ax.barh(y, vals, height=0.6, color=colors, edgecolor="black", linewidth=0.6)

    # Annotate each bar with val_loss value and active params
    for i, (bar, k) in enumerate(zip(bars, sorted_keys)):
        vl = losses[k]["val_loss"]
        ap = losses[k]["active_params"]
        ax.text(
            bar.get_width() + 0.01, bar.get_y() + bar.get_height() / 2,
            f"{vl:.3f}  ({ap})",
            ha="left", va="center", fontsize=8,
        )

    ax.set_yticks(y)
    ax.set_yticklabels(ylabels)
    ax.set_xlabel("Validation Loss (Cross-Entropy)")

    # Set x range
    xmin = min(vals) - 0.15
    xmax = max(vals) + 0.45
    ax.set_xlim(xmin, xmax)
    ax.invert_yaxis()  # best (lowest) at top

    plt.tight_layout()
    save_figure(fig, figures_dir, "val_loss_comparison.pdf")


# ---------------------------------------------------------------------------
# Figure 2: Throughput comparison (bar chart)
# ---------------------------------------------------------------------------
def fig_throughput(pilot_dir: str, figures_dir: str):
    """Bar chart of tokens/sec with error bars and parameter annotations."""
    data = {}
    for model_key in DISPLAY_ORDER:
        d = load_json(os.path.join(pilot_dir, "throughput_all", f"{model_key}.json"))
        if d:
            data[model_key] = d

    if not data:
        log.warning("No throughput data found, skipping throughput_comparison")
        return

    models = [m for m in DISPLAY_ORDER if m in data]
    fig, ax = plt.subplots(figsize=(7, 3.5))
    x = np.arange(len(models))

    throughputs = [data[m]["throughput_tokens_per_sec"] for m in models]
    stds = [data[m].get("throughput_std", 0) for m in models]
    colors = [_color(m) for m in models]

    bars = ax.bar(
        x, throughputs, width=0.6,
        color=colors, edgecolor="black", linewidth=0.6,
        yerr=stds, capsize=4, error_kw={"linewidth": 1},
    )

    ax.set_ylabel("Throughput (tokens/sec)")
    ax.set_xticks(x)
    ax.set_xticklabels([_label(m) for m in models])

    # Annotate bars with params
    for bar, m, val in zip(bars, models, throughputs):
        d = data[m]
        total = d.get("total_params_M", 0)
        active = d.get("active_params_M", total)
        if total == active:
            param_str = f"{total:.0f}M"
        else:
            param_str = f"{active:.0f}M / {total:.0f}M"
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + max(stds) * 1.5 + max(throughputs) * 0.01,
            f"{val:,.0f}\n({param_str})",
            ha="center", va="bottom", fontsize=7, linespacing=1.2,
        )

    ax.set_ylim(0, max(throughputs) * 1.25)
    plt.tight_layout()
    save_figure(fig, figures_dir, "throughput_comparison.pdf")


# ---------------------------------------------------------------------------
# Figure 3: Downstream comparison (grouped bar chart)
# ---------------------------------------------------------------------------
def fig_downstream(pilot_dir: str, pilot2_dir: str, figures_dir: str):
    """Grouped bar chart of MCC per task across models."""
    tasks = ["prom_300_all", "splice", "H3K4me3", "covid"]
    task_labels = {"prom_300_all": "Promoter", "splice": "Splice", "H3K4me3": "H3K4me3", "covid": "COVID"}
    models_order = ["go_100m", "go_500m", "moe_upcycled", "moe_scratch"]

    # Load data
    mcc = {}  # model -> task -> mcc
    for key, src_dir, fname in [
        ("go_100m", pilot2_dir, "downstream/go_100m.json"),
        ("go_500m", pilot2_dir, "downstream/go_500m.json"),
        ("moe_upcycled", pilot_dir, "downstream/moe_upcycled.json"),
        ("moe_scratch", pilot_dir, "downstream/moe_scratch.json"),
    ]:
        d = load_json(os.path.join(src_dir, fname))
        if d and "tasks" in d:
            mcc[key] = {t: d["tasks"][t]["mcc"] for t in tasks if t in d["tasks"]}

    if not mcc:
        log.warning("No downstream data found, skipping downstream_comparison")
        return

    models = [m for m in models_order if m in mcc]
    n_tasks = len(tasks)
    n_models = len(models)

    fig, ax = plt.subplots(figsize=(7, 3.5))
    width = 0.8 / n_models
    x = np.arange(n_tasks)

    for i, m in enumerate(models):
        offset = (i - (n_models - 1) / 2) * width
        vals = [mcc[m].get(t, 0) for t in tasks]
        ax.bar(
            x + offset, vals, width=width,
            color=_color(m), edgecolor="black", linewidth=0.5,
            label=_label(m),
        )
        # Annotate each bar
        for xi, v in zip(x + offset, vals):
            ax.text(xi, v + 0.008, f"{v:.3f}", ha="center", va="bottom", fontsize=6, rotation=45)

    ax.set_ylabel("MCC")
    ax.set_xticks(x)
    ax.set_xticklabels([task_labels[t] for t in tasks])
    ax.set_ylim(0, max(max(mcc[m].get(t, 0) for t in tasks) for m in models) * 1.18)
    ax.legend(loc="upper right", fontsize=8, ncol=2)

    # Mean MCC lines
    for m in models:
        mean_mcc = np.mean([mcc[m].get(t, 0) for t in tasks])
        log.info("%s mean MCC: %.4f", _label(m), mean_mcc)

    plt.tight_layout()
    save_figure(fig, figures_dir, "downstream_comparison.pdf")


# ---------------------------------------------------------------------------
# Figure 4: Propose-fold comparison (grouped bar chart)
# ---------------------------------------------------------------------------
def fig_propose_fold(pilot_dir: str, pilot2_dir: str, figures_dir: str):
    """Grouped bar chart of mean pLDDT and coding density."""
    models_order = ["natural_genome", "go_100m", "go_500m", "moe_upcycled", "moe_scratch", "random_dna"]
    model_labels = {
        "natural_genome": "Natural",
        "go_100m": "GO-100M",
        "go_500m": "GO-500M",
        "moe_upcycled": "MoE-Upcycled",
        "moe_scratch": "MoE-Scratch",
        "random_dna": "Random DNA",
    }
    model_colors = {
        "natural_genome": "#808080",
        "go_100m": "#4878CF",
        "go_500m": "#B8860B",
        "moe_upcycled": "#D65F5F",
        "moe_scratch": "#B47CC7",
        "random_dna": "#A9A9A9",
    }

    # Collect results
    results = {}

    # pilot3 models
    for fname, model_key in [
        ("moe_upcycled.json", "moe_upcycled"),
        ("moe_scratch.json", "moe_scratch"),
    ]:
        d = load_json(os.path.join(pilot_dir, "propose_fold", fname))
        if d and "results" in d:
            r = d["results"]
            # Model's own results
            for rk in r:
                if rk == "random_dna":
                    results["random_dna"] = r[rk]
                elif rk == "natural_genome":
                    results["natural_genome"] = r[rk]
                elif model_key in rk or rk == model_key:
                    results[model_key] = r[rk]

    # pilot2 baselines
    for fname, model_key in [
        ("go_100m.json", "go_100m"),
        ("go_500m.json", "go_500m"),
    ]:
        d = load_json(os.path.join(pilot2_dir, "propose_fold", fname))
        if d and "results" in d:
            r = d["results"]
            for rk in r:
                if rk == "random_dna" and "random_dna" not in results:
                    results["random_dna"] = r[rk]
                elif rk == "natural_genome" and "natural_genome" not in results:
                    results["natural_genome"] = r[rk]
                elif model_key in rk or rk == model_key:
                    results[model_key] = r[rk]

    if not results:
        log.warning("No propose_fold data found, skipping propose_fold_comparison")
        return

    models = [m for m in models_order if m in results]
    n_models = len(models)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7, 3.5))

    # Panel 1: Mean pLDDT
    x = np.arange(n_models)
    plddts = [results[m].get("mean_plddt", 0) for m in models]
    colors = [model_colors.get(m, "#888888") for m in models]
    bars1 = ax1.bar(x, plddts, width=0.6, color=colors, edgecolor="black", linewidth=0.5)
    ax1.set_ylabel("Mean pLDDT")
    ax1.set_xticks(x)
    ax1.set_xticklabels([model_labels[m] for m in models], rotation=30, ha="right", fontsize=8)
    for bar, v in zip(bars1, plddts):
        if v > 0:
            ax1.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.5,
                     f"{v:.1f}", ha="center", va="bottom", fontsize=7)
    ax1.set_ylim(0, max(plddts) * 1.15)
    ax1.set_title("Mean pLDDT")

    # Panel 2: Coding density
    densities = [results[m].get("coding_density", 0) for m in models]
    bars2 = ax2.bar(x, densities, width=0.6, color=colors, edgecolor="black", linewidth=0.5)
    ax2.set_ylabel("Coding Density")
    ax2.set_xticks(x)
    ax2.set_xticklabels([model_labels[m] for m in models], rotation=30, ha="right", fontsize=8)
    for bar, v in zip(bars2, densities):
        if v > 0:
            ax2.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.01,
                     f"{v:.2f}", ha="center", va="bottom", fontsize=7)
    ax2.set_ylim(0, 1.12)
    ax2.set_title("Coding Density")

    plt.tight_layout()
    save_figure(fig, figures_dir, "propose_fold_comparison.pdf")


# ---------------------------------------------------------------------------
# Figure 5: Expert GC profiles
# ---------------------------------------------------------------------------
def _find_most_gc_differentiated_layer(gc_data: dict) -> str:
    """Return the layer key with highest inter-expert variance in GC mean."""
    gc_dists = gc_data.get("gc_distributions", {})
    best_layer, best_score = "0", 0.0
    for layer_key, expert_gc in gc_dists.items():
        means = []
        for e in range(8):
            entry = expert_gc.get(str(e), {})
            if "mean" in entry:
                means.append(entry["mean"])
        if len(means) >= 2:
            score = float(np.std(means))
            if score > best_score:
                best_score = score
                best_layer = layer_key
    return best_layer


def fig_expert_gc_profiles(pilot_dir: str, figures_dir: str):
    """Two panels: overlapping GC density curves per expert at the most differentiated layer."""
    models = {"moe_upcycled": "MoE-Upcycled", "moe_scratch": "MoE-Scratch"}
    panels = {}

    for model_key, model_label in models.items():
        gc_path = os.path.join(
            pilot_dir, "specialization", model_key, "unsupervised",
            "expert_gc_distributions.json",
        )
        d = load_json(gc_path)
        if d:
            panels[model_label] = d

    if not panels:
        log.warning("No GC distribution data found, skipping expert_gc_profiles")
        return

    n_panels = len(panels)
    fig, axes = plt.subplots(1, n_panels, figsize=(3.5 * n_panels, 3.0))
    if n_panels == 1:
        axes = [axes]

    expert_cmap = plt.cm.Set2(np.linspace(0, 1, 8))

    for ax, (model_label, data) in zip(axes, panels.items()):
        best_layer = _find_most_gc_differentiated_layer(data)
        gc_dists = data.get("gc_distributions", {}).get(best_layer, {})

        for e in range(8):
            hist = gc_dists.get(str(e), {}).get("histogram")
            if hist is None:
                continue
            hist = np.array(hist, dtype=np.float64)
            total = hist.sum()
            if total > 0:
                hist = hist / total  # normalize to density
            bin_centers = np.linspace(0.025, 0.975, len(hist))
            ax.plot(bin_centers, hist, color=expert_cmap[e], label=f"E{e}", linewidth=1.2)

        ax.set_xlabel("GC Content")
        ax.set_ylabel("Density")
        ax.set_title(f"{model_label} (Layer {best_layer})")
        ax.legend(fontsize=7, ncol=2, loc="upper right")

    plt.tight_layout()
    save_figure(fig, figures_dir, "expert_gc_profiles.pdf")


# ---------------------------------------------------------------------------
# Figure 6: Expert co-selection heatmap
# ---------------------------------------------------------------------------
def fig_expert_coselection_heatmap(pilot_dir: str, figures_dir: str):
    """8x8 co-selection frequency heatmaps for both models."""
    models = {"moe_upcycled": "MoE-Upcycled", "moe_scratch": "MoE-Scratch"}
    panels = {}

    for model_key, model_label in models.items():
        cosel_path = os.path.join(
            pilot_dir, "specialization", model_key, "unsupervised",
            "expert_coselection_matrices.json",
        )
        d = load_json(cosel_path)
        if d:
            panels[model_label] = (model_key, d)

    if not panels:
        log.warning("No co-selection data found, skipping expert_coselection_heatmap")
        return

    # Determine best layer per model using GC variance
    best_layers = {}
    for model_label, (model_key, _cosel_data) in panels.items():
        gc_path = os.path.join(
            pilot_dir, "specialization", model_key, "unsupervised",
            "expert_gc_distributions.json",
        )
        gc_data = load_json(gc_path)
        if gc_data:
            best_layers[model_label] = _find_most_gc_differentiated_layer(gc_data)
        else:
            best_layers[model_label] = "9"  # default

    n_panels = len(panels)
    fig, axes = plt.subplots(1, n_panels, figsize=(3.8 * n_panels + 0.8, 3.5))
    if n_panels == 1:
        axes = [axes]

    im = None
    for ax, (model_label, (_mk, data)) in zip(axes, panels.items()):
        cosel = data.get("coselection_matrices", {})
        target_layer = best_layers.get(model_label, "9")
        # Fallback if target layer not present
        if target_layer not in cosel:
            target_layer = next(iter(cosel), "0")

        mat = np.array(cosel.get(target_layer, np.zeros((8, 8))), dtype=np.float64)
        total = mat.sum()
        if total > 0:
            mat = mat / total  # normalize to frequencies

        im = ax.imshow(mat, cmap="YlOrRd", aspect="equal")
        for i in range(8):
            for j in range(8):
                val = mat[i, j]
                color = "white" if val > mat.max() * 0.6 else "black"
                ax.text(j, i, f"{val:.3f}", ha="center", va="center", fontsize=6, color=color)

        ax.set_xlabel("Expert (slot 2)")
        ax.set_ylabel("Expert (slot 1)")
        ax.set_xticks(range(8))
        ax.set_yticks(range(8))
        ax.set_xticklabels([f"E{i}" for i in range(8)], fontsize=8)
        ax.set_yticklabels([f"E{i}" for i in range(8)], fontsize=8)
        ax.set_title(f"{model_label} (Layer {target_layer})")

    if im is not None:
        fig.subplots_adjust(right=0.87, wspace=0.30)
        cbar_ax = fig.add_axes([0.89, 0.15, 0.02, 0.7])
        cbar = fig.colorbar(im, cax=cbar_ax)
        cbar.set_label("Co-selection Frequency")

    save_figure(fig, figures_dir, "expert_coselection_heatmap.pdf")


# ---------------------------------------------------------------------------
# Figure 7: Annotation enrichment heatmap
# ---------------------------------------------------------------------------
def fig_annotation_enrichment(pilot_dir: str, figures_dir: str):
    """Heatmap of enrichment ratio (expert_frac / baseline_frac) per expert x annotation type.

    For each model, find the layer with highest non-coding enrichment, average
    across genomes, and plot experts (Y) vs annotation types (X).
    """
    models = {"moe_upcycled": "MoE-Upcycled", "moe_scratch": "MoE-Scratch"}
    annotation_types = ["CDS", "rRNA", "tRNA", "intergenic"]
    frac_keys = ["CDS_frac", "rRNA_frac", "tRNA_frac", "intergenic_frac"]
    panels = {}

    for model_key, model_label in models.items():
        crossref_path = os.path.join(
            pilot_dir, "annotation_crossref", model_key, "crossref_summary.json",
        )
        d = load_json(crossref_path)
        if d:
            panels[model_label] = d

    if not panels:
        log.warning("No annotation crossref data found, skipping annotation_enrichment")
        return

    n_panels = len(panels)
    fig, axes = plt.subplots(1, n_panels, figsize=(4.0 * n_panels + 0.8, 3.5))
    if n_panels == 1:
        axes = [axes]

    im = None
    for ax, (model_label, data) in zip(axes, panels.items()):
        genomes = list(data.keys())
        # Collect all layers
        all_layers = set()
        for genome in genomes:
            all_layers.update(data[genome].get("layers", {}).keys())
        all_layers = sorted(all_layers, key=lambda x: int(x.replace("layer ", "").replace("layer", "")))

        # For each layer, compute average enrichment across genomes
        # Then pick the layer with highest max rRNA enrichment
        best_layer = all_layers[0] if all_layers else "9"
        best_max_rrna = 0

        layer_enrichments = {}
        for layer in all_layers:
            # enrichment matrix: (8 experts, 4 annotation types)
            enrichment_sum = np.zeros((8, len(annotation_types)))
            count = 0
            for genome in genomes:
                baseline = data[genome].get("baseline", {})
                expert_table = data[genome].get("layers", {}).get(layer, {}).get("expert_table", [])
                if not expert_table or not baseline:
                    continue
                count += 1
                for expert_entry in expert_table:
                    eidx = expert_entry["expert"]
                    if eidx >= 8:
                        continue
                    for j, fk in enumerate(frac_keys):
                        expert_val = expert_entry.get(fk, 0)
                        baseline_val = baseline.get(fk, 0)
                        if baseline_val > 0:
                            enrichment_sum[eidx, j] += expert_val / baseline_val
                        else:
                            enrichment_sum[eidx, j] += 1.0  # no enrichment if baseline is 0

            if count > 0:
                enrichment_avg = enrichment_sum / count
                layer_enrichments[layer] = enrichment_avg
                # Check rRNA column (index 1)
                max_rrna = enrichment_avg[:, 1].max()
                if max_rrna > best_max_rrna:
                    best_max_rrna = max_rrna
                    best_layer = layer

        if best_layer not in layer_enrichments:
            log.warning("No enrichment data for %s, skipping panel", model_label)
            continue

        enrichment = layer_enrichments[best_layer]

        # Use log2 scale for better visualization, clip to avoid log(0)
        enrichment_log2 = np.log2(np.clip(enrichment, 1e-3, None))

        vmax = max(abs(enrichment_log2.min()), abs(enrichment_log2.max()), 3)
        im = ax.imshow(enrichment_log2, cmap="RdBu_r", aspect="auto", vmin=-vmax, vmax=vmax)

        for i in range(enrichment_log2.shape[0]):
            for j in range(enrichment_log2.shape[1]):
                val = enrichment[i, j]  # show raw ratio
                color = "white" if abs(enrichment_log2[i, j]) > vmax * 0.6 else "black"
                ax.text(j, i, f"{val:.1f}", ha="center", va="center", fontsize=7, color=color)

        ax.set_xlabel("Annotation Type")
        ax.set_ylabel("Expert")
        ax.set_xticks(range(len(annotation_types)))
        ax.set_xticklabels(annotation_types, fontsize=9)
        ax.set_yticks(range(8))
        ax.set_yticklabels([f"E{i}" for i in range(8)])
        layer_num = best_layer.replace("layer ", "").replace("layer", "")
        ax.set_title(f"{model_label} (Layer {layer_num})")

    if im is not None:
        fig.subplots_adjust(right=0.85, wspace=0.35)
        cbar_ax = fig.add_axes([0.87, 0.15, 0.02, 0.7])
        cbar = fig.colorbar(im, cax=cbar_ax)
        cbar.set_label("log$_2$(enrichment ratio)")

    save_figure(fig, figures_dir, "annotation_enrichment.pdf")


# ---------------------------------------------------------------------------
# Figure 8: Annotation by layer (max rRNA enrichment across layers)
# ---------------------------------------------------------------------------
def fig_annotation_by_layer(pilot_dir: str, figures_dir: str):
    """Line plot of max rRNA enrichment across layers for both models."""
    models = {"moe_upcycled": "MoE-Upcycled", "moe_scratch": "MoE-Scratch"}
    model_data = {}

    for model_key, model_label in models.items():
        crossref_path = os.path.join(
            pilot_dir, "annotation_crossref", model_key, "crossref_summary.json",
        )
        d = load_json(crossref_path)
        if d:
            model_data[model_label] = (model_key, d)

    if not model_data:
        log.warning("No annotation crossref data found, skipping annotation_by_layer")
        return

    fig, ax = plt.subplots(figsize=(3.5, 3.0))

    moe_colors = {"MoE-Upcycled": _color("moe_upcycled"), "MoE-Scratch": _color("moe_scratch")}
    moe_styles = {"MoE-Upcycled": "-", "MoE-Scratch": "--"}
    moe_markers = {"MoE-Upcycled": "o", "MoE-Scratch": "s"}

    for model_label, (model_key, data) in model_data.items():
        genomes = list(data.keys())
        # Collect all layers
        all_layers = set()
        for genome in genomes:
            all_layers.update(data[genome].get("layers", {}).keys())
        all_layers = sorted(all_layers, key=lambda x: int(x.replace("layer ", "").replace("layer", "")))

        layer_nums = []
        max_rrna_enrichments = []

        for layer in all_layers:
            max_rrna = 0.0
            for genome in genomes:
                baseline = data[genome].get("baseline", {})
                expert_table = data[genome].get("layers", {}).get(layer, {}).get("expert_table", [])
                baseline_rrna = baseline.get("rRNA_frac", 0)
                if not expert_table or baseline_rrna <= 0:
                    continue
                for expert_entry in expert_table:
                    expert_rrna = expert_entry.get("rRNA_frac", 0)
                    ratio = expert_rrna / baseline_rrna
                    if ratio > max_rrna:
                        max_rrna = ratio

            layer_num = int(layer.replace("layer ", "").replace("layer", ""))
            layer_nums.append(layer_num)
            max_rrna_enrichments.append(max_rrna)

        ax.plot(
            layer_nums, max_rrna_enrichments,
            color=moe_colors[model_label],
            linestyle=moe_styles[model_label],
            marker=moe_markers[model_label],
            markersize=5,
            label=model_label,
            linewidth=1.5,
        )

    ax.set_xlabel("Layer")
    ax.set_ylabel("Max rRNA Enrichment\n(expert / baseline)")
    ax.set_title("rRNA Detection by Layer")
    ax.legend(fontsize=8)
    ax.axhline(y=1.0, color="gray", linestyle=":", linewidth=0.8, alpha=0.5)
    ax.grid(True, alpha=0.2)

    plt.tight_layout()
    save_figure(fig, figures_dir, "annotation_by_layer.pdf")


# ---------------------------------------------------------------------------
# Figure 9: Expert segment map (genome ideogram colored by dominant expert)
# ---------------------------------------------------------------------------
def fig_expert_segment_map(pilot_dir: str, figures_dir: str, layer: int = 9):
    """Genome map for E. coli K-12 colored by dominant expert assignment.

    Two rows (MoE-Upcycled and MoE-Scratch), each showing a horizontal bar
    of the genome with segments colored by the dominant expert.
    """
    models = [
        ("moe_upcycled", "MoE-Upcycled"),
        ("moe_scratch", "MoE-Scratch"),
    ]

    expert_cmap = plt.cm.Set2(np.linspace(0, 1, 8))

    # Load segment data for each model
    model_segments = {}
    for model_key, model_label in models:
        tsv_path = os.path.join(
            pilot_dir, "specialization", model_key, "discovery",
            f"ecoli_k12_layer{layer}_segments.tsv",
        )
        if not os.path.isfile(tsv_path):
            log.warning("Segment file not found: %s", tsv_path)
            continue

        segments = []
        with open(tsv_path, newline="") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for row in reader:
                segments.append({
                    "start_bp": int(row["start_bp"]),
                    "end_bp": int(row["end_bp"]),
                    "dominant_expert": int(row["dominant_expert"]),
                    "dominant_share": float(row["dominant_share"]),
                })
        if segments:
            model_segments[model_label] = segments

    if not model_segments:
        log.warning("No segment data found, skipping expert_segment_map")
        return

    n_models = len(model_segments)
    fig, axes = plt.subplots(n_models, 1, figsize=(7, 2.5), squeeze=False)

    for idx, (model_label, segments) in enumerate(model_segments.items()):
        ax = axes[idx, 0]

        # Determine genome length from max end_bp
        genome_len = max(seg["end_bp"] for seg in segments)

        for seg in segments:
            start = seg["start_bp"]
            width = seg["end_bp"] - seg["start_bp"]
            expert = seg["dominant_expert"]
            share = seg["dominant_share"]
            # Map dominant_share to alpha: range [0.4, 1.0]
            alpha = 0.4 + 0.6 * min(max(share, 0.0), 1.0)
            color = expert_cmap[expert]
            ax.barh(
                0, width / 1e6, left=start / 1e6, height=0.6,
                color=color, alpha=alpha, linewidth=0, edgecolor="none",
            )

        ax.set_xlim(0, genome_len / 1e6)
        ax.set_ylim(-0.5, 0.5)
        ax.set_yticks([0])
        ax.set_yticklabels([model_label], fontsize=9)
        ax.tick_params(axis="y", length=0)

        # Only show x-axis label on the bottom panel
        if idx == n_models - 1:
            ax.set_xlabel("Genomic Position (Mbp)")
        else:
            ax.set_xticklabels([])

        # Remove top/right spines (already global), also remove left spine
        ax.spines["left"].set_visible(False)

    # Add expert legend
    from matplotlib.patches import Patch
    legend_handles = [
        Patch(facecolor=expert_cmap[e], edgecolor="gray", linewidth=0.5, label=f"E{e}")
        for e in range(8)
    ]
    fig.legend(
        handles=legend_handles, loc="upper center",
        ncol=8, fontsize=8, frameon=False,
        bbox_to_anchor=(0.5, 1.02),
    )

    fig.suptitle(f"E. coli K-12 Expert Assignment (Layer {layer})", fontsize=11, y=1.08)
    plt.tight_layout()
    save_figure(fig, figures_dir, "expert_segment_map.pdf")


# ---------------------------------------------------------------------------
# Figure 10: Expert differentiation by layer
# ---------------------------------------------------------------------------
def fig_expert_differentiation_by_layer(pilot_dir: str, figures_dir: str):
    """Line plot of inter-expert GC std dev across layers for both MoE models."""
    models = {"moe_upcycled": "MoE-Upcycled", "moe_scratch": "MoE-Scratch"}
    model_data = {}

    for model_key, model_label in models.items():
        gc_path = os.path.join(
            pilot_dir, "specialization", model_key, "unsupervised",
            "expert_gc_distributions.json",
        )
        d = load_json(gc_path)
        if d:
            model_data[model_label] = (model_key, d)

    if not model_data:
        log.warning("No GC distribution data found, skipping expert_differentiation_by_layer")
        return

    fig, ax = plt.subplots(figsize=(3.5, 3.0))

    moe_colors = {"MoE-Upcycled": _color("moe_upcycled"), "MoE-Scratch": _color("moe_scratch")}
    moe_styles = {"MoE-Upcycled": "-", "MoE-Scratch": "--"}
    moe_markers = {"MoE-Upcycled": "o", "MoE-Scratch": "s"}

    for model_label, (model_key, data) in model_data.items():
        gc_dists = data.get("gc_distributions", {})
        layer_nums = []
        gc_stds = []

        for layer_key in sorted(gc_dists.keys(), key=lambda x: int(x)):
            expert_gc = gc_dists[layer_key]
            means = []
            for e in range(8):
                entry = expert_gc.get(str(e), {})
                if "mean" in entry:
                    means.append(entry["mean"])
            if len(means) >= 2:
                layer_nums.append(int(layer_key))
                gc_stds.append(float(np.std(means)))

        ax.plot(
            layer_nums, gc_stds,
            color=moe_colors[model_label],
            linestyle=moe_styles[model_label],
            marker=moe_markers[model_label],
            markersize=5,
            label=model_label,
            linewidth=1.5,
        )

    ax.set_xlabel("Layer")
    ax.set_ylabel("Inter-Expert GC Std. Dev.")
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.2)

    plt.tight_layout()
    save_figure(fig, figures_dir, "expert_differentiation_by_layer.pdf")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Generate publication figures from pilot results")
    parser.add_argument(
        "--pilot", type=str, default="pilot3",
        help="Pilot name (default: pilot3). Results read from experiments/results/<pilot>/",
    )
    parser.add_argument(
        "--figures-dir", type=str, default="experiments/figures",
        help="Output directory for figures (default: experiments/figures)",
    )
    parser.add_argument(
        "--paper-figures-dir", type=str, default="paper/figures",
        help="Also copy figures here for Overleaf/LaTeX",
    )
    args = parser.parse_args()

    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    pilot_dir = os.path.join(base, "experiments", "results", args.pilot)
    pilot2_dir = os.path.join(base, "experiments", "results", "pilot2")
    figures_dir = os.path.join(base, args.figures_dir, args.pilot)
    paper_dir = os.path.join(base, args.paper_figures_dir)

    os.makedirs(figures_dir, exist_ok=True)
    os.makedirs(paper_dir, exist_ok=True)

    log.info("Pilot directory: %s", pilot_dir)
    log.info("Pilot2 baseline directory: %s", pilot2_dir)
    log.info("Figures output: %s", figures_dir)

    # --- Generate all figures ---
    log.info("--- Figure 1: Training dynamics ---")
    fig_training_dynamics(pilot_dir, pilot2_dir, figures_dir)

    log.info("--- Figure 2: Validation loss comparison ---")
    fig_val_loss(pilot_dir, pilot2_dir, figures_dir)

    log.info("--- Figure 3: Throughput comparison ---")
    fig_throughput(pilot_dir, figures_dir)

    log.info("--- Figure 4: Downstream comparison ---")
    fig_downstream(pilot_dir, pilot2_dir, figures_dir)

    log.info("--- Figure 5: Propose-fold comparison ---")
    fig_propose_fold(pilot_dir, pilot2_dir, figures_dir)

    log.info("--- Figure 6: Expert GC profiles ---")
    fig_expert_gc_profiles(pilot_dir, figures_dir)

    log.info("--- Figure 7: Expert co-selection heatmap ---")
    fig_expert_coselection_heatmap(pilot_dir, figures_dir)

    log.info("--- Figure 8: Annotation enrichment heatmap ---")
    fig_annotation_enrichment(pilot_dir, figures_dir)

    log.info("--- Figure 9: Annotation by layer ---")
    fig_annotation_by_layer(pilot_dir, figures_dir)

    log.info("--- Figure 10: Expert segment map ---")
    fig_expert_segment_map(pilot_dir, figures_dir)

    log.info("--- Figure 11: Expert differentiation by layer ---")
    fig_expert_differentiation_by_layer(pilot_dir, figures_dir)

    # --- Copy all generated PDFs to paper/figures/ ---
    for pdf in Path(figures_dir).glob("*.pdf"):
        dest = os.path.join(paper_dir, pdf.name)
        shutil.copy2(pdf, dest)
        log.info("Copied to %s", dest)

    log.info("Done. Figures saved to %s/ and %s/", figures_dir, paper_dir)


if __name__ == "__main__":
    main()
