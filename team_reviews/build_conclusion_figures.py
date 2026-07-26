#!/usr/bin/env python3
"""Conclusion figures for MoE-primary internship closeout.

Numbers from team_reviews/artifacts/. Spacious layout: no overlapping labels,
legends outside plot frames, generous margins.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch

HERE = Path(__file__).resolve().parent
OUT = HERE / "conclusion_figures"
OUT.mkdir(parents=True, exist_ok=True)

SAVE_DPI = 300
FIG_DPI = 120

MOE = "#1F4E5F"
BC3 = "#8A9BA8"
DIAMOND = "#2B6E4F"
BLAST = "#5B7C99"
WARN = "#B85C38"
ORACLE = "#4A6FA5"
GRID = "#E8ECF0"
INK = "#1A1A1A"
MUTED = "#555555"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Helvetica", "Arial"],
    "font.size": 11,
    "axes.linewidth": 1.0,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.labelsize": 11,
    "axes.titlesize": 12,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
    "legend.fontsize": 10,
    "figure.dpi": FIG_DPI,
    "savefig.dpi": SAVE_DPI,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.45,
    "pdf.fonttype": 42,
    "svg.fonttype": "none",
})


def _grid_y(ax):
    ax.yaxis.grid(True, color=GRID, lw=0.9, zorder=0)
    ax.set_axisbelow(True)
    ax.tick_params(length=3.5, width=0.9)


def _save(fig, stem: str) -> None:
    for ext in ("png", "pdf", "svg"):
        fig.savefig(OUT / f"{stem}.{ext}", facecolor="white", edgecolor="none")
    plt.close(fig)
    print(f"wrote {stem}.{{png,pdf,svg}}")


def fig1_baseline_scoreboard() -> None:
    methods = ["DIAMOND_only\n(selective)", "DIAMOND + BC3\non gaps"]
    prec = [0.9843, 0.9125]
    cov = [0.8498, 1.0000]
    x = np.arange(len(methods))
    w = 0.30

    fig, ax = plt.subplots(figsize=(9.0, 5.8))
    b1 = ax.bar(x - w / 2, prec, w, label="Broad precision", color=DIAMOND, zorder=3)
    b2 = ax.bar(x + w / 2, cov, w, label="Broad coverage", color=BC3, zorder=3)

    # Target lines stop short of labels on the right
    ax.axhline(0.85, color=WARN, ls="--", lw=1.2, zorder=2)
    ax.axhline(0.20, color=ORACLE, ls=":", lw=1.2, zorder=2)
    ax.text(1.55, 0.85, "target prec ≥ 0.85", va="center", ha="left",
            fontsize=9, color=WARN)
    ax.text(1.55, 0.20, "target cov ≥ 0.20", va="center", ha="left",
            fontsize=9, color=ORACLE)

    # Value labels well above bars (extra headroom so 0.850 ≠ on the 0.85 line)
    for rect in list(b1) + list(b2):
        h = rect.get_height()
        ax.text(
            rect.get_x() + rect.get_width() / 2,
            h + 0.045,
            f"{h:.3f}",
            ha="center",
            va="bottom",
            fontsize=10,
            color=INK,
            zorder=4,
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85),
        )

    ax.set_xticks(x)
    ax.set_xticklabels(methods)
    ax.set_xlim(-0.55, 2.55)
    ax.set_ylim(0, 1.22)
    ax.set_ylabel("Rate")
    ax.set_title(
        "Baseline scoreboard MoE must clear\n"
        "(homology + composition on Phase2 panel — not a MoE product claim)",
        pad=16,
    )
    _grid_y(ax)
    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.35, -0.16),
        ncol=2,
        frameon=False,
        handles=[b1, b2],
    )
    fig.subplots_adjust(bottom=0.22, right=0.88, top=0.86)
    _save(fig, "fig1_baseline_scoreboard")


def fig2_gap_always_correct() -> None:
    labels = ["Always MoE", "Always BC3", "Oracle\n(MoE ∨ BC3)"]
    rates = [0.3892, 0.5076, 0.5797]
    colors = [MOE, BC3, ORACLE]

    fig, ax = plt.subplots(figsize=(9.0, 5.6))
    bars = ax.bar(np.arange(3), rates, color=colors, width=0.52, zorder=3)
    for rect, r in zip(bars, rates):
        ax.text(
            rect.get_x() + rect.get_width() / 2,
            r + 0.028,
            f"{r:.3f}",
            ha="center",
            va="bottom",
            fontsize=11,
            color=INK,
            bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.9),
        )

    y0, y1 = rates[1], rates[2]
    x_ann = 2.55
    ax.plot([x_ann, x_ann], [y0, y1], color=WARN, lw=1.6, solid_capstyle="round", clip_on=False)
    ax.plot([x_ann - 0.07, x_ann + 0.07], [y0, y0], color=WARN, lw=1.6, clip_on=False)
    ax.plot([x_ann - 0.07, x_ann + 0.07], [y1, y1], color=WARN, lw=1.6, clip_on=False)
    ax.text(
        x_ann + 0.14,
        (y0 + y1) / 2,
        "oracle lift\nvs BC3 ≈ 0.07",
        ha="left",
        va="center",
        fontsize=9.5,
        color=WARN,
        clip_on=False,
    )

    ax.set_xticks(np.arange(3))
    ax.set_xticklabels(labels)
    ax.set_xlim(-0.6, 3.55)
    ax.set_ylim(0, 0.82)
    ax.set_ylabel("Always-correct rate on formal DIAMOND gaps")
    ax.set_title(
        "MoE still trails composition on DIAMOND-hard genes\n"
        "(n_gap = 21,424; D2 framing)",
        pad=16,
    )
    _grid_y(ax)
    fig.text(
        0.12,
        0.04,
        "Source: team_reviews/artifacts/gap_niche_tier1_d2.* (D2 always-correct rates)\n"
        "Reading: MoE is not a safe default gap filler on current evidence.",
        fontsize=8.5,
        color=MUTED,
        ha="left",
        va="bottom",
    )
    fig.subplots_adjust(bottom=0.18, right=0.86, top=0.86, left=0.12)
    _save(fig, "fig2_gap_always_correct")


def fig3_help_harm() -> None:
    # Short axis labels; legend carries full names (no duplicate long text)
    labels = ["MoE help", "Comp-only harm"]
    vals = [208, 4081]
    colors = [MOE, WARN]

    fig, ax = plt.subplots(figsize=(8.0, 5.6))
    bars = ax.bar(labels, vals, color=colors, width=0.45, zorder=3)
    for rect, v in zip(bars, vals):
        ax.text(
            rect.get_x() + rect.get_width() / 2,
            v + 120,
            f"{v:,}",
            ha="center",
            va="bottom",
            fontsize=12,
            color=INK,
            bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.9),
        )

    ax.set_ylabel("Gene count")
    ax.set_ylim(0, 5200)
    ax.set_title(
        "Harm outweighs concordant MoE help\n"
        "harm∶help ≈ 19.6  (blocks MoE-as-default gap filler)",
        pad=16,
    )
    _grid_y(ax)
    ax.legend(
        handles=[
            plt.Rectangle((0, 0), 1, 1, color=MOE,
                          label="Concordant MoE-only help (R_concordant), n = 208"),
            plt.Rectangle((0, 0), 1, 1, color=WARN,
                          label="Comp-only broad harm, n = 4,081"),
        ],
        loc="upper center",
        bbox_to_anchor=(0.5, -0.12),
        ncol=1,
        frameon=False,
        handlelength=1.2,
        labelspacing=0.8,
    )
    fig.subplots_adjust(bottom=0.24, top=0.86)
    _save(fig, "fig3_concordant_help_harm")


def fig4_blast_ceiling() -> None:
    fig, (ax0, ax1) = plt.subplots(
        1, 2, figsize=(12.2, 5.8), gridspec_kw={"wspace": 0.42}
    )

    arms_a = ["BLAST", "DIAMOND\nultra"]
    cov_a = [0.015, 0.002]
    hit_a = [0.299, 0.188]
    x = np.arange(len(arms_a))
    w = 0.30
    ba = ax0.bar(x - w / 2, hit_a, w, label="Hit rate", color=BLAST, zorder=3)
    bb = ax0.bar(x + w / 2, cov_a, w, label="Gated coverage", color=DIAMOND, zorder=3)

    # Hit-rate labels above bars
    for rect, h in zip(ba, hit_a):
        ax0.text(
            rect.get_x() + rect.get_width() / 2,
            h + 0.018,
            f"{h:.3f}",
            ha="center",
            va="bottom",
            fontsize=9.5,
            bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.9),
        )
    # Tiny coverage bars: label clearly above with leader space
    for rect, h in zip(bb, cov_a):
        ax0.text(
            rect.get_x() + rect.get_width() / 2,
            0.06,
            f"{h:.3f}",
            ha="center",
            va="bottom",
            fontsize=9.5,
            color=DIAMOND,
            bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.9),
        )

    ax0.set_xticks(x)
    ax0.set_xticklabels(arms_a)
    ax0.set_ylim(0, 0.48)
    ax0.set_ylabel("Rate")
    ax0.set_title("A. Classical search on no_raw_alignment\n(n = 3,471)", pad=12)
    _grid_y(ax0)
    # Legend below panel A — avoids clash with tall BLAST bar
    ax0.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.18),
        ncol=2,
        frameon=False,
    )

    arms_b = ["MoE\n(always-call)", "BC3"]
    n_correct = [993, 1323]
    prec = [0.286, 0.381]
    x2 = np.arange(len(arms_b))
    bars = ax1.bar(x2, n_correct, color=[MOE, BC3], width=0.48, zorder=3)
    for rect, n, p in zip(bars, n_correct, prec):
        ax1.text(
            rect.get_x() + rect.get_width() / 2,
            n + 70,
            f"n = {n}\nprec = {p:.3f}",
            ha="center",
            va="bottom",
            fontsize=9.5,
            color=INK,
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.9),
        )
    ax1.set_xticks(x2)
    ax1.set_xticklabels(arms_b)
    ax1.set_ylim(0, 1900)
    ax1.set_ylabel("n_correct (always-call style)")
    ax1.set_title("B. MoE still trails BC3 on hard gaps\n(decision: mixed_recovery)", pad=12)
    _grid_y(ax1)

    fig.suptitle(
        "Workstream C — sequence-search ceiling vs MoE/BC3\n"
        "(does not authorize MoE Pass; search is weak here too)",
        fontsize=12.5,
        y=0.98,
    )
    fig.text(
        0.5,
        0.02,
        "Source: team_reviews/artifacts/blast_gap_ceiling.*",
        ha="center",
        fontsize=8.5,
        color=MUTED,
    )
    fig.subplots_adjust(bottom=0.22, top=0.82, left=0.08, right=0.96)
    _save(fig, "fig4_workstream_c_ceiling")


def fig5_moe_roadmap() -> None:
    fig, ax = plt.subplots(figsize=(11.5, 7.4))
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 8.2)
    ax.axis("off")
    ax.set_title(
        "Discussion — paths for MoE to beat BC3 and DIAMOND\n"
        "(research directions; not a DIAMOND-product roadmap)",
        pad=18,
        fontsize=13,
    )

    def box(x, y, w, h, text, fc, ec=None, fs=9.5):
        ec = ec or "#3D4F5C"
        p = FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.02,rounding_size=0.12",
            linewidth=1.2,
            facecolor=fc,
            edgecolor=ec,
        )
        ax.add_patch(p)
        ax.text(
            x + w / 2,
            y + h / 2,
            text,
            ha="center",
            va="center",
            fontsize=fs,
            color=INK,
            linespacing=1.35,
        )

    box(
        0.5, 6.35, 3.6, 1.35,
        "Falsified this summer\nfrozen routing → kNN\n(lost to BC3 / unsafe on gaps)",
        "#F6EDE8", WARN, fs=10,
    )
    box(
        7.0, 6.35, 3.6, 1.35,
        "Goal (unchanged)\nMoE-primary annotator\nbeats BC3 & DIAMOND",
        "#E8F2EF", DIAMOND, fs=10,
    )

    arrow_c = "#6B7C88"
    ax.annotate(
        "",
        xy=(6.85, 7.02),
        xytext=(4.25, 7.02),
        arrowprops=dict(arrowstyle="->", color=arrow_c, lw=1.8),
    )
    ax.text(5.55, 7.45, "improve recipe", ha="center", fontsize=10, color=arrow_c)

    # Priority rows: wrapped text, taller boxes, clear vertical gaps
    rows = [
        (
            4.55, "P0", "#D6E8E2",
            "Hidden / alternate GO representation\n"
            "Family & multidomain endpoints (HMMER ready)",
        ),
        (
            2.85, "P1", "#D9E3EC",
            "Annotation-aware fine-tune / probe\n"
            "Remote-hard curriculum  ·  Protein-LM ceiling on same IDs",
        ),
        (
            1.15, "P2", "#E8E6E2",
            "Better labels  ·  Better pooling\n"
            "Calibrated selective MoE (prec ≥ DIAMOND on called subset)",
        ),
    ]
    for y, pri, fc, text in rows:
        box(0.5, y, 1.0, 1.25, pri, fc, fs=14)
        box(1.8, y, 8.8, 1.25, text, "#F7F9FB", fs=10)

    ax.text(
        0.5,
        0.35,
        "Do not redefine success as shipping DIAMOND+BC3.  "
        "Pre-register endpoints; report help/harm.",
        fontsize=9.5,
        color=MUTED,
        ha="left",
    )
    _save(fig, "fig5_moe_improvement_roadmap")


def main() -> None:
    fig1_baseline_scoreboard()
    fig2_gap_always_correct()
    fig3_help_harm()
    fig4_blast_ceiling()
    fig5_moe_roadmap()
    print(f"\nAll figures in {OUT}")


if __name__ == "__main__":
    main()
