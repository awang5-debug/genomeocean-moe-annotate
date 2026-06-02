#!/usr/bin/env python3
"""
Generate Figure 1 (model architecture):
  Panel A. MoE architecture
    - Left:  data-flow cartoon (DNA -> BPE -> 12-layer stack -> per-token routing)
    - Right: detailed single MoE block (RMSNorm, GQA, residuals, router, 8 experts,
             top-2 selection, weighted sum)
  Panel B. Experimental probe
    - 5 bacterial genomes -> tokenize -> forward pass -> capture routing
      -> join with per-bp GFF labels -> stats

Usage:
    python scripts/generate_fig1_architecture.py

Outputs:
    experiments/figures/pilot3/fig1_architecture.pdf
    experiments/figures/fig1_architecture.pdf
"""

from __future__ import annotations

import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Circle, Rectangle, Polygon
from matplotlib.lines import Line2D

# ----------------------------------------------------------------------------
# Style
# ----------------------------------------------------------------------------
plt.rcParams.update({
    "font.size": 8,
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
    "axes.linewidth": 0.6,
})

# Color palette -------------------------------------------------------------
C_NORM       = ("#FFF2CC", "#BF9000")  # RMSNorm
C_ATTN       = ("#FCE4D6", "#C65911")  # GQA
C_FFN        = ("#DAE3F3", "#2E75B6")  # Expert FFN (unselected base)
C_FFN_ACTIVE = ("#2E75B6", "#1F4E79")  # Selected expert (saturated fill)
C_ROUTER     = ("#E4D7F5", "#7030A0")  # Router
C_EMBED      = ("#FADADD", "#C00000")  # Embedding
C_OUT        = ("#C5E0B4", "#385723")  # Output / stats
C_CONT       = ("#F7F7F7", "#7F7F7F")  # Container outline
C_GENOME     = ("#FFE8D6", "#BF6900")  # Bacterial genome icon
C_GFF        = ("#E7E6E6", "#595959")  # GFF labels
C_ARROW      = "#222222"
C_RESIDUAL   = "#222222"
C_DATAFLOW   = "#404040"

# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
def rbox(ax, x, y, w, h, fill, edge, text=None, fontsize=8, fontweight="normal",
         textcolor="black", lw=1.0, boxstyle="round,pad=0.02,rounding_size=0.10",
         zorder=2, text_dy=0.0):
    """Rounded box with optional centered text. (x, y) is lower-left."""
    patch = FancyBboxPatch(
        (x, y), w, h, boxstyle=boxstyle,
        facecolor=fill, edgecolor=edge, linewidth=lw, zorder=zorder,
    )
    ax.add_patch(patch)
    if text is not None:
        ax.text(
            x + w / 2, y + h / 2 + text_dy, text,
            ha="center", va="center",
            fontsize=fontsize, fontweight=fontweight, color=textcolor,
            zorder=zorder + 1,
        )
    return patch


def arrow(ax, x0, y0, x1, y1, color=C_DATAFLOW, lw=1.2, mutation=10, zorder=3,
          ls="-"):
    a = FancyArrowPatch(
        (x0, y0), (x1, y1),
        arrowstyle="-|>",
        mutation_scale=mutation,
        color=color,
        linewidth=lw,
        linestyle=ls,
        zorder=zorder,
        shrinkA=0, shrinkB=0,
    )
    ax.add_patch(a)
    return a


def residual_arrow(ax, x_tap, y_tap, y_merge, x_mid, color=C_RESIDUAL, lw=0.9, zorder=3):
    """Draw a residual bypass: tap at (x_tap, y_tap) -> out to (x_mid, y_tap)
    -> up to (x_mid, y_merge) -> back to (x_tap, y_merge)."""
    ax.plot([x_tap, x_mid], [y_tap, y_tap], color=color, lw=lw, zorder=zorder)
    ax.plot([x_mid, x_mid], [y_tap, y_merge], color=color, lw=lw, zorder=zorder)
    a = FancyArrowPatch(
        (x_mid, y_merge), (x_tap, y_merge),
        arrowstyle="-|>", mutation_scale=8, color=color, lw=lw, zorder=zorder,
        shrinkA=0, shrinkB=0,
    )
    ax.add_patch(a)


def circle_node(ax, x, y, r, fill="white", edge="black", text=None, fontsize=10, lw=1.0,
                zorder=4):
    c = Circle((x, y), r, facecolor=fill, edgecolor=edge, linewidth=lw, zorder=zorder)
    ax.add_patch(c)
    if text is not None:
        ax.text(x, y, text, ha="center", va="center", fontsize=fontsize,
                fontweight="bold", zorder=zorder + 1)
    return c


# ----------------------------------------------------------------------------
# Main figure build
# ----------------------------------------------------------------------------
def build_figure():
    # 16:9 canvas (14.4 x 8.1 in -> coords 0..144 x 0..81)
    fig = plt.figure(figsize=(14.4, 8.1))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 144)
    ax.set_ylim(0, 81)
    ax.set_aspect("equal")
    ax.axis("off")

    # Panel letters and titles ------------------------------------------------
    ax.text(2.0, 79.0, "A", fontsize=17, fontweight="bold")
    ax.text(5.0, 79.0, "MoE architecture (sparse-upcycled from GenomeOcean-100M dense)",
            fontsize=11, fontweight="bold", va="center")
    ax.text(2.0, 19.5, "B", fontsize=17, fontweight="bold")
    ax.text(5.0, 19.5, "Annotation-first routing analysis",
            fontsize=11, fontweight="bold", va="center")

    # ========================================================================
    # PANEL A -- right sub-panel: detailed MoE transformer block
    # ========================================================================
    # Container outline for the MoE block
    block_x0, block_y0, block_w, block_h = 84.0, 23.0, 58.0, 53.0
    container = FancyBboxPatch(
        (block_x0, block_y0), block_w, block_h,
        boxstyle="round,pad=0.3,rounding_size=0.8",
        facecolor=C_CONT[0], edgecolor=C_CONT[1],
        linewidth=0.8, linestyle=(0, (4, 3)), zorder=1,
    )
    ax.add_patch(container)
    ax.text(block_x0 + block_w / 2, block_y0 + block_h + 1.2,
            "MoE Transformer block (one of 12 layers)",
            ha="center", va="bottom", fontsize=9.5, fontweight="bold")

    # Center column x (for stacked components)
    cx = block_x0 + block_w / 2
    comp_w = 28.0
    comp_hx = cx - comp_w / 2  # left x of centered component

    # Below-block input (token embedding) -----------------------------------
    embed_y = 20.5
    rbox(ax, cx - 16.0, embed_y - 2.0, 32.0, 3.5,
         *C_EMBED, text="Token embeddings  +  RoPE position",
         fontsize=9.0, fontweight="bold")
    arrow(ax, cx, embed_y + 1.5, cx, 25.5, lw=1.4)

    # RMSNorm 1 --------------------------------------------------------------
    rn1_y = 26.0
    rbox(ax, comp_hx, rn1_y, comp_w, 3.0, *C_NORM,
         text="RMSNorm", fontsize=8.8)
    arrow(ax, cx, rn1_y + 3.0, cx, 31.5, lw=1.4)

    # Grouped-Query Attention -----------------------------------------------
    gqa_y = 32.0
    gqa_h = 5.6
    gqa_w = 38.0
    gqa_x = cx - gqa_w / 2
    rbox(ax, gqa_x, gqa_y, gqa_w, gqa_h, *C_ATTN,
         text="", fontsize=0)
    # Two-line label
    ax.text(cx, gqa_y + gqa_h * 0.62, "Grouped-Query Attention",
            ha="center", va="center", fontsize=8.5, fontweight="bold")
    ax.text(cx, gqa_y + gqa_h * 0.25,
            r"$d_{\mathrm{model}}=768$,  12 heads,  4 KV heads",
            ha="center", va="center", fontsize=7.2, style="italic")

    # Residual 1 merge (+)
    merge1_y = gqa_y + gqa_h + 2.5
    circle_node(ax, cx, merge1_y, 0.9, fill="white", edge="black",
                text="+", fontsize=12)
    # Arrow GQA -> merge
    arrow(ax, cx, gqa_y + gqa_h, cx, merge1_y - 0.9, lw=1.4)
    # Residual bypass 1: from pre-RMSNorm1 input to merge1
    residual_arrow(
        ax,
        x_tap=cx, y_tap=rn1_y - 0.2,
        y_merge=merge1_y,
        x_mid=gqa_x - 3.0,
    )
    # Arrow out of merge1
    arrow(ax, cx, merge1_y + 0.9, cx, merge1_y + 3.5, lw=1.4)

    # RMSNorm 2 --------------------------------------------------------------
    rn2_y = merge1_y + 3.8
    rbox(ax, comp_hx, rn2_y, comp_w, 3.0, *C_NORM,
         text="RMSNorm", fontsize=8.5)
    arrow(ax, cx, rn2_y + 3.0, cx, rn2_y + 6.0, lw=1.4)

    # Router -----------------------------------------------------------------
    rt_y = rn2_y + 6.2
    rt_h = 4.5
    rbox(ax, gqa_x, rt_y, gqa_w, rt_h, *C_ROUTER, text="", fontsize=0)
    ax.text(cx, rt_y + rt_h * 0.66, "Router  (Top-2 Gate)",
            ha="center", va="center", fontsize=8.5, fontweight="bold")
    ax.text(cx, rt_y + rt_h * 0.26,
            r"softmax$(W_{\!r}\,x)$,  keep top 2 of 8 experts",
            ha="center", va="center", fontsize=7.2, style="italic")

    # Router -> experts: fan-out lines
    n_experts = 8
    e_y = rt_y + rt_h + 5.2
    e_w = 5.2
    e_h = 5.4
    e_gap = 1.0
    e_total_w = n_experts * e_w + (n_experts - 1) * e_gap
    e_x0 = cx - e_total_w / 2
    active_set = {2, 6}  # zero-indexed -> E3 and E7
    expert_centers = []
    for i in range(n_experts):
        xi = e_x0 + i * (e_w + e_gap)
        yi = e_y
        active = i in active_set
        fill, edge = (C_FFN_ACTIVE if active else (C_FFN[0], C_FFN[1]))
        alpha = 1.0 if active else 0.45
        # Rounded box for expert
        patch = FancyBboxPatch(
            (xi, yi), e_w, e_h,
            boxstyle="round,pad=0.02,rounding_size=0.18",
            facecolor=fill, edgecolor=edge, linewidth=1.0, zorder=2, alpha=alpha,
        )
        ax.add_patch(patch)
        label = f"E{i+1}"
        ax.text(
            xi + e_w / 2, yi + e_h * 0.68, label,
            ha="center", va="center", fontsize=8.2, fontweight="bold",
            color=("white" if active else "#444444"),
            alpha=(1.0 if active else 0.7),
            zorder=3,
        )
        ax.text(
            xi + e_w / 2, yi + e_h * 0.30, "FFN\nSwiGLU",
            ha="center", va="center", fontsize=5.8,
            color=("white" if active else "#444444"),
            alpha=(1.0 if active else 0.7),
            zorder=3,
        )
        expert_centers.append((xi + e_w / 2, yi))
        # Fan-out line from router top to this expert bottom
        ax.plot(
            [cx, xi + e_w / 2],
            [rt_y + rt_h, yi],
            color=("#1F4E79" if active else "#9AA4B0"),
            lw=(1.3 if active else 0.7),
            alpha=(1.0 if active else 0.6),
            zorder=2,
        )

    # Weighted sum Σ ---------------------------------------------------------
    sigma_y = e_y + e_h + 2.8
    circle_node(ax, cx, sigma_y, 1.05, fill="white", edge="black",
                text=r"$\Sigma$", fontsize=12)
    # Only the two active experts feed the Σ (with saturated line)
    for i in active_set:
        xi, _ = expert_centers[i]
        ax.plot([xi, cx], [e_y + e_h, sigma_y - 1.05],
                color="#1F4E79", lw=1.4, zorder=2)
    # Grey "unused" stubs from other experts to hint they're computed but gated to zero
    for i in range(n_experts):
        if i in active_set:
            continue
        xi, _ = expert_centers[i]
        ax.plot([xi, xi], [e_y + e_h, e_y + e_h + 0.8],
                color="#9AA4B0", lw=0.5, alpha=0.5, zorder=2)
    # Σ label
    ax.text(cx + 2.0, sigma_y, "weighted sum\nof top-2 experts",
            ha="left", va="center", fontsize=6.8, style="italic", color="#444444")

    # Arrow Σ -> merge2
    merge2_y = sigma_y + 3.0
    arrow(ax, cx, sigma_y + 1.05, cx, merge2_y - 0.9, lw=1.4)
    circle_node(ax, cx, merge2_y, 0.9, fill="white", edge="black",
                text="+", fontsize=12)
    # Residual bypass 2: from pre-RMSNorm2 (merge1 out) to merge2
    residual_arrow(
        ax,
        x_tap=cx, y_tap=rn2_y - 0.2,
        y_merge=merge2_y,
        x_mid=gqa_x - 3.0,
    )
    # Output arrow
    arrow(ax, cx, merge2_y + 0.9, cx, block_y0 + block_h - 0.4, lw=1.4)
    ax.text(cx + 1.6, (merge2_y + 0.9 + block_y0 + block_h - 0.4) / 2,
            "to next\nlayer",
            ha="left", va="center", fontsize=7.0, style="italic", color="#444444")

    # Parameter annotation below the block
    ax.text(
        cx, 16.5,
        "714 M total parameters     205 M active per token",
        ha="center", va="center", fontsize=8.8, fontweight="bold",
        color="#1F4E79",
    )

    # ========================================================================
    # PANEL A -- left sub-panel: MoE construction via drop-upcycling
    # ========================================================================
    import numpy as np

    # Sub-panel title
    ax.text(39.0, 76.0,
            "Constructed by drop-upcycling",
            ha="center", va="center", fontsize=9.5, fontweight="bold",
            color="#1F3864")
    ax.text(39.0, 73.8,
            "(Nakamura et al., ICLR 2025)",
            ha="center", va="center", fontsize=7.5, style="italic",
            color="#555555")

    # --- (1) Dense source FFN -----------------------------------------------
    src_x0, src_y0, src_w, src_h = 4.0, 61.5, 70.0, 10.5
    src_container = FancyBboxPatch(
        (src_x0, src_y0), src_w, src_h,
        boxstyle="round,pad=0.2,rounding_size=0.5",
        facecolor="#F7F7F7", edgecolor="#7F7F7F",
        linewidth=0.7, linestyle=(0, (3, 2)), zorder=1,
    )
    ax.add_patch(src_container)
    ax.text(src_x0 + src_w / 2, src_y0 + src_h - 0.8,
            "GenomeOcean-100M (dense)",
            ha="center", va="top", fontsize=7.8, fontweight="bold",
            color="#555555")

    # Single dense FFN with fully-populated weight grid
    ffn_w, ffn_h = 60.0, 7.2
    ffn_x = src_x0 + (src_w - ffn_w) / 2
    ffn_y = src_y0 + 0.8
    rbox(ax, ffn_x, ffn_y, ffn_w, ffn_h,
         "#DAE3F3", "#2E75B6", text="", fontsize=0)
    ax.text(ffn_x + 1.0, ffn_y + ffn_h - 0.5, "dense FFN (SwiGLU)",
            ha="left", va="top", fontsize=7.4, fontweight="bold",
            color="#1F4E79")
    # Fully filled weight grid (denser, more matrix-like)
    d_rows, d_cols = 5, 44
    grid_h = 4.8
    dcell_w = (ffn_w - 2.0) / d_cols
    dcell_h = grid_h / d_rows
    dgx0 = ffn_x + 1.0
    dgy0 = ffn_y + 0.4
    for r in range(d_rows):
        for c in range(d_cols):
            dxc = dgx0 + c * dcell_w
            dyc = dgy0 + r * dcell_h
            ax.add_patch(Rectangle(
                (dxc, dyc), dcell_w * 0.82, dcell_h * 0.78,
                facecolor="#2E75B6", edgecolor="#1F4E79",
                linewidth=0.15, zorder=3,
            ))

    # --- Arrow + label: drop-upcycling step ---------------------------------
    mid_x = src_x0 + src_w / 2
    arrow_top = src_y0 - 0.2
    arrow_bot = 59.4
    arrow(ax, mid_x, arrow_top, mid_x, arrow_bot, lw=1.7)
    ax.text(mid_x + 1.4, (arrow_top + arrow_bot) / 2,
            "copy FFN 8×\nre-initialize $p{=}0.5$ of weights\n"
            r"per copy from $\mathcal{N}(\mu,\sigma^2)$",
            ha="left", va="center", fontsize=6.8, fontweight="bold",
            color="#1F4E79")

    # --- (2) 8 diverse experts grid -----------------------------------------
    rng_mask = np.random.default_rng(7)
    ex_rows, ex_cols = 2, 4
    ex_w, ex_h = 16.0, 7.8
    ex_gap_x, ex_gap_y = 1.2, 1.2
    ex_total_w = ex_cols * ex_w + (ex_cols - 1) * ex_gap_x
    ex_total_h = ex_rows * ex_h + (ex_rows - 1) * ex_gap_y
    ex_x0 = 5.2
    # Leave a top strip inside the container for the sub-title
    title_strip = 2.0
    ex_y_top = arrow_bot - title_strip - 2.4

    # Container around the 8 experts
    pad = 1.4
    container_y0 = ex_y_top - ex_total_h - pad - 0.6
    container_h = ex_total_h + 2 * pad + title_strip + 0.6
    ex_container = FancyBboxPatch(
        (ex_x0 - pad, container_y0),
        ex_total_w + 2 * pad, container_h,
        boxstyle="round,pad=0.2,rounding_size=0.6",
        facecolor="#FAFCFF", edgecolor="#2E75B6",
        linewidth=0.7, linestyle=(0, (3, 2)), zorder=1, alpha=0.9,
    )
    ax.add_patch(ex_container)
    ax.text(ex_x0 + ex_total_w / 2,
            container_y0 + container_h - 0.6,
            "8 diverse FFN experts  (independent masks)",
            ha="center", va="top", fontsize=7.8, fontweight="bold",
            color="#1F4E79")

    for i in range(8):
        rr_i = i // ex_cols
        cc_i = i % ex_cols
        xi = ex_x0 + cc_i * (ex_w + ex_gap_x)
        yi = ex_y_top - (rr_i + 1) * ex_h - rr_i * ex_gap_y
        rbox(ax, xi, yi, ex_w, ex_h, C_FFN[0], C_FFN[1], text="", fontsize=0)
        ax.text(xi + 0.7, yi + ex_h - 0.5, f"E{i+1}",
                ha="left", va="top", fontsize=7.0, fontweight="bold",
                color="#1F4E79")
        # Mini weight grid with ~half cells re-initialized from N(mu, sigma^2).
        # Kept cells: dark blue (original dense weight). Re-initialized cells:
        # peach/orange shades sampled from a small palette to suggest fresh
        # random samples (not zeros).
        m_rows, m_cols = 5, 22
        mcell_w = (ex_w - 1.6) / m_cols
        mcell_h = 0.85
        mgx0 = xi + 0.8
        mgy0 = yi + 0.4
        mask = rng_mask.random((m_rows, m_cols)) > 0.5
        reinit_palette = ["#F4B183", "#F7C8A3", "#E89B6C", "#FAD2B6", "#F1A678"]
        for mr in range(m_rows):
            for mc in range(m_cols):
                mxc = mgx0 + mc * mcell_w
                myc = mgy0 + mr * mcell_h * 0.95
                if mask[mr, mc]:
                    fc, ec = "#2E75B6", "#1F4E79"
                else:
                    # Random orange shade -> suggests fresh Gaussian sample
                    fc = reinit_palette[rng_mask.integers(0, len(reinit_palette))]
                    ec = "#C65911"
                ax.add_patch(Rectangle(
                    (mxc, myc), mcell_w * 0.86, mcell_h * 0.72,
                    facecolor=fc, edgecolor=ec,
                    linewidth=0.15, zorder=3,
                ))

    ex_bot_y = ex_y_top - ex_total_h
    ax.text(ex_x0 + ex_total_w / 2, ex_bot_y - 0.8,
            r"orange cells = re-initialized $\sim \mathcal{N}(\mu,\sigma^2)$"
            "    blue cells = inherited from dense FFN",
            ha="center", va="top", fontsize=6.8, style="italic",
            color="#666666")

    # --- Curved arrow feeding the detailed MoE block ------------------------
    a_start = (ex_x0 + ex_total_w + pad - 0.2, ex_y_top - ex_total_h / 2 + 1.5)
    a_end = (block_x0 - 0.3, block_y0 + block_h * 0.78)
    curved = FancyArrowPatch(
        a_start, a_end,
        arrowstyle="-|>",
        connectionstyle="arc3,rad=-0.22",
        color="#1F4E79", lw=1.6,
        mutation_scale=14, zorder=2,
    )
    ax.add_patch(curved)
    ax.text(79.0, 55.5,
            "initialize MoE\nFFN layer\n(× 12 layers)",
            ha="center", va="center", fontsize=7.0, fontweight="bold",
            color="#1F4E79")

    # ========================================================================
    # PANEL B -- experimental probe strip
    # ========================================================================
    # Horizontal baseline y
    by = 9.5

    # Step 1: 5 bacterial genome icons
    genomes = ["E. coli", "B. subt.", "M. tub.", "P. aer.", "S. aur."]
    g_x0 = 3.0
    g_w = 6.5
    g_gap = 1.0
    for i, g in enumerate(genomes):
        gx = g_x0 + i * (g_w + g_gap)
        # Bacterial rod icon: two stacked ellipses approximated by a rounded rect
        rbox(ax, gx, by - 1.8, g_w, 3.6, C_GENOME[0], C_GENOME[1],
             text=g, fontsize=7.4, fontweight="bold",
             boxstyle="round,pad=0.02,rounding_size=1.3")
    ax.text(g_x0 + (5 * g_w + 4 * g_gap) / 2, by + 2.6,
            "5 bacterial reference genomes\n(GC 33–67%, 2.8–6.3 Mb)",
            ha="center", va="bottom", fontsize=7.8,
            fontweight="bold", color="#8A4A00")

    step1_right = g_x0 + 5 * g_w + 4 * g_gap
    arrow(ax, step1_right + 0.2, by, step1_right + 3.3, by, lw=1.4)

    # Step 2: Tokenize
    s2_x = step1_right + 3.5
    s2_w = 18.0
    rbox(ax, s2_x, by - 2.0, s2_w, 4.0, "#F2F2F2", "#595959",
         text="Tokenize\n1024-tok windows\npurity ≥ 0.8",
         fontsize=7.4)
    arrow(ax, s2_x + s2_w + 0.2, by, s2_x + s2_w + 3.3, by, lw=1.4)

    # Step 3: Forward pass (miniature MoE stack icon)
    s3_x = s2_x + s2_w + 3.5
    s3_w = 14.0
    rbox(ax, s3_x, by - 2.0, s3_w, 4.0, "#FFF6DD", "#BF9000",
         text="Forward pass\nthrough MoE",
         fontsize=7.4, fontweight="bold")
    # Tiny stack inside
    for k in range(5):
        yk = by - 1.1 + k * 0.38
        ax.add_patch(Rectangle((s3_x + 0.8, yk), 1.1, 0.28,
                               facecolor="#DAE3F3", edgecolor="#2E75B6",
                               linewidth=0.4, zorder=4))
    arrow(ax, s3_x + s3_w + 0.2, by, s3_x + s3_w + 3.3, by, lw=1.4)

    # Step 4: Capture routing
    s4_x = s3_x + s3_w + 3.5
    s4_w = 20.0
    rbox(ax, s4_x, by - 2.2, s4_w, 4.4, C_ROUTER[0], C_ROUTER[1],
         text="Capture top-2 routing\nper token, all 12 layers\n(layer, expert) tuples",
         fontsize=7.4)
    arrow(ax, s4_x + s4_w + 0.2, by, s4_x + s4_w + 3.3, by, lw=1.4)

    # Step 5: Merge with GFF + stats
    s5_x = s4_x + s4_w + 3.5
    s5_w = 28.0

    # GFF sub-box (above the arrow line)
    rbox(ax, s5_x, by + 1.0, s5_w, 3.0, C_GFF[0], C_GFF[1],
         text="per-bp GFF labels:  {CDS, rRNA, tRNA, ncRNA, intergenic}",
         fontsize=7.2, fontweight="bold")
    # Stats sub-box (below)
    rbox(ax, s5_x, by - 3.6, s5_w, 3.9, C_OUT[0], C_OUT[1],
         text=r"$P(e\mid c),\ \log_2\!\frac{P(e\mid c)}{P(e)},\ D_{\mathrm{JS}}$"
              "\nG-test + BH-FDR",
         fontsize=7.6)
    # Arrow into the merge from the left
    arrow(ax, s4_x + s4_w + 0.2, by, s5_x - 0.2, by, lw=1.4)
    # Arrow from GFF down into stats
    arrow(ax, s5_x + s5_w / 2, by + 1.0, s5_x + s5_w / 2, by - 0.3,
          lw=1.2, mutation=9, color="#595959")

    # Dashed arrow from detailed MoE block -> Panel B forward pass box
    dashed = FancyArrowPatch(
        (block_x0 - 0.5, block_y0 + 8.0),   # out the left side of the MoE block
        (s3_x + s3_w / 2, by + 1.9),        # into the top of forward-pass box
        arrowstyle="-|>",
        connectionstyle="arc3,rad=0.25",
        linestyle=(0, (5, 3)),
        color="#555555",
        lw=1.2,
        mutation_scale=12,
        zorder=1,
    )
    ax.add_patch(dashed)

    # Outputs ---------------------------------------------------------------
    out_dirs = [
        Path("experiments/figures/pilot3"),
        Path("experiments/figures"),
    ]
    for d in out_dirs:
        d.mkdir(parents=True, exist_ok=True)
    out_main = out_dirs[0] / "fig1_architecture.pdf"
    out_paper = out_dirs[1] / "fig1_architecture.pdf"
    fig.savefig(out_main, bbox_inches="tight", pad_inches=0.05)
    fig.savefig(out_paper, bbox_inches="tight", pad_inches=0.05)
    png = out_dirs[0] / "fig1_architecture.png"
    fig.savefig(png, dpi=180, bbox_inches="tight", pad_inches=0.05)
    print(f"Saved: {out_main}")
    print(f"Saved: {out_paper}")
    print(f"Saved: {png}")
    plt.close(fig)


if __name__ == "__main__":
    build_figure()
