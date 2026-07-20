#!/usr/bin/env python3
"""Poster figures: paper-style result plots + schematic background/next-step figures."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import numpy as np

OUT = Path(__file__).resolve().parent / "poster_assets"
REPO = Path(__file__).resolve().parent.parent
OUT.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Helvetica", "Arial"],
    "font.size": 10.5,
    "axes.linewidth": 1.0,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.labelsize": 10.5,
    "xtick.labelsize": 9.5,
    "ytick.labelsize": 9.5,
    "legend.fontsize": 9.5,
    "figure.dpi": 150,
    "savefig.dpi": 240,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.15,
})

MOE = "#1F4E5F"
COMP = "#8A9BA8"
DIAMOND = "#2B6E4F"
WARN = "#B85C38"
BOTH = "#4A6FA5"
NEITHER = "#C5CAD0"
GRID = "#EEF1F4"
BOX_BG = "#F7F9FB"
BOX_EDGE = "#5A6B78"
ARROW = "#6B7C88"


def _grid_y(ax):
    ax.yaxis.grid(True, color=GRID, lw=0.85, zorder=0)
    ax.set_axisbelow(True)
    ax.tick_params(length=3.2, width=0.85)


def _panel(ax, letter: str):
    ax.text(
        0.0, 1.02, letter, transform=ax.transAxes,
        fontsize=12, fontweight="bold", va="bottom", ha="left",
    )


def _gap_correct_rates() -> tuple[float | None, float | None, int]:
    """Pooled gap-gene correct rates from poster_data.json or predictions TSV."""
    data_path = Path(__file__).resolve().parent / "poster_data.json"
    if data_path.is_file():
        gap = json.loads(data_path.read_text()).get("gap_dev") or {}
        moe = gap.get("moe_correct_fraction")
        comp = gap.get("comp_correct_fraction")
        n = gap.get("n_gap_moe") or gap.get("n_gap_comp") or 21880
        if moe is not None and comp is not None:
            return float(moe), float(comp), int(n)

    pred_path = REPO / "phase0/retrieval_phase2/gap_dev/gap_moe_vs_bc3_predictions.tsv"
    if pred_path.is_file():
        moe_ok = comp_ok = 0
        moe_n = comp_n = 0
        with open(pred_path) as f:
            for row in csv.DictReader(f, delimiter="\t"):
                if row.get("is_gap", "").lower() not in {"1", "true", "yes"}:
                    continue
                tb = row.get("true_broad_label", "")
                pb = row.get("predicted_broad_label", "")
                if not tb or not pb or row.get("abstain", "").lower() in {"true", "1"}:
                    continue
                ok = pb == tb
                if row.get("method") == "MoE_gap":
                    moe_ok += int(ok)
                    moe_n += 1
                elif row.get("method") == "BC3_aa":
                    comp_ok += int(ok)
                    comp_n += 1
        if moe_n and comp_n:
            return moe_ok / moe_n, comp_ok / comp_n, moe_n
    return None, None, 21880


def fig1_composition_beats_moe():
    short = ["C. cres.", "L. plant.", "S. aur.", "S. pneum.", "Pooled"]
    moe = np.array([0.741, 0.762, 0.777, 0.746, 0.754])
    comp = np.array([0.841, 0.857, 0.868, 0.858, 0.853])
    delta = comp - moe

    fig, axes = plt.subplots(
        1, 2, figsize=(7.4, 4.0), gridspec_kw={"width_ratios": [1.3, 1.0]},
    )

    ax = axes[0]
    x = np.arange(len(short))
    w = 0.36
    ax.bar(x - w / 2, moe, w, color=MOE, label="MoE routing", zorder=2)
    ax.bar(x + w / 2, comp, w, color=COMP, label="Amino-acid composition", zorder=2)
    ax.set_xticks(x)
    ax.set_xticklabels(short)
    ax.set_ylabel("Top-10 annotation accuracy")
    ax.set_ylim(0, 1.0)
    ax.axvline(3.5, color="#D5DAE0", lw=1.0, ls=":")
    _grid_y(ax)
    _panel(ax, "A")

    ax = axes[1]
    y = np.arange(len(short))
    ax.barh(y, delta, height=0.55, color=COMP, zorder=2)
    ax.set_yticks(y)
    ax.set_yticklabels(short)
    ax.set_xlabel("Accuracy difference (composition − MoE)")
    ax.set_xlim(0, 0.14)
    ax.invert_yaxis()
    ax.xaxis.grid(True, color=GRID, lw=0.85)
    ax.set_axisbelow(True)
    _panel(ax, "B")

    fig.legend(
        handles=[
            plt.Rectangle((0, 0), 1, 1, color=MOE),
            plt.Rectangle((0, 0), 1, 1, color=COMP),
        ],
        labels=["MoE routing", "Amino-acid composition"],
        frameon=False, loc="upper center", ncol=2,
        bbox_to_anchor=(0.5, 1.02),
    )
    fig.tight_layout(rect=[0, 0, 1, 0.92], w_pad=2.2)
    fig.savefig(OUT / "fig1_moe_vs_composition.png")
    plt.close(fig)


def fig2_no_residual_lift():
    """Panel B: paired bars for composition alone vs concatenated — clearer than forest plot."""
    fig, axes = plt.subplots(
        1, 2, figsize=(7.4, 3.9), gridspec_kw={"width_ratios": [1.15, 1.0]},
    )

    ax = axes[0]
    labels = ["Composition", "MoE", "Both"]
    vals = np.array([0.186, 0.073, 0.191])
    yerr = np.array([0.028, 0.012, 0.027])
    colors = [COMP, MOE, BOTH]
    x = np.arange(len(labels))
    ax.bar(
        x, vals, width=0.62, color=colors, yerr=yerr, capsize=3.5,
        error_kw=dict(lw=1.0, color="#333333", capthick=1.0), zorder=2,
    )
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Macro-averaged F1")
    ax.set_ylim(0, 0.30)
    _grid_y(ax)
    _panel(ax, "A")

    ax = axes[1]
    pair_labels = ["Composition\nalone", "Composition\n+ MoE"]
    pair_vals = np.array([0.186, 0.191])
    pair_err = np.array([0.028, 0.027])
    x = np.arange(2)
    ax.bar(
        x, pair_vals, width=0.55, color=[COMP, BOTH], yerr=pair_err, capsize=3.5,
        error_kw=dict(lw=1.0, color="#333333", capthick=1.0), zorder=2,
    )
    ax.set_xticks(x)
    ax.set_xticklabels(pair_labels)
    ax.set_ylabel("Macro-averaged F1")
    ax.set_ylim(0, 0.30)
    _grid_y(ax)
    _panel(ax, "B")

    fig.tight_layout(w_pad=2.4)
    fig.savefig(OUT / "fig2_composition_plus_moe.png")
    plt.close(fig)


def fig3_sequence_search_ceiling():
    fig, axes = plt.subplots(
        1, 2, figsize=(7.2, 3.8), gridspec_kw={"width_ratios": [1.15, 1.05]},
    )

    ax = axes[0]
    labels = ["DIAMOND", "Composition", "MoE"]
    vals = [0.918, 0.308, 0.048]
    colors = [DIAMOND, COMP, MOE]
    x = np.arange(len(labels))
    ax.bar(x, vals, width=0.62, color=colors, zorder=2)
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Top-10 family accuracy")
    ax.set_ylim(0, 1.0)
    _grid_y(ax)
    _panel(ax, "A")

    ax = axes[1]
    cats = ["≥10 usable\nneighbors", "<10 usable\nneighbors"]
    vals = np.array([4525, 3072]) / 7597.0
    colors = [DIAMOND, WARN]
    x = np.arange(len(cats))
    ax.bar(x, vals, width=0.55, color=colors, zorder=2)
    ax.set_xticks(x)
    ax.set_xticklabels(cats)
    ax.set_ylabel("Fraction of query genes")
    ax.set_ylim(0, 1.0)
    _grid_y(ax)
    _panel(ax, "B")

    fig.tight_layout(w_pad=2.2)
    fig.savefig(OUT / "fig3_sequence_search_reference.png")
    plt.close(fig)


def fig4_agreement_and_niche():
    fig, axes = plt.subplots(
        1, 2, figsize=(7.4, 4.0), gridspec_kw={"width_ratios": [1.05, 1.15]},
    )

    ax = axes[0]
    labels = ["Both correct", "Comp. only", "MoE only", "Neither"]
    vals = np.array([3533, 787, 283, 460])
    colors = [BOTH, COMP, MOE, NEITHER]
    y = np.arange(len(labels))
    ax.barh(y, vals, height=0.6, color=colors, zorder=2)
    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.set_xlabel("Number of genes")
    ax.set_xlim(0, 4000)
    ax.invert_yaxis()
    ax.xaxis.grid(True, color=GRID, lw=0.85)
    ax.set_axisbelow(True)
    _panel(ax, "A")

    ax = axes[1]
    genomes = ["C. cres.", "L. plant.", "S. aur.", "S. pneum."]
    moe_only = np.array([91, 98, 38, 56])
    comp_only = np.array([260, 255, 103, 169])
    y = np.arange(len(genomes))
    h = 0.36
    ax.barh(y - h / 2, moe_only, h, color=MOE, label="MoE only", zorder=2)
    ax.barh(y + h / 2, comp_only, h, color=COMP, label="Composition only", zorder=2)
    ax.set_yticks(y)
    ax.set_yticklabels(genomes)
    ax.set_xlabel("Number of genes")
    ax.invert_yaxis()
    ax.xaxis.grid(True, color=GRID, lw=0.85)
    ax.set_axisbelow(True)
    _panel(ax, "B")

    fig.legend(
        handles=[
            plt.Rectangle((0, 0), 1, 1, color=MOE),
            plt.Rectangle((0, 0), 1, 1, color=COMP),
        ],
        labels=["MoE only", "Composition only"],
        frameon=False, loc="upper center", ncol=2,
        bbox_to_anchor=(0.72, 1.02),
    )
    fig.tight_layout(rect=[0, 0, 1, 0.92], w_pad=2.2)
    fig.savefig(OUT / "fig4_moe_unique_wins.png")
    plt.close(fig)


def fig5_product_and_gaps():
    """Panel B: paired accuracy on DIAMOND gap genes (genes search abstained on)."""
    fig, axes = plt.subplots(
        1, 2, figsize=(7.4, 3.9), gridspec_kw={"width_ratios": [1.05, 1.15]},
    )

    ax = axes[0]
    cov, prec = 0.8498, 0.9843
    correct = cov * prec
    incorrect = cov * (1.0 - prec)
    abstain = 1.0 - cov
    labels = ["Correct", "Incorrect", "Abstain"]
    vals = [correct, incorrect, abstain]
    colors = [DIAMOND, WARN, COMP]
    x = np.arange(len(labels))
    ax.bar(x, vals, width=0.62, color=colors, zorder=2)
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Fraction of genes")
    ax.set_ylim(0, 1.0)
    _grid_y(ax)
    _panel(ax, "A")

    moe_rate, comp_rate, n_gap = _gap_correct_rates()
    ax = axes[1]
    if moe_rate is not None and comp_rate is not None:
        methods = ["MoE routing", "Amino-acid\ncomposition"]
        vals = [moe_rate, comp_rate]
        x = np.arange(2)
        ax.bar(x, vals, width=0.55, color=[MOE, COMP], zorder=2)
        ax.set_xticks(x)
        ax.set_xticklabels(methods)
        ax.set_ylabel("Gap genes annotated correctly")
        ax.set_ylim(0, max(0.45, comp_rate * 1.25))
    else:
        # Genome-clustered Δ from development gap arm when pooled rates not synced yet
        adv, lo, hi = 0.1212, 0.1116, 0.1308
        ax.bar([0], [adv], width=0.45, color=COMP, zorder=2)
        ax.errorbar(
            [0], [adv], yerr=[[adv - lo], [hi - adv]],
            fmt="none", ecolor="#333333", capsize=4, lw=1.2, zorder=3,
        )
        ax.set_xticks([0])
        ax.set_xticklabels(["Composition − MoE"])
        ax.set_ylabel("Accuracy advantage on gap genes")
        ax.set_ylim(0, 0.18)
        ax.text(0.5, 0.92, f"n ≈ {n_gap:,} gap genes",
                transform=ax.transAxes, ha="center", fontsize=8.5, color="#5A6570")
    _grid_y(ax)
    _panel(ax, "B")

    fig.tight_layout(w_pad=2.4)
    fig.savefig(OUT / "fig5_diamond_selective_pass.png")
    plt.close(fig)


def _schematic_box(ax, xy, w, h, text, fc=BOX_BG, ec=BOX_EDGE, fontsize=9.5):
    box = FancyBboxPatch(
        xy, w, h, boxstyle="round,pad=0.02,rounding_size=0.02",
        linewidth=1.2, edgecolor=ec, facecolor=fc, zorder=2,
    )
    ax.add_patch(box)
    ax.text(
        xy[0] + w / 2, xy[1] + h / 2, text,
        ha="center", va="center", fontsize=fontsize, zorder=3,
        wrap=True,
    )


def _schematic_arrow(ax, start, end):
    arr = FancyArrowPatch(
        start, end, arrowstyle="-|>", mutation_scale=12,
        linewidth=1.2, color=ARROW, zorder=1,
    )
    ax.add_patch(arr)


def background_fig1_approach():
    """Nearest-neighbor annotation pipeline."""
    fig, ax = plt.subplots(figsize=(7.8, 3.0))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 4)
    ax.axis("off")

    _schematic_box(ax, (0.2, 2.2), 1.2, 1.0, "Labeled\natlas")
    _schematic_box(ax, (1.8, 2.2), 1.2, 1.0, "Query\ngenome")
    _schematic_arrow(ax, (3.0, 2.7), (3.5, 2.7))

    _schematic_box(ax, (3.5, 2.5), 1.6, 0.7, "Embed query", fc="#E8F0F3")
    _schematic_box(ax, (5.3, 3.0), 1.5, 0.55, "MoE routing", fc="#DCE8EC", fontsize=8.5)
    _schematic_box(ax, (5.3, 2.0), 1.5, 0.55, "Composition", fc="#E4E8EB", fontsize=8.5)
    _schematic_box(ax, (5.3, 1.0), 1.5, 0.55, "DIAMOND search", fc="#DCEADF", fontsize=8.5)

    _schematic_arrow(ax, (5.1, 2.7), (5.3, 3.25))
    _schematic_arrow(ax, (5.1, 2.7), (5.3, 2.25))
    _schematic_arrow(ax, (5.1, 2.7), (5.3, 1.25))

    _schematic_arrow(ax, (6.8, 3.25), (7.4, 2.7))
    _schematic_arrow(ax, (6.8, 2.25), (7.4, 2.7))
    _schematic_arrow(ax, (6.8, 1.25), (7.4, 2.7))

    _schematic_box(ax, (7.4, 2.2), 1.1, 1.0, "Nearest\nneighbors", fc="#EEF3F6")
    _schematic_arrow(ax, (8.5, 2.7), (8.9, 2.7))
    _schematic_box(ax, (8.9, 2.35), 1.0, 0.7, "Function\nlabel", fc="#F0F4F7")

    ax.text(5.0, 0.25, "Same neighbor → label transfer rule for all three representation families",
            ha="center", fontsize=9, color="#4A5560")

    fig.savefig(OUT / "background_fig1_approach.png")
    plt.close(fig)


def background_fig2_evaluation():
    """Held-out evaluation design."""
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.6))

    ax = axes[0]
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    _panel(ax, "A")
    _schematic_box(ax, (0.05, 0.35), 0.38, 0.40, "Training atlas\n(related genera)", fc="#E8F0F3")
    _schematic_box(ax, (0.57, 0.35), 0.38, 0.40, "Query genomes\nheld-out genus", fc="#F5E8E4")
    ax.text(0.50, 0.12, "Leave-genus split: queries cannot borrow labels from close relatives",
            ha="center", fontsize=9, color="#4A5560")

    ax = axes[1]
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    _panel(ax, "B")
    _schematic_box(ax, (0.06, 0.52), 0.88, 0.18, "DIAMOND search on query gene", fc="#DCEADF")
    _schematic_box(ax, (0.06, 0.22), 0.40, 0.18, "Strong hit → call", fc="#E8F0F3")
    _schematic_box(ax, (0.54, 0.22), 0.40, 0.18, "Weak hit → abstain (gap)", fc="#F5E8E4")
    _schematic_arrow(ax, (0.50, 0.52), (0.26, 0.40))
    _schematic_arrow(ax, (0.50, 0.52), (0.74, 0.40))
    ax.text(0.50, 0.06, "Product test: precision among calls and coverage across genes",
            ha="center", fontsize=9, color="#4A5560")

    fig.tight_layout(w_pad=1.5)
    fig.savefig(OUT / "background_fig2_evaluation.png")
    plt.close(fig)


def nextstep_fig1_roadmap():
    """Where the evidence points for product vs follow-up."""
    fig, ax = plt.subplots(figsize=(7.6, 3.8))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    steps = [
        (0.04, 0.72, 0.20, 0.18, "Sequence\nsearch first", DIAMOND, "#E8F4EE"),
        (0.30, 0.72, 0.20, 0.18, "Selective\ncall / abstain", DIAMOND, "#E8F4EE"),
        (0.56, 0.72, 0.20, 0.18, "Sealed-panel\nvalidation", DIAMOND, "#E8F4EE"),
        (0.82, 0.72, 0.14, 0.18, "Product\npath", DIAMOND, "#DCEADF"),
    ]
    for x, y, w, h, txt, ec, fc in steps:
        _schematic_box(ax, (x, y), w, h, txt, fc=fc, ec=ec)

    for x0, x1 in [(0.24, 0.30), (0.50, 0.56), (0.76, 0.82)]:
        _schematic_arrow(ax, (x0, 0.81), (x1, 0.81))

    _schematic_box(ax, (0.12, 0.28), 0.30, 0.20, "MoE routing\n(not primary)", fc="#F0F3F5", ec=MOE)
    _schematic_box(ax, (0.52, 0.28), 0.30, 0.20, "Gap genes:\ncomposition > MoE", fc="#F5E8E4", ec=WARN)
    ax.text(0.50, 0.08, "Current evidence supports DIAMOND-first annotation; MoE follow-up needs a new hypothesis",
            ha="center", fontsize=9.5, color="#4A5560")

    fig.savefig(OUT / "nextstep_fig1_roadmap.png")
    plt.close(fig)


def main():
    fig1_composition_beats_moe()
    fig2_no_residual_lift()
    fig3_sequence_search_ceiling()
    fig4_agreement_and_niche()
    fig5_product_and_gaps()
    background_fig1_approach()
    background_fig2_evaluation()
    nextstep_fig1_roadmap()
    print("wrote figures to", OUT)
    for p in sorted(OUT.glob("*.png")):
        if p.name.startswith(("fig", "background_", "nextstep_")):
            print(f"  {p.name}")


if __name__ == "__main__":
    main()
