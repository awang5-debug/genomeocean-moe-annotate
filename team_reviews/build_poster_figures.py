#!/usr/bin/env python3
"""Regenerate poster figures: paper-style, normal aspect, no jargon titles on axes."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

OUT = Path(__file__).resolve().parent / "poster_assets"
OUT.mkdir(parents=True, exist_ok=True)

# Clean journal-ish style
plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Helvetica", "Arial"],
    "font.size": 11,
    "axes.linewidth": 1.0,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "figure.dpi": 150,
    "savefig.dpi": 200,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.08,
})

TEAL = "#2F5D62"
GRAY = "#8B9A9E"
GREEN = "#3D7A5A"
SLATE = "#4A5E6D"
LIGHT = "#C5D0D6"


def _bar_labels(ax, bars, vals, fmt="{:.3f}", dy=0.012):
    ymax = max(vals)
    for b, v in zip(bars, vals):
        ax.text(
            b.get_x() + b.get_width() / 2,
            v + dy * ymax,
            fmt.format(v),
            ha="center", va="bottom", fontsize=11, fontweight="bold",
        )


def fig1_moe_vs_composition():
    """MoE routing vs amino-acid composition for gene annotation retrieval."""
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    labels = ["MoE routing\nfingerprints", "Amino-acid\ncomposition"]
    vals = [0.7537, 0.8532]
    colors = [TEAL, GRAY]
    x = np.arange(len(labels))
    bars = ax.bar(x, vals, width=0.55, color=colors, edgecolor="none")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Fraction of genes correctly\nannotated in top-10 neighbors")
    ax.set_ylim(0.65, 0.92)
    _bar_labels(ax, bars, vals, dy=0.008)
    # delta annotation
    ax.annotate(
        "Δ = −0.100\n(composition better)",
        xy=(0, 0.7537), xytext=(0.55, 0.88),
        fontsize=9, color="#6B4E3D",
        arrowprops=dict(arrowstyle="->", color="#6B4E3D", lw=1.2),
        ha="left",
    )
    fig.savefig(OUT / "fig1_moe_vs_composition.png")
    plt.close(fig)


def fig2_adding_moe_to_composition():
    fig, ax = plt.subplots(figsize=(5.5, 3.6))
    labels = ["Composition\nalone", "MoE\nalone", "Composition\n+ MoE"]
    vals = [0.186, 0.073, 0.191]
    # approximate error half-widths from poster (visual); use modest bars
    yerr = [0.025, 0.012, 0.027]
    colors = [GRAY, TEAL, GREEN]
    x = np.arange(len(labels))
    bars = ax.bar(x, vals, width=0.55, color=colors, edgecolor="none",
                  yerr=yerr, capsize=4, error_kw=dict(lw=1.0, color="#333"))
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Annotation accuracy\n(macro-averaged F1)")
    ax.set_ylim(0, 0.28)
    _bar_labels(ax, bars, vals, fmt="{:.3f}", dy=0.04)
    ax.text(
        0.98, 0.95, "Adding MoE does not\nsignificantly improve\nover composition alone",
        transform=ax.transAxes, ha="right", va="top", fontsize=9, color="#6B4E3D",
    )
    fig.savefig(OUT / "fig2_composition_plus_moe.png")
    plt.close(fig)


def fig3_sequence_search_vs_fingerprints():
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    labels = ["Sequence\nsearch\n(DIAMOND)", "Amino-acid\ncomposition", "MoE\nrouting"]
    vals = [0.918, 0.308, 0.048]
    colors = [GREEN, GRAY, TEAL]
    x = np.arange(len(labels))
    bars = ax.bar(x, vals, width=0.55, color=colors, edgecolor="none")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Fraction of genes with correct\nfamily in top-10 neighbors")
    ax.set_ylim(0, 1.08)
    _bar_labels(ax, bars, vals, fmt="{:.3f}", dy=0.015)
    ax.text(
        0.5, -0.22,
        "Note: ~40% of queries lacked a full set of sequence neighbors\n"
        "(coverage gap that motivates selective / DIAMOND-first design).",
        transform=ax.transAxes, ha="center", va="top", fontsize=8.5, color="#8A5A2B",
    )
    fig.subplots_adjust(bottom=0.28)
    fig.savefig(OUT / "fig3_sequence_search_reference.png")
    plt.close(fig)


def fig4_where_moe_uniquely_helps():
    fig, ax = plt.subplots(figsize=(5.5, 3.4))
    cats = ["MoE correct,\ncomposition wrong", "Composition correct,\nMoE wrong",
            "Both correct", "Neither correct"]
    vals = [283, 787, 3533, 460]
    colors = [TEAL, SLATE, LIGHT, "#E8E8E8"]
    y = np.arange(len(cats))
    bars = ax.barh(y, vals, height=0.62, color=colors, edgecolor="none")
    ax.set_yticks(y)
    ax.set_yticklabels(cats)
    ax.set_xlabel("Number of genes (queries)")
    ax.set_xlim(0, 4200)
    for b, v in zip(bars, vals):
        ax.text(v + 60, b.get_y() + b.get_height() / 2, str(v),
                va="center", ha="left", fontsize=10, fontweight="bold")
    ax.invert_yaxis()
    fig.savefig(OUT / "fig4_moe_unique_wins.png")
    plt.close(fig)


def fig5_diamond_selective_product():
    """Phase 2 sealed confirmation: precision-coverage operating point."""
    fig, ax = plt.subplots(figsize=(5.0, 3.5))
    # Simple operating-point style plot
    ax.scatter([0.8498], [0.9843], s=120, color=GREEN, zorder=3, label="DIAMOND selective")
    ax.axhline(0.85, color="#B85C38", ls="--", lw=1.2, label="Precision target (0.85)")
    ax.axvline(0.20, color="#5C6B7A", ls="--", lw=1.2, label="Coverage target (0.20)")
    # shade pass region
    ax.fill_between([0.20, 1.0], 0.85, 1.0, color=GREEN, alpha=0.08, zorder=0)
    ax.set_xlim(0, 1.0)
    ax.set_ylim(0.75, 1.02)
    ax.set_xlabel("Coverage (fraction of genes with a call)")
    ax.set_ylabel("Precision (correct among calls)")
    ax.text(0.8498, 0.9843 + 0.012, "0.98 prec @ 0.85 cov",
            ha="center", fontsize=9, fontweight="bold", color=GREEN)
    ax.legend(loc="lower left", fontsize=8, frameon=False)
    fig.savefig(OUT / "fig5_diamond_selective_pass.png")
    plt.close(fig)


def main():
    fig1_moe_vs_composition()
    fig2_adding_moe_to_composition()
    fig3_sequence_search_vs_fingerprints()
    fig4_where_moe_uniquely_helps()
    fig5_diamond_selective_product()
    print("wrote figures to", OUT)
    for p in sorted(OUT.glob("fig*.png")):
        print(" ", p.name, f"{p.stat().st_size/1024:.0f}K")


if __name__ == "__main__":
    main()
