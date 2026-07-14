#!/usr/bin/env python3
"""Talk-optimized figures (clear labels, legends, less cruft).

Writes to phase0/reports/figures/talk/ — does not overwrite report figures.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE / "figures" / "talk"
OUT.mkdir(parents=True, exist_ok=True)

DPI = 200
C_MOE = "#2980b9"
C_MOE_BEST = "#27ae60"
C_CONTROL = "#7f8c8d"
C_ACCENT = "#c0392b"
C_WARN = "#e67e22"


def _save(fig, name: str) -> Path:
    path = OUT / name
    fig.savefig(path, dpi=DPI, bbox_inches="tight", pad_inches=0.35, facecolor="white")
    plt.close(fig)
    return path


def fig_rq1_phase0() -> Path:
    fig, ax = plt.subplots(figsize=(8.2, 4.6))
    fig.subplots_adjust(top=0.82, bottom=0.16, left=0.12, right=0.96)
    identities = ["hard", "very_hard"]
    f7 = [0.7612, 0.7586]
    bc3 = [0.8532, 0.8428]
    x = np.arange(len(identities))
    w = 0.34
    ax.bar(x - w / 2, f7, w, label="F7 (MoE, mean pooling)",
           color=C_MOE, edgecolor="white")
    ax.bar(x + w / 2, bc3, w, label="BC3_aa (AA composition)",
           color=C_CONTROL, edgecolor="white")
    ax.set_xticks(x)
    ax.set_xticklabels(identities, fontsize=12)
    ax.set_xlabel("Identity masking", fontsize=12)
    ax.set_ylabel("Broad retrieval@10", fontsize=12)
    ax.set_ylim(0.70, 0.92)
    ax.set_title("RQ1 — Mean F7 vs composition (Phase 0)", fontsize=14, fontweight="bold", pad=10)
    fig.text(0.5, 0.88, "leave_genus · broad labels", ha="center", fontsize=11, color="#444")
    for i, (a, b) in enumerate(zip(f7, bc3)):
        ax.text(x[i] - w / 2, a + 0.01, f"{a:.3f}", ha="center", fontsize=11)
        ax.text(x[i] + w / 2, b + 0.01, f"{b:.3f}", ha="center", fontsize=11)
        ax.text(x[i], 0.90, f"Δ {100 * (a - b):+.1f} pp",
                ha="center", fontsize=11, color=C_ACCENT, fontweight="bold")
    ax.legend(loc="lower right", fontsize=10, framealpha=0.95)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    return _save(fig, "talk_fig_rq1_phase0.png")


def fig_rq2_pooling() -> Path:
    names = ["BC3_aa\n(control)", "F7\ntertile", "F7\nmax", "F7\nmean+max",
             "F7\nslide_max", "F7\nmean"]
    vals = [0.8532, 0.7691, 0.7669, 0.7648, 0.7632, 0.7612]
    colors = [C_CONTROL, C_MOE_BEST, C_MOE, C_MOE, C_MOE, C_MOE]

    fig, ax = plt.subplots(figsize=(9.0, 4.8))
    fig.subplots_adjust(top=0.80, bottom=0.20, left=0.10, right=0.97)
    bars = ax.bar(names, vals, color=colors, width=0.65, edgecolor="white")
    ax.set_ylim(0.74, 0.90)
    ax.set_ylabel("Broad retrieval@10", fontsize=12)
    ax.set_title("RQ2 — Pooling ablations (Phase 1A)", fontsize=14, fontweight="bold", pad=10)
    fig.text(0.5, 0.86, "leave_genus · hard · broad@10", ha="center", fontsize=11, color="#444")
    ax.axhline(0.7612, color=C_WARN, ls="--", lw=1.2, label="Phase 0 mean F7")
    ax.axhline(0.8532, color=C_CONTROL, ls=":", lw=1.2, label="BC3_aa")
    for bar, v in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.004, f"{v:.3f}",
                ha="center", fontsize=10)
    # Gap callout in empty upper-left, away from legend
    ax.text(
        0.02, 0.97,
        "Best MoE (tertile)\nstill −8.4 pp vs BC3_aa",
        transform=ax.transAxes, ha="left", va="top", fontsize=11,
        color=C_ACCENT, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#fdf2f0", edgecolor=C_ACCENT),
    )
    ax.legend(loc="upper right", fontsize=9, framealpha=0.95)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.text(
        0.5, 0.02,
        "Pooling: tertile = 5′/mid/3′ · slide_max = 300 bp windows · all MoE = routing only",
        ha="center", fontsize=9, color="#555",
    )
    return _save(fig, "talk_fig_rq2_pooling.png")


def fig_rq3_family_md() -> Path:
    fig, axes = plt.subplots(1, 2, figsize=(10.0, 4.6))
    fig.subplots_adjust(top=0.78, bottom=0.16, wspace=0.35, left=0.08, right=0.98)
    fig.suptitle("RQ3–RQ4 — Family and multidomain", fontsize=14, fontweight="bold", y=0.98)
    fig.text(0.5, 0.88, "leave_genus · hard · F7 vs BC3_aa", ha="center", fontsize=11, color="#444")

    ax = axes[0]
    names = ["F7 (MoE)", "BC3_aa"]
    vals = [0.0433, 0.2570]
    bars = ax.bar(names, vals, color=[C_MOE, C_CONTROL], width=0.55, edgecolor="white")
    ax.set_ylim(0, 0.38)
    ax.set_ylabel("Family@10 (exact Pfam)", fontsize=11)
    ax.set_title("Family / HMMER Pfam", fontsize=12, fontweight="bold")
    for bar, v in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.01, f"{v:.3f}",
                ha="center", fontsize=11)
    ax.legend(
        handles=[
            plt.Line2D([0], [0], color=C_MOE, lw=8, label="F7 (MoE)"),
            plt.Line2D([0], [0], color=C_CONTROL, lw=8, label="BC3_aa"),
        ],
        loc="upper left", fontsize=9, framealpha=0.95,
    )
    ax.text(0.5, 0.55, "Δ = −21.4 pp\nn = 9,891", transform=ax.transAxes,
            ha="center", fontsize=11, color=C_ACCENT, fontweight="bold")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax = axes[1]
    names = ["BC3_aa", "F7", "F7_slide", "F7_tert"]
    full = [0.2375, 0.0338, 0.0336, 0.0327]
    colors = [C_CONTROL, C_MOE, C_MOE, C_MOE]
    bars = ax.bar(names, full, color=colors, width=0.6, edgecolor="white")
    ax.set_ylim(0, 0.32)
    ax.set_ylabel("Full Pfam-component hit@10", fontsize=11)
    ax.set_title("Multidomain", fontsize=12, fontweight="bold")
    for bar, v in zip(bars, full):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.008, f"{v:.3f}",
                ha="center", fontsize=10)
    ax.text(0.55, 0.72, "F7 − BC3 = −20.4 pp\nn = 3,368", transform=ax.transAxes,
            ha="center", fontsize=11, color=C_ACCENT, fontweight="bold")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    fig.text(
        0.5, 0.02,
        "Left: exact primary Pfam in top-10. Right: recover all distinct query Pfams in top-10 union.",
        ha="center", fontsize=9, color="#555",
    )
    return _save(fig, "talk_fig_rq3_family_md.png")


def fig_rq4_recall() -> Path:
    names = ["BC3_aa", "F7", "F7_slide_max", "F7_tertile"]
    recall = [0.2868, 0.0551, 0.0546, 0.0526]
    full = [0.2375, 0.0338, 0.0336, 0.0327]
    x = np.arange(len(names))
    w = 0.36

    fig, ax = plt.subplots(figsize=(8.8, 4.6))
    fig.subplots_adjust(top=0.80, bottom=0.18, left=0.11, right=0.97)
    b1 = ax.bar(x - w / 2, recall, w, label="Mean component recall@10",
                color=C_MOE, edgecolor="white")
    b2 = ax.bar(x + w / 2, full, w, label="Full hit@10 (recall = 1)",
                color=C_WARN, edgecolor="white")
    b1[0].set_color(C_CONTROL)
    b2[0].set_color("#95a5a6")
    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=11)
    ax.set_ylabel("Fraction of multidomain queries", fontsize=12)
    ax.set_ylim(0, 0.40)
    ax.set_title("RQ4 — Multidomain component recovery", fontsize=14, fontweight="bold", pad=10)
    fig.text(0.5, 0.86, "leave_genus · hard · n = 3,368", ha="center", fontsize=11, color="#444")
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + 0.008, f"{h:.3f}",
                    ha="center", fontsize=9)
    ax.legend(loc="upper right", fontsize=10, framealpha=0.95)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.text(
        0.5, 0.02,
        "Grey pair = BC3_aa control. Recall = share of query Pfams recovered from top-10 neighbors.",
        ha="center", fontsize=9, color="#555",
    )
    return _save(fig, "talk_fig_rq4_recall.png")


def fig_progress() -> Path:
    labels = [
        "Phase 0 broad\n(mean F7)",
        "Phase 1 broad\n(best pooling)",
        "Phase 1 family\n(HMMER Pfam)",
        "Phase 1 multidomain\n(full hit@10)",
    ]
    deltas = [-9.20, -8.41, -21.37, -20.37]

    fig, ax = plt.subplots(figsize=(8.8, 4.6))
    fig.subplots_adjust(top=0.80, bottom=0.16, left=0.22, right=0.88)
    y = np.arange(len(labels))
    ax.barh(y, deltas, color=C_ACCENT, edgecolor="white", height=0.58)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=11)
    ax.set_xlabel("Paired Δ (MoE − BC3_aa), percentage points", fontsize=12)
    ax.set_xlim(-28, 4)
    ax.axvline(0, color="#222", lw=1.0)
    ax.set_title("All primary endpoints", fontsize=14, fontweight="bold", pad=10)
    fig.text(
        0.5, 0.86,
        "Negative = MoE loses to composition · leave_genus · hard",
        ha="center", fontsize=11, color="#444",
    )
    for yi, d in zip(y, deltas):
        # Label to the left of bar tip, outside the fill
        ax.text(d - 0.6, yi, f"{d:.1f} pp", va="center", ha="right",
                fontsize=11, color=C_ACCENT, fontweight="bold")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    return _save(fig, "talk_fig_progress.png")


def main() -> None:
    for fn in (fig_rq1_phase0, fig_rq2_pooling, fig_rq3_family_md, fig_rq4_recall, fig_progress):
        print(fn())


if __name__ == "__main__":
    main()
