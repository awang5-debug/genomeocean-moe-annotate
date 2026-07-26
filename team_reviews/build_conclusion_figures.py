#!/usr/bin/env python3
"""Conclusion figures for MoE-primary internship closeout.

Numbers from team_reviews/artifacts/. Layout rules:
- legends below axes (never inside the data frame)
- value labels clear of bars and of each other
- target / callout annotations in reserved margins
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
    "savefig.pad_inches": 0.5,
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


def _bar_label(ax, rect, text, *, dy_pts=6, fontsize=10, color=INK):
    """Value label in offset points above a bar — never collides with bar top."""
    ax.annotate(
        text,
        xy=(rect.get_x() + rect.get_width() / 2, rect.get_height()),
        xytext=(0, dy_pts),
        textcoords="offset points",
        ha="center",
        va="bottom",
        fontsize=fontsize,
        color=color,
        zorder=5,
    )


def fig1_baseline_scoreboard() -> None:
    methods = ["DIAMOND_only\n(selective)", "DIAMOND + BC3\non gaps"]
    prec = [0.9843, 0.9125]
    cov = [0.8498, 1.0000]
    x = np.arange(len(methods))
    w = 0.32

    fig, ax = plt.subplots(figsize=(9.2, 6.0))
    b1 = ax.bar(x - w / 2, prec, w, label="Broad precision", color=DIAMOND, zorder=3)
    b2 = ax.bar(x + w / 2, cov, w, label="Broad coverage", color=BC3, zorder=3)

    # Target lines across the plot only (labels live in right margin)
    ax.axhline(0.85, color=WARN, ls="--", lw=1.2, zorder=2, xmax=0.98)
    ax.axhline(0.20, color=ORACLE, ls=":", lw=1.2, zorder=2, xmax=0.98)
    ax.annotate(
        "target prec ≥ 0.85",
        xy=(1.0, 0.85),
        xycoords=("axes fraction", "data"),
        xytext=(6, 0),
        textcoords="offset points",
        va="center",
        ha="left",
        fontsize=9,
        color=WARN,
        clip_on=False,
    )
    ax.annotate(
        "target cov ≥ 0.20",
        xy=(1.0, 0.20),
        xycoords=("axes fraction", "data"),
        xytext=(6, 0),
        textcoords="offset points",
        va="center",
        ha="left",
        fontsize=9,
        color=ORACLE,
        clip_on=False,
    )

    for rect in b1:
        _bar_label(ax, rect, f"{rect.get_height():.3f}", dy_pts=7)
    for rect in b2:
        # Extra lift so 0.850 does not sit on the 0.85 target line
        _bar_label(ax, rect, f"{rect.get_height():.3f}", dy_pts=10)

    ax.set_xticks(x)
    ax.set_xticklabels(methods)
    ax.set_xlim(-0.55, 1.55)
    ax.set_ylim(0, 1.18)
    ax.set_ylabel("Rate")
    ax.set_title(
        "Baseline scoreboard MoE must clear\n"
        "(homology + composition on Phase2 panel — not a MoE product claim)",
        pad=14,
    )
    _grid_y(ax)
    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.14),
        ncol=2,
        frameon=False,
        handles=[b1, b2],
    )
    fig.subplots_adjust(bottom=0.20, right=0.78, top=0.86, left=0.10)
    _save(fig, "fig1_baseline_scoreboard")


def fig2_gap_always_correct() -> None:
    labels = ["Always MoE", "Always BC3", "Oracle\n(MoE ∨ BC3)"]
    rates = [0.3892, 0.5076, 0.5797]
    colors = [MOE, BC3, ORACLE]

    fig, ax = plt.subplots(figsize=(9.2, 5.8))
    bars = ax.bar(np.arange(3), rates, color=colors, width=0.52, zorder=3)
    for rect, r in zip(bars, rates):
        _bar_label(ax, rect, f"{r:.3f}", dy_pts=8, fontsize=11)

    y0, y1 = rates[1], rates[2]
    # Callout entirely to the right of the Oracle bar
    x_ann = 2.72
    ax.plot([x_ann, x_ann], [y0, y1], color=WARN, lw=1.6, solid_capstyle="round", clip_on=False)
    ax.plot([x_ann - 0.08, x_ann + 0.08], [y0, y0], color=WARN, lw=1.6, clip_on=False)
    ax.plot([x_ann - 0.08, x_ann + 0.08], [y1, y1], color=WARN, lw=1.6, clip_on=False)
    ax.text(
        x_ann + 0.16,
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
    ax.set_xlim(-0.55, 3.85)
    ax.set_ylim(0, 0.78)
    ax.set_ylabel("Always-correct rate on formal DIAMOND gaps")
    ax.set_title(
        "MoE still trails composition on DIAMOND-hard genes\n"
        "(n_gap = 21,424; D2 framing)",
        pad=14,
    )
    _grid_y(ax)
    fig.text(
        0.10,
        0.02,
        "Source: team_reviews/artifacts/gap_niche_tier1_d2.* (D2 always-correct rates)\n"
        "Reading: MoE is not a safe default gap filler on current evidence.",
        fontsize=8.5,
        color=MUTED,
        ha="left",
        va="bottom",
    )
    fig.subplots_adjust(bottom=0.16, right=0.82, top=0.86, left=0.12)
    _save(fig, "fig2_gap_always_correct")


def fig3_help_harm() -> None:
    # Axis categories + bar colors carry the meaning; no legend (avoids duplicate n=).
    labels = ["MoE help\n(concordant)", "Comp-only harm\n(broad)"]
    vals = [208, 4081]
    colors = [MOE, WARN]

    fig, ax = plt.subplots(figsize=(7.6, 5.6))
    bars = ax.bar(np.arange(2), vals, color=colors, width=0.48, zorder=3)
    for rect, v in zip(bars, vals):
        _bar_label(ax, rect, f"{v:,}", dy_pts=8, fontsize=12)

    ax.set_xticks(np.arange(2))
    ax.set_xticklabels(labels)
    ax.set_ylabel("Gene count")
    ax.set_ylim(0, 4800)
    ax.set_xlim(-0.55, 1.55)
    ax.set_title(
        "Harm outweighs concordant MoE help\n"
        "harm∶help ≈ 19.6  (blocks MoE-as-default gap filler)",
        pad=14,
    )
    _grid_y(ax)
    fig.text(
        0.5,
        0.03,
        "R_concordant MoE-only help n = 208   ·   Comp-only broad harm n = 4,081",
        ha="center",
        fontsize=9,
        color=MUTED,
    )
    fig.subplots_adjust(bottom=0.16, top=0.86, left=0.14, right=0.96)
    _save(fig, "fig3_concordant_help_harm")


def fig4_blast_ceiling() -> None:
    fig, (ax0, ax1) = plt.subplots(
        1, 2, figsize=(12.4, 6.0), gridspec_kw={"wspace": 0.38}
    )

    arms_a = ["BLAST", "DIAMOND\nultra"]
    cov_a = [0.015, 0.002]
    hit_a = [0.299, 0.188]
    x = np.arange(len(arms_a))
    w = 0.32
    ba = ax0.bar(x - w / 2, hit_a, w, label="Hit rate", color=BLAST, zorder=3)
    bb = ax0.bar(x + w / 2, cov_a, w, label="Gated coverage", color=DIAMOND, zorder=3)

    for rect, h in zip(ba, hit_a):
        _bar_label(ax0, rect, f"{h:.3f}", dy_pts=6, fontsize=9.5)
    # Tiny coverage bars: label above with a short leader so they never sit mid-bar
    for rect, h in zip(bb, cov_a):
        ax0.annotate(
            f"{h:.3f}",
            xy=(rect.get_x() + rect.get_width() / 2, max(h, 0.004)),
            xytext=(0, 28),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=9.5,
            color=DIAMOND,
            arrowprops=dict(arrowstyle="-", color=DIAMOND, lw=0.8),
            zorder=5,
        )

    ax0.set_xticks(x)
    ax0.set_xticklabels(arms_a)
    ax0.set_ylim(0, 0.42)
    ax0.set_ylabel("Rate")
    ax0.set_title("A. Classical search on no_raw_alignment\n(n = 3,471)", pad=10)
    _grid_y(ax0)
    ax0.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.16),
        ncol=2,
        frameon=False,
    )

    arms_b = ["MoE\n(always-call)", "BC3"]
    n_correct = [993, 1323]
    prec = [0.286, 0.381]
    x2 = np.arange(len(arms_b))
    bars = ax1.bar(x2, n_correct, color=[MOE, BC3], width=0.50, zorder=3)
    for rect, n, p in zip(bars, n_correct, prec):
        ax1.annotate(
            f"n = {n}\nprec = {p:.3f}",
            xy=(rect.get_x() + rect.get_width() / 2, rect.get_height()),
            xytext=(0, 8),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=9.5,
            color=INK,
            zorder=5,
        )
    ax1.set_xticks(x2)
    ax1.set_xticklabels(arms_b)
    ax1.set_ylim(0, 1750)
    ax1.set_ylabel("n_correct (always-call style)")
    ax1.set_title("B. MoE still trails BC3 on hard gaps\n(decision: mixed_recovery)", pad=10)
    _grid_y(ax1)

    fig.suptitle(
        "Workstream C — sequence-search ceiling vs MoE/BC3\n"
        "(does not authorize MoE Pass; search is weak here too)",
        fontsize=12.5,
        y=0.99,
    )
    fig.text(
        0.5,
        0.01,
        "Source: team_reviews/artifacts/blast_gap_ceiling.*",
        ha="center",
        fontsize=8.5,
        color=MUTED,
    )
    fig.subplots_adjust(bottom=0.20, top=0.84, left=0.07, right=0.98)
    _save(fig, "fig4_workstream_c_ceiling")


def fig5_moe_roadmap() -> None:
    fig, ax = plt.subplots(figsize=(11.5, 7.6))
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 8.4)
    ax.axis("off")
    ax.set_title(
        "Discussion — paths for MoE to beat BC3 and DIAMOND\n"
        "(research directions; not a DIAMOND-product roadmap)",
        pad=20,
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
            linespacing=1.4,
        )

    # Top row with clear gap under title
    box(
        0.4, 6.45, 3.5, 1.25,
        "Falsified this summer\nfrozen routing → kNN\n(lost to BC3 / unsafe on gaps)",
        "#F6EDE8", WARN, fs=10,
    )
    box(
        7.1, 6.45, 3.5, 1.25,
        "Goal (unchanged)\nMoE-primary annotator\nbeats BC3 & DIAMOND",
        "#E8F2EF", DIAMOND, fs=10,
    )

    arrow_c = "#6B7C88"
    ax.annotate(
        "",
        xy=(6.95, 7.07),
        xytext=(4.05, 7.07),
        arrowprops=dict(arrowstyle="->", color=arrow_c, lw=1.8),
    )
    ax.text(5.5, 7.48, "improve recipe", ha="center", fontsize=10, color=arrow_c)

    # Priority rows: uniform height, even vertical gaps (~0.35)
    rows = [
        (
            4.55, "P0", "#D6E8E2",
            "Hidden / alternate GO representation\n"
            "Family & multidomain endpoints (HMMER ready)",
        ),
        (
            2.90, "P1", "#D9E3EC",
            "Annotation-aware fine-tune / probe\n"
            "Remote-hard curriculum  ·  Protein-LM ceiling on same IDs",
        ),
        (
            1.25, "P2", "#E8E6E2",
            "Better labels  ·  Better pooling\n"
            "Calibrated selective MoE (prec ≥ DIAMOND on called subset)",
        ),
    ]
    for y, pri, fc, text in rows:
        box(0.4, y, 1.0, 1.20, pri, fc, fs=14)
        box(1.7, y, 8.9, 1.20, text, "#F7F9FB", fs=10)

    ax.text(
        0.4,
        0.40,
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
