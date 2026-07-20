#!/usr/bin/env python3
"""Poster figures: paper-style result plots + schematic background/next-step figures."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
import numpy as np

OUT = Path(__file__).resolve().parent / "poster_assets"
REPO = Path(__file__).resolve().parent.parent
DATA_CONFIRM = Path(__file__).resolve().parent / "poster_data_confirm.json"
DATA = Path(__file__).resolve().parent / "poster_data.json"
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
NON_EVAL = {"", "unknown", "mixed-ambiguous", "no_pfam_support"}


def _grid_y(ax):
    ax.yaxis.grid(True, color=GRID, lw=0.85, zorder=0)
    ax.set_axisbelow(True)
    ax.tick_params(length=3.2, width=0.85)


def _panel(ax, letter: str):
    """Panel letter flush with the left edge of each subfigure."""
    ax.text(
        0.0, 1.03, letter,
        transform=ax.transAxes,
        fontsize=12, fontweight="bold",
        va="bottom", ha="left",
        clip_on=False,
    )


def _bracket(ax, x0: float, x1: float, y: float, label: str, *, yoff: float = 0.012):
    """Horizontal bracket between two bar centres with a label above."""
    h = yoff * 0.45
    ax.plot([x0, x0, x1, x1], [y, y + h, y + h, y], color="#444444", lw=1.0, zorder=4)
    ax.text((x0 + x1) / 2, y + h + 0.003, label, ha="center", va="bottom", fontsize=9, zorder=4)


def _gap_stats() -> dict:
    """Load sealed confirmation gap stats, else dev, else compute from predictions TSV."""
    for path, keys in (
        (DATA_CONFIRM, ("gap_confirm", "gap_dev")),
        (DATA, ("gap_confirm", "gap_dev")),
    ):
        if not path.is_file():
            continue
        blob = json.loads(path.read_text())
        for key in keys:
            gap = blob.get(key) or {}
            if gap.get("disagreement"):
                return gap

    pred_path = REPO / "phase0/retrieval_phase2/gap_dev/gap_moe_vs_bc3_predictions.tsv"
    if not pred_path.is_file():
        return {}

    moe: dict[str, bool] = {}
    comp: dict[str, bool] = {}
    with open(pred_path) as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row.get("is_gap", "").lower() not in {"1", "true", "yes"}:
                continue
            tb = row.get("true_broad_label", "")
            pb = row.get("predicted_broad_label", "")
            if not tb or tb in NON_EVAL or not pb:
                continue
            if row.get("abstain", "").lower() in {"true", "1"}:
                ok = False
            else:
                ok = pb == tb
            qid = row.get("query_cds_id") or row.get("cds_id") or ""
            if row.get("method") == "MoE_gap":
                moe[qid] = ok
            elif row.get("method") == "BC3_aa":
                comp[qid] = ok

    disagree = {"both_correct": 0, "moe_only": 0, "comp_only": 0, "neither": 0}
    for qid in set(moe) & set(comp):
        m_ok, c_ok = moe[qid], comp[qid]
        if m_ok and c_ok:
            disagree["both_correct"] += 1
        elif m_ok and not c_ok:
            disagree["moe_only"] += 1
        elif c_ok and not m_ok:
            disagree["comp_only"] += 1
        else:
            disagree["neither"] += 1

    n = len(set(moe) & set(comp))
    return {
        "moe_correct_fraction": sum(moe.values()) / n if n else None,
        "comp_correct_fraction": sum(comp.values()) / n if n else None,
        "disagreement": disagree,
        "n_gap_moe": n,
    }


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
    """Single panel: three representations with labelled pairwise differences."""
    fig, ax = plt.subplots(figsize=(5.8, 4.2))

    labels = ["Composition", "MoE", "Composition\n+ MoE"]
    vals = np.array([0.186, 0.073, 0.191])
    yerr = np.array([0.028, 0.012, 0.027])
    colors = [COMP, MOE, BOTH]
    x = np.arange(len(labels))
    ax.bar(
        x, vals, width=0.58, color=colors, yerr=yerr, capsize=3.5,
        error_kw=dict(lw=1.0, color="#333333", capthick=1.0), zorder=2,
    )
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Macro-averaged F1")
    ax.set_ylim(0, 0.34)
    _grid_y(ax)

    top = vals + yerr
    ymax = top.max() + 0.02
    _bracket(ax, 0, 2, ymax, "Δ = +0.005", yoff=0.014)
    _bracket(ax, 0, 1, top[0] + 0.038, "Δ = −0.113", yoff=0.010)

    fig.tight_layout()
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
    """Panel B: gap-gene disagreement — MoE helps on some genes, composition on more."""
    fig, axes = plt.subplots(
        1, 2, figsize=(7.4, 4.0), gridspec_kw={"width_ratios": [1.05, 1.15]},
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

    ax = axes[1]
    gap = _gap_stats()
    disagree = gap.get("disagreement") or {}
    if disagree:
        bar_labels = ["Both correct", "MoE only", "Comp. only", "Neither"]
        keys = ["both_correct", "moe_only", "comp_only", "neither"]
        vals = np.array([disagree.get(k, 0) for k in keys])
        colors = [BOTH, MOE, COMP, NEITHER]
        y = np.arange(len(bar_labels))
        ax.barh(y, vals, height=0.62, color=colors, zorder=2)
        ax.set_yticks(y)
        ax.set_yticklabels(bar_labels)
        ax.set_xlabel("Number of DIAMOND gap genes")
        ax.set_xlim(0, max(vals) * 1.12)
        ax.invert_yaxis()
        ax.xaxis.grid(True, color=GRID, lw=0.85)
        ax.set_axisbelow(True)

        moe_rate = gap.get("moe_correct_fraction")
        comp_rate = gap.get("comp_correct_fraction")
        if moe_rate is not None and comp_rate is not None:
            note = (
                f"Overall: MoE {moe_rate:.0%} correct, "
                f"composition {comp_rate:.0%} correct"
            )
            ax.text(0.0, -0.14, note, transform=ax.transAxes, fontsize=8.5, color="#5A6570")
    else:
        ax.text(
            0.5, 0.5,
            "Run on LRC:\npython team_reviews/extract_gap_rates.py\n"
            "then rebuild figures",
            ha="center", va="center", fontsize=9, color="#5A6570",
            transform=ax.transAxes,
        )
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)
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
    )


def _schematic_arrow(ax, start, end):
    arr = FancyArrowPatch(
        start, end, arrowstyle="-|>", mutation_scale=12,
        linewidth=1.2, color=ARROW, zorder=1,
    )
    ax.add_patch(arr)


def background_fig1_approach():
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
    gap = _gap_stats()
    if gap.get("disagreement"):
        print("  gap disagreement:", gap["disagreement"])
    else:
        print("  note: run team_reviews/extract_gap_rates.py on LRC for Fig. 5B data")
    for p in sorted(OUT.glob("*.png")):
        if p.name.startswith(("fig", "background_", "nextstep_")):
            print(f"  {p.name}")


if __name__ == "__main__":
    main()
