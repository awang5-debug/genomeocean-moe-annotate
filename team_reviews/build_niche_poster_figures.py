#!/usr/bin/env python3
"""Poster figures for MoE niche when DIAMOND and composition both fail.

Sealed sources:
  team_reviews/artifacts/gap_niche_enrichment.json
  team_reviews/artifacts/gap_niche_tier1_d2.json
  team_reviews/poster_data_confirm.json
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch

HERE = Path(__file__).resolve().parent
OUT = HERE / "poster_assets"
REPO = HERE.parent
OUT.mkdir(parents=True, exist_ok=True)

ENRICH = HERE / "artifacts" / "gap_niche_enrichment.json"
TIER1 = HERE / "artifacts" / "gap_niche_tier1_d2.json"
CONFIRM = HERE / "poster_data_confirm.json"

FIGURE_DPI = 200
SAVE_DPI = 600

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Helvetica", "Arial"],
    "font.size": 11,
    "axes.linewidth": 1.0,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.labelsize": 11,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
    "legend.fontsize": 10,
    "figure.dpi": FIGURE_DPI,
    "savefig.dpi": SAVE_DPI,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.22,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})

MOE = "#1F4E5F"
COMP = "#8A9BA8"
DIAMOND = "#2B6E4F"
WARN = "#B85C38"
BOTH = "#4A6FA5"
NEITHER = "#C5CAD0"
RESCUE = "#2A6F7C"
GRID = "#EEF1F4"

SHORT_BROAD = {
    "central-metabolism-enzyme-like": "Central metabolism",
    "transporter-like": "Transporter",
    "transcription-related": "Transcription",
    "phage-mobile-element-related": "Phage / mobile",
    "ribosomal-protein-like": "Ribosomal",
    "defense-system-associated": "Defense",
    "dna-replication-repair-recombination-related": "DNA repl. / repair",
    "energy-metabolism-related": "Energy metabolism",
    "cell-envelope-related": "Cell envelope",
    "secretion-system-related": "Secretion",
    "signal-transduction-like": "Signal transduction",
    "protein-folding-chaperone-like": "Chaperone",
    "cofactor-vitamin-metabolite-biosynthesis-related": "Cofactor / vitamin",
    "membrane-protein-like": "Membrane",
    "rna-metabolism-related": "RNA metabolism",
    "stress-response-related": "Stress response",
    "translation-related": "Translation",
    "biosynthetic-gene-cluster-associated": "BGC-associated",
}

SHORT_PHENO = {
    "postmask_shortfall": "Post-mask shortfall",
    "no_raw_alignment": "No raw alignment",
    "low_qcov": "Low query coverage",
    "low_bitscore": "Low bitscore",
}


def _grid_y(ax):
    ax.yaxis.grid(True, color=GRID, lw=0.85, zorder=0)
    ax.set_axisbelow(True)
    ax.tick_params(length=3.2, width=0.85)


def _grid_x(ax):
    ax.xaxis.grid(True, color=GRID, lw=0.85, zorder=0)
    ax.set_axisbelow(True)
    ax.tick_params(length=3.2, width=0.85)


def _save(fig, stem: str) -> None:
    fig.savefig(OUT / f"{stem}.png", dpi=SAVE_DPI, facecolor="white", edgecolor="none")
    fig.savefig(OUT / f"{stem}.svg", format="svg", facecolor="white", edgecolor="none")
    print(f"  wrote {stem}.png / .svg")


def _stamp(fig, axes) -> None:
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    for i, ax in enumerate(axes):
        bbox = ax.get_tightbbox(renderer).transformed(fig.transFigure.inverted())
        fig.text(
            bbox.x0, min(bbox.y1 + 0.012, 0.995), chr(ord("A") + i),
            fontsize=13, fontweight="bold", va="bottom", ha="left",
        )


def _load() -> tuple[dict, dict, dict]:
    enrich = json.loads(ENRICH.read_text())
    tier1 = json.loads(TIER1.read_text())
    confirm = json.loads(CONFIRM.read_text()) if CONFIRM.is_file() else {}
    return enrich, tier1, confirm


def fig6_rescue_when_both_fail(enrich: dict, confirm: dict) -> None:
    """Core niche definition: MoE among DIAMOND∩composition failures."""
    counts = enrich["counts"]
    rescue = enrich["composition_fail_rescue"]
    gap = (confirm.get("gap_confirm") or {}).get("disagreement") or {
        "both_correct": counts["both"],
        "moe_only": counts["moe_only"],
        "comp_only": counts["comp_only"],
        "neither": counts["neither"],
    }

    fig, axes = plt.subplots(
        1, 2, figsize=(11.4, 4.8),
        gridspec_kw={"width_ratios": [1.0, 1.25]},
    )

    # --- A: composition-fail niche ---
    ax = axes[0]
    n_rescue = int(rescue["n_moe_rescue"])
    n_fail = int(rescue["n_composition_fail_gaps"])
    n_still = n_fail - n_rescue
    pooled = n_rescue / n_fail
    genome_mean = float(rescue["genome_mean_moe_rescue_rate"])

    labels = ["MoE rescue\n(MoE only)", "Still both fail\n(Neither)"]
    vals = np.array([n_rescue, n_still], dtype=float)
    colors = [RESCUE, NEITHER]
    x = np.arange(len(labels))
    bars = ax.bar(x, vals, width=0.62, color=colors, zorder=2)
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Number of genes")
    ax.set_ylim(0, max(vals) * 1.18)
    _grid_y(ax)
    for bar, v in zip(bars, vals):
        ax.text(
            bar.get_x() + bar.get_width() / 2, v + max(vals) * 0.03,
            f"{int(v):,}", ha="center", va="bottom", fontsize=10, fontweight="bold",
        )
    ax.set_title(
        "When DIAMOND and composition both fail\n"
        f"(n = {n_fail:,})   ·   pooled {pooled:.1%}   ·   genome-mean {genome_mean:.1%}",
        fontsize=11, pad=10,
    )

    # --- B: full gap contingency (pie; percentages primary) ---
    ax = axes[1]
    order = [
        ("Both correct", gap["both_correct"], BOTH),
        ("Composition only", gap["comp_only"], COMP),
        ("MoE only", gap["moe_only"], MOE),
        ("Neither", gap["neither"], NEITHER),
    ]
    labs = [lab for lab, _, _ in order]
    vals = np.array([float(v) for _, v, _ in order], dtype=float)
    cols = [c for _, _, c in order]
    total = float(vals.sum())
    pcts = 100.0 * vals / total if total else vals

    def _autopct(pct: float) -> str:
        # Hide tiny slice labels to avoid overlap; legend carries full detail.
        return f"{pct:.1f}%" if pct >= 4.0 else ""

    wedges, texts, autotexts = ax.pie(
        vals,
        colors=cols,
        startangle=90,
        counterclock=False,
        wedgeprops={"linewidth": 1.0, "edgecolor": "white"},
        autopct=_autopct,
        pctdistance=0.62,
        textprops={"fontsize": 10, "fontweight": "bold", "color": "white"},
    )
    for t in autotexts:
        t.set_color("white")
        t.set_fontsize(10)
        t.set_fontweight("bold")

    legend_labels = [
        f"{lab}: {int(v):,} ({p:.1f}%)"
        for lab, v, p in zip(labs, vals, pcts)
    ]
    ax.legend(
        wedges,
        legend_labels,
        loc="center left",
        bbox_to_anchor=(1.02, 0.5),
        frameon=False,
        fontsize=9.5,
        handlelength=1.1,
        handletextpad=0.55,
    )
    ax.set_title(
        "All DIAMOND-gap outcomes\n"
        f"(n = {int(total):,})   ·   MoE niche = MoE only   ·   double failure = Neither",
        fontsize=11, pad=10,
    )
    ax.set_aspect("equal")

    fig.tight_layout(w_pad=2.4, rect=(0, 0, 0.98, 1))
    _stamp(fig, axes)
    _save(fig, "fig6_moe_rescue_when_both_fail")
    plt.close(fig)


def fig7_niche_by_broad_label(enrich: dict) -> None:
    """Where MoE rescues concentrate among composition-fail gaps."""
    levels = enrich["enrichments"]["q2_broad_label_vs_neither"]["levels"]
    rows = []
    for lab, v in levels.items():
        n_pos = int(v.get("n_pos") or 0)
        n_neg = int(v.get("n_neg") or 0)
        if n_pos + n_neg < 50:
            continue
        rows.append({
            "lab": lab,
            "short": SHORT_BROAD.get(lab, lab),
            "n_pos": n_pos,
            "n_neg": n_neg,
            "rate": float(v.get("pos_fraction") or 0.0),
            "gmean": float(v.get("genome_mean_pos_fraction") or 0.0),
        })
    rows.sort(key=lambda r: r["n_pos"], reverse=True)

    # Top classes for share-of-rescues (cover most of 1545)
    top = rows[:6]
    n_top = sum(r["n_pos"] for r in top)
    n_all = sum(int(v.get("n_pos") or 0) for v in levels.values())
    other_n = n_all - n_top

    fig, axes = plt.subplots(
        1, 2, figsize=(11.0, 5.0),
        gridspec_kw={"width_ratios": [1.0, 1.25]},
    )

    # --- A: share of MoE rescues ---
    ax = axes[0]
    share_labs = [r["short"] for r in top] + (["Other"] if other_n else [])
    share_vals = [r["n_pos"] for r in top] + ([other_n] if other_n else [])
    colors_a = [MOE, "#3A6B78", "#5A8792", "#7AA3AC", "#9ABFC6", "#BADBE0", NEITHER][
        : len(share_vals)
    ]
    y = np.arange(len(share_labs))
    ax.barh(y, share_vals, height=0.62, color=colors_a, zorder=2)
    ax.set_yticks(y)
    ax.set_yticklabels(share_labs)
    ax.set_xlabel("MoE-only genes (rescues)")
    ax.set_xlim(0, max(share_vals) * 1.28)
    ax.invert_yaxis()
    _grid_x(ax)
    for yi, v in zip(y, share_vals):
        pct = 100.0 * v / n_all if n_all else 0.0
        ax.text(
            v + max(share_vals) * 0.02, yi,
            f"{v:,}  ({pct:.0f}%)", va="center", fontsize=9.5,
        )
    ax.set_title(
        f"Composition of MoE rescues\n(n = {n_all:,} MoE-only genes)",
        fontsize=11, pad=10,
    )

    # --- B: rescue rate within each class ---
    ax = axes[1]
    # Show classes with ≥80 MoE+Neither genes, sorted by rescue rate
    rate_rows = [r for r in rows if (r["n_pos"] + r["n_neg"]) >= 80]
    rate_rows.sort(key=lambda r: r["rate"], reverse=True)
    rate_rows = rate_rows[:8]
    y = np.arange(len(rate_rows))
    rates = np.array([r["rate"] for r in rate_rows])
    ax.barh(y, rates, height=0.62, color=RESCUE, zorder=2)
    ax.axvline(
        enrich["composition_fail_rescue"]["n_moe_rescue"]
        / enrich["composition_fail_rescue"]["n_composition_fail_gaps"],
        color=WARN, ls="--", lw=1.3, zorder=3,
        label="Overall rescue rate",
    )
    ax.set_yticks(y)
    ax.set_yticklabels([r["short"] for r in rate_rows])
    ax.set_xlabel("MoE rescue rate within class")
    ax.set_xlim(0, 0.85)
    ax.invert_yaxis()
    _grid_x(ax)
    for yi, r in enumerate(rate_rows):
        ax.text(
            r["rate"] + 0.015, yi,
            f"{r['rate']:.0%}  ({r['n_pos']:,}/{r['n_pos']+r['n_neg']:,})",
            va="center", fontsize=9,
        )
    ax.legend(frameon=False, loc="lower right", fontsize=9.5)
    ax.set_title(
        "Rescue rate when both methods fail\n"
        "(MoE only ÷ [MoE only + Neither])",
        fontsize=11, pad=10,
    )

    fig.tight_layout(w_pad=3.5)
    _stamp(fig, axes)
    _save(fig, "fig7_moe_niche_broad_labels")
    plt.close(fig)


def fig8_phenotype_and_help_harm(enrich: dict, tier1: dict) -> None:
    """Gap phenotype niche + absolute help vs harm (why product closed)."""
    pheno = enrich["enrichments"]["q4_gap_phenotype_vs_neither"]["levels"]
    c4 = tier1["c4_phenotype"]
    counts = enrich["counts"]
    oracle = tier1["d2_oracle"]

    fig, axes = plt.subplots(
        1, 2, figsize=(10.6, 4.8),
        gridspec_kw={"width_ratios": [1.2, 1.0]},
    )

    # --- A: phenotype rescue rates ---
    ax = axes[0]
    order = ["low_qcov", "postmask_shortfall", "low_bitscore", "no_raw_alignment"]
    labs = [SHORT_PHENO[k] for k in order]
    rates = [float(pheno[k]["pos_fraction"]) for k in order]
    ns = [
        (int(c4[k]["moe_only"]), int(c4[k]["neither"]))
        for k in order
    ]
    y = np.arange(len(order))
    ax.barh(y, rates, height=0.58, color=RESCUE, zorder=2)
    overall = counts["moe_only"] / (counts["moe_only"] + counts["neither"])
    ax.axvline(overall, color=WARN, ls="--", lw=1.3, zorder=3, label="Overall rescue rate")
    ax.set_yticks(y)
    ax.set_yticklabels(labs)
    ax.set_xlabel("MoE rescue rate within phenotype")
    ax.set_xlim(0, 0.42)
    ax.invert_yaxis()
    _grid_x(ax)
    for yi, (rate, (n_m, n_n)) in enumerate(zip(rates, ns)):
        ax.text(
            rate + 0.012, yi,
            f"{rate:.0%}  ({n_m:,}/{n_m + n_n:,})",
            va="center", fontsize=9.5,
        )
    ax.legend(frameon=False, loc="lower right", fontsize=9.5)
    ax.set_title(
        "Rescue by DIAMOND-gap phenotype\n"
        "(composition-fail genes only)",
        fontsize=11, pad=10,
    )

    # --- B: help vs harm ---
    ax = axes[1]
    help_n = int(counts["moe_only"])
    harm_n = int(counts["comp_only"])
    net = help_n - harm_n
    labels = ["MoE help\n(MoE only)", "MoE harm\n(Comp. only)"]
    vals = np.array([help_n, harm_n], dtype=float)
    colors = [MOE, WARN]
    x = np.arange(len(labels))
    bars = ax.bar(x, vals, width=0.55, color=colors, zorder=2)
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Number of gap genes")
    ax.set_ylim(0, max(vals) * 1.55)
    _grid_y(ax)
    for bar, v in zip(bars, vals):
        ax.text(
            bar.get_x() + bar.get_width() / 2, v + max(vals) * 0.03,
            f"{int(v):,}", ha="center", va="bottom", fontsize=11, fontweight="bold",
        )
    lift = float(oracle["oracle_lift_vs_bc3"])
    ax.text(
        0.5, 0.97,
        f"Net = {net:+,} genes\n"
        f"Oracle lift vs composition ≈ +{100 * lift:.0f} pp",
        transform=ax.transAxes, ha="center", va="top", fontsize=10,
        color="#33404A",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#F7F9FB", edgecolor="#D5DAE0"),
    )
    ax.set_title(
        "Absolute balance on all gaps\n"
        "(why MoE is not the gap product)",
        fontsize=11, pad=10,
    )

    fig.tight_layout(w_pad=3.2)
    _stamp(fig, axes)
    _save(fig, "fig8_niche_phenotype_help_harm")
    plt.close(fig)


def fig9_length_phenotype_localized(enrich: dict, tier1: dict) -> None:
    """Length association is real overall but phenotype-localized (not a shipping niche)."""
    q3 = enrich["enrichments"]["q3_aa_length_vs_neither"]
    within = tier1["length_within_phenotype"]

    fig, axes = plt.subplots(
        1, 2, figsize=(10.4, 4.6),
        gridspec_kw={"width_ratios": [1.0, 1.25]},
    )

    # --- A: overall length means ---
    ax = axes[0]
    labs = ["MoE only", "Neither"]
    means = [float(q3["pos_pooled_mean"]), float(q3["neg_pooled_mean"])]
    colors = [MOE, NEITHER]
    x = np.arange(len(labs))
    bars = ax.bar(x, means, width=0.55, color=colors, zorder=2)
    ax.set_xticks(x)
    ax.set_xticklabels(labs)
    ax.set_ylabel("Mean protein length (aa)")
    label_pad = max(means) * 0.045
    ax.set_ylim(0, max(means) + label_pad + max(means) * 0.18)
    _grid_y(ax)
    for bar, v in zip(bars, means):
        ax.text(
            bar.get_x() + bar.get_width() / 2, v + label_pad,
            f"{v:.0f}", ha="center", va="bottom", fontsize=11, fontweight="bold",
            zorder=3,
        )
    delta = float(q3["genome_mean_delta"])
    ci_lo, ci_hi = float(q3["ci_lo"]), float(q3["ci_hi"])
    # Stats live in the title — never overlap bar value labels.
    ax.set_title(
        "Length: MoE only vs Neither  (composition-fail gaps)\n"
        f"Genome-mean Δ = {delta:+.0f} aa   ·   95% CI [{ci_lo:.0f}, {ci_hi:.0f}]",
        fontsize=11, pad=10,
    )

    # --- B: Δ within phenotype ---
    ax = axes[1]
    order = ["postmask_shortfall", "low_qcov", "no_raw_alignment", "low_bitscore"]
    labs = [SHORT_PHENO[k] for k in order]
    deltas = [float(within[k]["genome_mean_delta"]) for k in order]
    lo = [float(within[k]["ci_lo"]) for k in order]
    hi = [float(within[k]["ci_hi"]) for k in order]
    yerr = np.vstack([
        np.array(deltas) - np.array(lo),
        np.array(hi) - np.array(deltas),
    ])
    y = np.arange(len(order))
    colors = [RESCUE if within[k].get("ci_excludes_0") else COMP for k in order]
    ax.barh(
        y, deltas, height=0.55, color=colors, xerr=yerr,
        error_kw=dict(lw=1.0, color="#333333", capsize=3.5, capthick=1.0),
        zorder=2,
    )
    ax.axvline(0, color="#88919A", lw=1.0, zorder=1)
    ax.set_yticks(y)
    ax.set_yticklabels(labs)
    ax.set_xlabel("Length Δ (MoE only − Neither), aa")
    ax.invert_yaxis()
    _grid_x(ax)
    # Legend outside axes (below), clear of bars and CI whiskers.
    ax.legend(
        handles=[
            Patch(facecolor=RESCUE, label="CI excludes 0"),
            Patch(facecolor=COMP, label="CI includes 0"),
        ],
        frameon=False,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.28),
        ncol=2,
        fontsize=9.5,
        handlelength=1.1,
        handletextpad=0.45,
        columnspacing=1.4,
        borderaxespad=0.0,
    )
    ax.set_title(
        "Length Δ within each phenotype\n"
        "(significant only for post-mask shortfall)",
        fontsize=11, pad=10,
    )

    fig.tight_layout(w_pad=3.2, rect=(0, 0.10, 1, 1))
    _stamp(fig, axes)
    _save(fig, "fig9_length_phenotype_localized")
    plt.close(fig)


def main() -> None:
    enrich, tier1, confirm = _load()
    print("building niche poster figures →", OUT)
    fig6_rescue_when_both_fail(enrich, confirm)
    fig7_niche_by_broad_label(enrich)
    fig8_phenotype_and_help_harm(enrich, tier1)
    fig9_length_phenotype_localized(enrich, tier1)
    for p in sorted(OUT.glob("fig{6,7,8,9}*.png")):
        print(f"  {p.name} ({p.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
