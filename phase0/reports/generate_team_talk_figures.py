#!/usr/bin/env python3
"""Talk-optimized figures (clear labels, legends, less cruft).

Writes to phase0/reports/figures/talk/ — does not overwrite report figures.

Layout rule: put setting line in the *title* (second line), leave room above
the axes, and keep legends inside empty plot space — no free-floating
``fig.text`` that collides with titles.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch

HERE = Path(__file__).resolve().parent
OUT = HERE / "figures" / "talk"
OUT.mkdir(parents=True, exist_ok=True)

DPI = 200
C_MOE = "#2980b9"
C_MOE_BEST = "#27ae60"
C_CONTROL = "#7f8c8d"
C_ACCENT = "#c0392b"
C_WARN = "#e67e22"
C_INCOMPLETE = "#bdc3c7"


def _save(fig, name: str) -> Path:
    path = OUT / name
    fig.savefig(path, dpi=DPI, bbox_inches="tight", pad_inches=0.4, facecolor="white")
    plt.close(fig)
    return path


def _title(ax, main: str, setting: str) -> None:
    """Two-line title with clear separation (no overlapping fig.text)."""
    ax.set_title(f"{main}\n{setting}", fontsize=13, fontweight="bold",
                 pad=14, linespacing=1.45, color="#1a1a2e")


def fig_rq1_phase0() -> Path:
    fig, ax = plt.subplots(figsize=(8.4, 5.0))
    fig.subplots_adjust(top=0.82, bottom=0.14, left=0.12, right=0.97)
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
    ax.set_ylim(0.68, 0.94)
    _title(ax, "RQ1 — Mean F7 vs composition (Phase 0)",
           "Setting: leave_genus  ·  broad labels")
    for i, (a, b) in enumerate(zip(f7, bc3)):
        ax.text(x[i] - w / 2, a + 0.012, f"{a:.3f}", ha="center", fontsize=11)
        ax.text(x[i] + w / 2, b + 0.012, f"{b:.3f}", ha="center", fontsize=11)
        ax.text(x[i], 0.915, f"Δ {100 * (a - b):+.1f} pp",
                ha="center", fontsize=11, color=C_ACCENT, fontweight="bold")
    ax.legend(loc="lower right", fontsize=10, framealpha=0.95,
              borderpad=0.6, labelspacing=0.4)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    return _save(fig, "talk_fig_rq1_phase0.png")


def fig_rq2_pooling() -> Path:
    names = ["BC3_aa\n(control)", "F7\ntertile", "F7\nmax", "F7\nmean+max",
             "F7\nslide_max", "F7\nmean"]
    vals = [0.8532, 0.7691, 0.7669, 0.7648, 0.7632, 0.7612]
    colors = [C_CONTROL, C_MOE_BEST, C_MOE, C_MOE, C_MOE, C_MOE]

    fig, ax = plt.subplots(figsize=(9.2, 5.2))
    fig.subplots_adjust(top=0.80, bottom=0.22, left=0.10, right=0.97)
    bars = ax.bar(names, vals, color=colors, width=0.65, edgecolor="white")
    ax.set_ylim(0.72, 0.92)
    ax.set_ylabel("Broad retrieval@10", fontsize=12)
    _title(ax, "RQ2 — Pooling ablations (Phase 1A)",
           "Setting: leave_genus  ·  hard  ·  broad@10")
    ax.axhline(0.7612, color=C_WARN, ls="--", lw=1.3, label="Phase 0 mean F7 = 0.761")
    ax.axhline(0.8532, color=C_CONTROL, ls=":", lw=1.3, label="BC3_aa = 0.853")
    for bar, v in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.005, f"{v:.3f}",
                ha="center", fontsize=10)
    # Callout bottom-left of axes (away from legend)
    ax.text(
        0.02, 0.08,
        "Best MoE (tertile) still −8.4 pp vs BC3_aa",
        transform=ax.transAxes, ha="left", va="bottom", fontsize=11,
        color=C_ACCENT, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.4", facecolor="#fdf2f0", edgecolor=C_ACCENT),
    )
    ax.legend(loc="upper right", fontsize=9, framealpha=0.95,
              borderpad=0.55, labelspacing=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.text(
        0.5, 0.03,
        "Pooling: tertile = 5′ / mid / 3′   ·   slide_max = 300 bp windows   ·   MoE = routing only",
        ha="center", fontsize=9, color="#555",
    )
    return _save(fig, "talk_fig_rq2_pooling.png")


def fig_rq3_family_md() -> Path:
    fig, axes = plt.subplots(1, 2, figsize=(10.2, 5.0))
    fig.subplots_adjust(top=0.80, bottom=0.16, wspace=0.32, left=0.08, right=0.98)
    fig.suptitle(
        "RQ3–RQ4 — Family and multidomain\n"
        "Setting: leave_genus  ·  hard  ·  F7 vs BC3_aa",
        fontsize=13, fontweight="bold", y=0.98, linespacing=1.45,
    )

    ax = axes[0]
    names = ["F7 (MoE)", "BC3_aa"]
    vals = [0.0433, 0.2570]
    bars = ax.bar(names, vals, color=[C_MOE, C_CONTROL], width=0.55, edgecolor="white")
    ax.set_ylim(0, 0.40)
    ax.set_ylabel("Family@10 (exact Pfam)", fontsize=11)
    ax.set_title("Family / HMMER Pfam", fontsize=12, fontweight="bold", pad=8)
    for bar, v in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.012, f"{v:.3f}",
                ha="center", fontsize=11)
    ax.legend(
        handles=[
            Patch(facecolor=C_MOE, edgecolor="white", label="F7 (MoE)"),
            Patch(facecolor=C_CONTROL, edgecolor="white", label="BC3_aa"),
        ],
        loc="upper left", fontsize=9, framealpha=0.95,
    )
    ax.text(0.55, 0.45, "Δ = −21.4 pp\nn = 9,891", transform=ax.transAxes,
            ha="center", fontsize=11, color=C_ACCENT, fontweight="bold")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax = axes[1]
    names = ["BC3_aa", "F7", "F7_slide", "F7_tert"]
    full = [0.2375, 0.0338, 0.0336, 0.0327]
    colors = [C_CONTROL, C_MOE, C_MOE, C_MOE]
    bars = ax.bar(names, full, color=colors, width=0.6, edgecolor="white")
    ax.set_ylim(0, 0.34)
    ax.set_ylabel("Full Pfam-component hit@10", fontsize=11)
    ax.set_title("Multidomain", fontsize=12, fontweight="bold", pad=8)
    for bar, v in zip(bars, full):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.01, f"{v:.3f}",
                ha="center", fontsize=10)
    ax.text(0.58, 0.55, "F7 − BC3 = −20.4 pp\nn = 3,368", transform=ax.transAxes,
            ha="center", fontsize=11, color=C_ACCENT, fontweight="bold")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    fig.text(
        0.5, 0.02,
        "Left: exact primary Pfam in top-10.   Right: recover all distinct query Pfams in top-10 union.",
        ha="center", fontsize=9, color="#555",
    )
    return _save(fig, "talk_fig_rq3_family_md.png")


def fig_rq4_recall() -> Path:
    from matplotlib.legend_handler import HandlerTuple

    names = ["BC3_aa", "F7", "F7_slide_max", "F7_tertile"]
    recall = [0.2868, 0.0551, 0.0546, 0.0526]
    full = [0.2375, 0.0338, 0.0336, 0.0327]
    x = np.arange(len(names))
    w = 0.36
    c_recall_ctrl = C_CONTROL          # dark gray
    c_full_ctrl = "#95a5a6"            # light gray
    c_recall_moe = C_MOE               # blue
    c_full_moe = C_WARN                # orange

    fig, ax = plt.subplots(figsize=(9.0, 5.0))
    fig.subplots_adjust(top=0.80, bottom=0.18, left=0.11, right=0.97)
    # BC3 control pair
    ax.bar(x[0] - w / 2, recall[0], w, color=c_recall_ctrl, edgecolor="white")
    ax.bar(x[0] + w / 2, full[0], w, color=c_full_ctrl, edgecolor="white")
    # MoE views
    b1 = ax.bar(x[1:] - w / 2, recall[1:], w, color=c_recall_moe, edgecolor="white")
    b2 = ax.bar(x[1:] + w / 2, full[1:], w, color=c_full_moe, edgecolor="white")
    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=11)
    ax.set_ylabel("Fraction of multidomain queries", fontsize=12)
    ax.set_ylim(0, 0.42)
    _title(ax, "RQ4 — Multidomain component recovery",
           "Setting: leave_genus  ·  hard  ·  n = 3,368")

    for xpos, h in (
        (x[0] - w / 2, recall[0]),
        (x[0] + w / 2, full[0]),
        *[(bar.get_x() + bar.get_width() / 2, bar.get_height()) for bar in list(b1) + list(b2)],
    ):
        ax.text(xpos, h + 0.01, f"{h:.3f}", ha="center", fontsize=9)

    # Dual-color legend: each metric shows control + MoE colors
    h_recall = (Patch(facecolor=c_recall_ctrl, edgecolor="white"),
                Patch(facecolor=c_recall_moe, edgecolor="white"))
    h_full = (Patch(facecolor=c_full_ctrl, edgecolor="white"),
              Patch(facecolor=c_full_moe, edgecolor="white"))
    ax.legend(
        [h_recall, h_full],
        [
            "Mean component recall@10  (dark gray = BC3, blue = MoE)",
            "Full hit@10  (light gray = BC3, orange = MoE)",
        ],
        handler_map={tuple: HandlerTuple(ndivide=None)},
        loc="upper right", fontsize=9, framealpha=0.95, borderpad=0.55,
        handlelength=2.6,
    )
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.text(
        0.5, 0.03,
        "Recall = share of a query’s Pfam domains found in the union of its top-10 neighbors.  "
        "Full hit = recall of 1.0.",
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

    fig, ax = plt.subplots(figsize=(9.0, 5.0))
    fig.subplots_adjust(top=0.80, bottom=0.14, left=0.24, right=0.90)
    y = np.arange(len(labels))
    ax.barh(y, deltas, color=C_ACCENT, edgecolor="white", height=0.58)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=11)
    ax.set_xlabel("Paired Δ (MoE − BC3_aa), percentage points", fontsize=12)
    ax.set_xlim(-28, 5)
    ax.axvline(0, color="#222", lw=1.0)
    _title(ax, "All primary endpoints",
           "Negative = MoE loses  ·  leave_genus  ·  hard")
    for yi, d in zip(y, deltas):
        ax.text(d - 0.7, yi, f"{d:.1f} pp", va="center", ha="right",
                fontsize=11, color=C_ACCENT, fontweight="bold")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    return _save(fig, "talk_fig_progress.png")


def fig_rq5_composition_weak() -> Path:
    """Phase 1B regimes A/C (Fail) + B incomplete + QC note."""
    # A: LRC critical review numbers; C: Δ from same review
    # C absolute rates not published in review table — show Δ panel primarily,
    # and A hit rates on the left.
    fig, axes = plt.subplots(1, 2, figsize=(10.4, 5.0))
    fig.subplots_adjust(top=0.78, bottom=0.18, wspace=0.35, left=0.08, right=0.98)
    fig.suptitle(
        "RQ5 — Composition-weak niches (Phase 1B)\n"
        "Setting: leave_genus  ·  hard  ·  F7 vs BC3_aa",
        fontsize=13, fontweight="bold", y=0.98, linespacing=1.45,
    )

    # Left: Regime A absolute hit@10
    ax = axes[0]
    names = ["F7 (MoE)", "BC3_aa"]
    vals = [0.0498, 0.2025]
    bars = ax.bar(names, vals, color=[C_MOE, C_CONTROL], width=0.55, edgecolor="white")
    ax.set_ylim(0, 0.28)
    ax.set_ylabel("Family hit@10", fontsize=11)
    ax.set_title("A — remote_family\nn = 3,417", fontsize=12, fontweight="bold", pad=8,
                 linespacing=1.3)
    for bar, v in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.008, f"{v:.3f}",
                ha="center", fontsize=11)
    ax.text(0.5, 0.78, "Δ = −15.3 pp", transform=ax.transAxes,
            ha="center", fontsize=12, color=C_ACCENT, fontweight="bold")
    ax.legend(
        handles=[
            Patch(facecolor=C_MOE, edgecolor="white", label="F7 (MoE)"),
            Patch(facecolor=C_CONTROL, edgecolor="white", label="BC3_aa"),
        ],
        loc="upper right", fontsize=9, framealpha=0.95,
    )
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # Right: paired Δ across regimes
    ax = axes[1]
    regs = ["A\nremote_family", "C\nhypo+HMMER", "B\nshort fragment"]
    deltas = [-15.28, -21.01, np.nan]
    y = np.arange(len(regs))
    colors = [C_ACCENT, C_ACCENT, C_INCOMPLETE]
    for yi, d, c in zip(y, deltas, colors):
        if d == d:  # finite
            ax.barh(yi, d, color=c, edgecolor="white", height=0.55)
            ax.text(d - 0.5, yi, f"{d:.1f} pp", va="center", ha="right",
                    fontsize=11, color=C_ACCENT, fontweight="bold")
        else:
            # incomplete stub
            ax.barh(yi, -2.5, color=C_INCOMPLETE, edgecolor="#7f8c8d",
                    height=0.55, hatch="//")
            ax.text(-3.2, yi, "incomplete", va="center", ha="right",
                    fontsize=10, color="#555", style="italic")
    ax.set_yticks(y)
    ax.set_yticklabels(regs, fontsize=10)
    ax.set_xlabel("Paired Δ hit@10 (pp)", fontsize=11)
    ax.set_xlim(-28, 2)
    ax.axvline(0, color="#222", lw=1.0)
    ax.set_title("Paired gap by regime\n(negative = MoE loses)", fontsize=12,
                 fontweight="bold", pad=8, linespacing=1.3)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    fig.text(
        0.5, 0.03,
        "Jul 14 QC: 21.8% zero-id on A slice (descriptive; older AC slice)  ·  "
        "Verdict: Fail on A±C; B incomplete  ·  no P0-B",
        ha="center", fontsize=9, color="#555",
    )
    return _save(fig, "talk_fig_rq5_composition_weak.png")


def fig_background_retrieval() -> Path:
    """Junho clustering intuition → labeled atlas + kNN annotation."""
    rng = np.random.default_rng(7)
    centers = np.array([[0.2, 0.25], [0.75, 0.3], [0.5, 0.75]])
    colors = [C_MOE, C_MOE_BEST, "#8e44ad"]
    labels = ["function A", "function B", "function C"]
    pts, cols = [], []
    for c, col in zip(centers, colors):
        cloud = c + 0.07 * rng.standard_normal((28, 2))
        pts.append(cloud)
        cols.extend([col] * 28)
    atlas = np.vstack(pts)
    query = np.array([0.42, 0.38])
    nn = np.argsort(np.linalg.norm(atlas - query, axis=1))[:8]

    def _panel(ax, *, highlight: bool, title: str, caption: str) -> None:
        ax.set_xlim(-0.05, 1.05)
        ax.set_ylim(-0.05, 1.05)
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)
        for p, c in zip(atlas, cols):
            ax.scatter(*p, s=36, c=c, alpha=0.55, edgecolors="none", zorder=2)
        for col, lab in zip(colors, labels):
            ax.scatter([], [], c=col, s=50, label=f"Atlas · {lab}")
        ax.scatter(*query, s=140, c=C_ACCENT, marker="*", zorder=5,
                   label="Query (unlabeled)")
        if highlight:
            for j in nn:
                ax.plot([query[0], atlas[j, 0]], [query[1], atlas[j, 1]],
                        color=C_ACCENT, alpha=0.35, lw=1.2, zorder=3)
                ax.scatter(*atlas[j], s=70, facecolors="none", edgecolors=C_ACCENT,
                           linewidths=1.6, zorder=4)
            ax.text(
                0.02, 0.98,
                "Top-k atlas neighbors\nvote → predicted label",
                transform=ax.transAxes, ha="left", va="top", fontsize=10,
                color="#1a1a2e",
                bbox=dict(boxstyle="round,pad=0.35", facecolor="#fdf2f0",
                          edgecolor=C_ACCENT, alpha=0.95),
            )
        ax.set_title(title, fontsize=11, fontweight="bold", pad=8)
        ax.legend(loc="lower right", fontsize=8, framealpha=0.95, markerscale=0.9)
        ax.text(0.5, -0.02, caption, transform=ax.transAxes, ha="center",
                va="top", fontsize=9, color="#555")

    fig, axes = plt.subplots(1, 2, figsize=(10.6, 4.6))
    fig.subplots_adjust(wspace=0.08, top=0.80, bottom=0.12, left=0.03, right=0.98)
    fig.suptitle(
        "From clustering signal → retrieval-based annotation\n"
        "Shared idea: nearby points in MoE feature space share biology",
        fontsize=13, fontweight="bold", y=0.98, linespacing=1.35,
    )
    _panel(
        axes[0], highlight=False,
        title="Junho: routing fingerprints → UMAP / Leiden",
        caption="Does MoE routing geometry form function-related clusters?",
    )
    _panel(
        axes[1], highlight=True,
        title="This work: labeled atlas + knN → annotate query",
        caption="If neighbors share labels, transfer those labels to a new CDS.",
    )
    # fix typo knN -> kNN
    axes[1].set_title("This work: labeled atlas + kNN → annotate query",
                      fontsize=11, fontweight="bold", pad=8)
    return _save(fig, "talk_fig_background_retrieval.png")


def main() -> None:
    for fn in (
        fig_background_retrieval,
        fig_rq1_phase0,
        fig_rq2_pooling,
        fig_rq3_family_md,
        fig_rq4_recall,
        fig_progress,
        fig_rq5_composition_weak,
    ):
        print(fn())


if __name__ == "__main__":
    main()
