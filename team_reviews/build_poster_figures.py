#!/usr/bin/env python3
"""Poster figures: paper-style plots only (axes + legend). Interpretation lives in captions."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

OUT = Path(__file__).resolve().parent / "poster_assets"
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


def _grid_y(ax):
    ax.yaxis.grid(True, color=GRID, lw=0.85, zorder=0)
    ax.set_axisbelow(True)
    ax.tick_params(length=3.2, width=0.85)


def _panel(ax, letter: str):
    ax.text(
        0.0, 1.02, letter, transform=ax.transAxes,
        fontsize=12, fontweight="bold", va="bottom", ha="left",
    )


def fig1_composition_beats_moe():
    """Per-genome accuracy + per-genome gap (composition − MoE)."""
    genomes = [
        "C. crescentus",
        "L. plantarum",
        "S. aureus",
        "S. pneumoniae",
        "Pooled",
    ]
    short = ["C. cres.", "L. plant.", "S. aur.", "S. pneum.", "Pooled"]
    moe = np.array([0.741, 0.762, 0.777, 0.746, 0.754])
    comp = np.array([0.841, 0.857, 0.868, 0.858, 0.853])
    delta = comp - moe

    fig, axes = plt.subplots(
        1, 2, figsize=(7.4, 4.0), gridspec_kw={"width_ratios": [1.3, 1.0]},
    )

    ax = axes[0]
    x = np.arange(len(genomes))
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
    y = np.arange(len(genomes))
    ax.barh(y, delta, height=0.55, color=COMP, zorder=2)
    ax.axvline(0, color="#9AA3AB", lw=1.0, zorder=1)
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
    """Absolute F1 for three representations + residual Δ with CI."""
    fig, axes = plt.subplots(
        1, 2, figsize=(7.2, 3.8), gridspec_kw={"width_ratios": [1.2, 1.0]},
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
    delta, lo, hi = 0.0049, -0.0003, 0.0105
    ax.axvline(0, color="#9AA3AB", lw=1.15, zorder=1)
    ax.errorbar(
        [delta], [0], xerr=[[delta - lo], [hi - delta]],
        fmt="o", color=BOTH, markersize=8, capsize=5, lw=1.5, zorder=3,
    )
    ax.set_yticks([])
    ax.set_xlabel("Δ macro-F1 (Both − Composition)")
    ax.set_xlim(-0.012, 0.016)
    ax.set_ylim(-0.55, 0.55)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.xaxis.grid(True, color=GRID, lw=0.85)
    ax.set_axisbelow(True)
    _panel(ax, "B")

    fig.tight_layout(w_pad=2.2)
    fig.savefig(OUT / "fig2_composition_plus_moe.png")
    plt.close(fig)


def fig3_sequence_search_ceiling():
    """Family accuracy when neighbors exist + neighbor coverage as bars (not pie)."""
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
    # 4525 complete neighbor sets; 3072 incomplete (of 7597)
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
    """Outcome breakdown + MoE-only vs composition-only unique wins by genome."""
    fig, axes = plt.subplots(
        1, 2, figsize=(7.4, 4.0), gridspec_kw={"width_ratios": [1.05, 1.15]},
    )

    # Pooled outcomes from win/harm audit (F7_pca20 | broad | hard)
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
    """Selective DIAMOND call mix + MoE vs composition on DIAMOND gap genes."""
    fig, axes = plt.subplots(
        1, 2, figsize=(7.2, 3.8), gridspec_kw={"width_ratios": [1.05, 1.15]},
    )

    # Selective DIAMOND on sealed confirmation: prec=0.9843, cov=0.8498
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

    # Development gap arm: MoE − composition = −0.1212 (CI_lo ≈ −0.131).
    # Show composition advantage as a clear positive bar with CI.
    ax = axes[1]
    delta, lo = -0.1212, -0.1308
    hi = 2 * delta - lo
    adv, adv_lo, adv_hi = -delta, -hi, -lo  # composition − MoE
    ax.axvline(0, color="#9AA3AB", lw=1.15, zorder=1)
    ax.barh([0], [adv], height=0.45, color=COMP, zorder=2)
    ax.errorbar(
        [adv], [0], xerr=[[adv - adv_lo], [adv_hi - adv]],
        fmt="none", ecolor="#333333", capsize=4, lw=1.2, zorder=3,
    )
    ax.set_yticks([0])
    ax.set_yticklabels(["Comp. − MoE"])
    ax.set_xlabel("Accuracy difference on DIAMOND gaps")
    ax.set_xlim(0, 0.16)
    ax.xaxis.grid(True, color=GRID, lw=0.85)
    ax.set_axisbelow(True)
    _panel(ax, "B")

    fig.tight_layout(w_pad=2.2)
    fig.savefig(OUT / "fig5_diamond_selective_pass.png")
    plt.close(fig)


def main():
    fig1_composition_beats_moe()
    fig2_no_residual_lift()
    fig3_sequence_search_ceiling()
    fig4_agreement_and_niche()
    fig5_product_and_gaps()
    print("wrote figures to", OUT)
    for p in sorted(OUT.glob("fig*.png")):
        print(f"  {p.name}")


if __name__ == "__main__":
    main()
