#!/usr/bin/env python3
"""Generate team status figures for Phase 0 + Phase 1 closeout.

Hard-coded values are taken from LRC reports (verified Jul 6–13, 2026):
  - Phase 0: moe_native / moe_hard_identity summaries (jobs 23747202–23747205)
  - Phase 1: pooling_ablation_summary, family_retrieval_diagnostics,
    multidomain_eval_summary (jobs through 23952110; tip b7d89e2)
"""

from __future__ import annotations

import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
FIG = HERE / "figures"
FIG.mkdir(parents=True, exist_ok=True)

DPI = 180
FONT = {
    "title": 12,
    "subtitle": 9.5,
    "axis": 10,
    "tick": 9,
    "bar": 9,
    "note": 8,
}

C_MOE = "#2980b9"
C_MOE_BEST = "#27ae60"
C_CONTROL = "#7f8c8d"
C_HYBRID = "#8e44ad"
C_ACCENT = "#c0392b"
C_WARN = "#e67e22"

# --- Phase 0 (leave_genus | hard | broad@10) ---
P0_F7 = 0.7612
P0_BC3 = 0.8532

# --- Phase 1 pooling (leave_genus | hard | broad@10) ---
POOLING = [
    ("BC3_aa\n(control)", 0.8532, C_CONTROL),
    ("F7_tertile", 0.7691, C_MOE_BEST),
    ("F7_max", 0.7669, C_MOE),
    ("F7_meanmax", 0.7648, C_MOE),
    ("F7_slide_max", 0.7632, C_MOE),
    ("F7\n(mean)", 0.7612, C_MOE),
]

# Family leave_genus|hard — length-bin weighted (n=9891); Δ matches diagnostics −0.2137
FAM_F7 = 0.0433
FAM_BC3 = 0.2570
FAM_N = 9891

# Multidomain leave_genus|hard — Pfam component metrics (n_scored=3368)
MD_RECALL = [
    ("BC3_aa", 0.2868, 0.2375, C_CONTROL),
    ("F7", 0.0551, 0.0338, C_MOE),
    ("F7_slide_max", 0.0546, 0.0336, C_MOE),
    ("F7_tertile", 0.0526, 0.0327, C_MOE),
]
MD_N = 3368

# Progression board: Δ MoE − BC3_aa (pp) — negative = MoE loses
PROGRESS = [
    ("Phase 0\nbroad\n(mean F7)", -9.20),
    ("Phase 1\nbroad\n(best pooling)", -8.41),
    ("Phase 1\nfamily\n(HMMER Pfam)", -21.37),
    ("Phase 1\nmultidomain\n(full hit@10)", -20.37),
]


def _save(fig: plt.Figure, out: Path) -> Path:
    fig.savefig(out, dpi=DPI, bbox_inches="tight", pad_inches=0.4, facecolor="white")
    plt.close(fig)
    return out


def _subtitle(fig: plt.Figure, text: str, *, y: float = 0.97) -> None:
    fig.text(0.5, y, text, ha="center", va="top", fontsize=FONT["subtitle"], color="#444")


def _footnote(fig: plt.Figure, text: str, *, y: float = 0.02) -> None:
    fig.text(0.5, y, text, ha="center", va="bottom", fontsize=FONT["note"], color="#555")


def _bar_labels(ax, bars, vals, *, fmt: str = "{:.4f}", offset_frac: float = 0.012) -> None:
    lo, hi = ax.get_ylim()
    span = hi - lo
    for bar, val in zip(bars, vals):
        x = bar.get_x() + bar.get_width() / 2
        y = val + span * offset_frac
        ax.text(x, y, fmt.format(val), ha="center", va="bottom",
                fontsize=FONT["bar"], color="#222")


def _genome_display_name(genome_id: str) -> str:
    mapping = {
        "bburgdorferi_b31": "B. burgdorferi",
        "bsubtilis_168": "B. subtilis",
        "bthetaiotaomicron_5482": "B. thetaiotaomicron",
        "ccrescentus_na1000": "C. crescentus",
        "cdifficile_630": "C. difficile",
        "cglutamicum_13032": "C. glutamicum",
        "dradiodurans_r1": "D. radiodurans",
        "ecoli_k12": "E. coli K-12",
        "hpylori_26695": "H. pylori",
        "hsalinarum_nrc1": "H. salinarum",
        "lplantarum_wcfs1": "L. plantarum",
        "mjannaschii_dsm2661": "M. jannaschii",
        "mtb_h37rv": "M. tuberculosis",
        "paeruginosa_pao1": "P. aeruginosa",
        "saureus_nctc8325": "S. aureus",
        "scoelicolor_a32": "S. coelicolor",
        "spneumoniae_tigr4": "S. pneumoniae",
        "synechocystis_6803": "Synechocystis",
        "tthermophilus_hb8": "T. thermophilus",
        "vcholerae_n16961": "V. cholerae",
    }
    return mapping.get(genome_id, genome_id.replace("_", " "))


def fig_cds_per_genome() -> Path:
    out = FIG / "fig5_cds_per_genome.png"
    manifest = HERE.parent / "data" / "genomes_manifest.tsv"
    genomes, counts = [], []
    with open(manifest) as f:
        for row in csv.DictReader(f, delimiter="\t"):
            genomes.append(_genome_display_name(row["genome_id"]))
            counts.append(int(row["n_cds_annotated"]))

    order = np.argsort(counts)
    genomes = [genomes[i] for i in order]
    counts = [counts[i] for i in order]
    mean_c = float(np.mean(counts))

    fig, ax = plt.subplots(figsize=(9, 7.8))
    fig.subplots_adjust(left=0.24, top=0.88, bottom=0.08)
    bars = ax.barh(genomes, counts, color="#16a085", edgecolor="white", height=0.72)
    ax.set_xlabel("Annotated CDS count (from genome manifest)", fontsize=FONT["axis"])
    ax.set_ylabel("Genome", fontsize=FONT["axis"])
    ax.set_title("Evaluation panel: 20 model-organism genomes",
                 fontsize=FONT["title"], fontweight="bold", pad=14)
    _subtitle(fig, f"CDS count range 1,529–8,199 · mean {mean_c:,.0f} · 18 bacteria + 2 archaea")
    ax.axvline(mean_c, color=C_ACCENT, ls="--", lw=1.2, label=f"Mean = {mean_c:,.0f}")
    ax.tick_params(axis="y", labelsize=FONT["tick"])
    ax.tick_params(axis="x", labelsize=FONT["tick"])
    for bar, c in zip(bars, counts):
        ax.text(c + 80, bar.get_y() + bar.get_height() / 2, f"{c:,}",
                va="center", ha="left", fontsize=FONT["note"] - 0.5, color="#333")
    ax.set_xlim(0, max(counts) * 1.14)
    ax.legend(fontsize=FONT["note"], loc="lower right", framealpha=0.95)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    return _save(fig, out)


def fig_phase0_moe_vs_bc3() -> Path:
    """Retain Phase 0 leave_genus context for progression narrative."""
    out = FIG / "fig3_moe_vs_bc3_final.png"
    fig, ax = plt.subplots(figsize=(7.2, 5.0))
    fig.subplots_adjust(top=0.82, bottom=0.14)
    identities = ["hard", "very_hard"]
    f7 = [0.7612, 0.7586]
    bc3 = [0.8532, 0.8428]
    x = np.arange(len(identities))
    width = 0.34
    bars_moe = ax.bar(x - width / 2, f7, width, label="F7 (mean pooling, best MoE)",
                      color=C_MOE, edgecolor="white", linewidth=1)
    bars_bc3 = ax.bar(x + width / 2, bc3, width, label="BC3_aa (amino-acid composition)",
                      color=C_CONTROL, edgecolor="white", linewidth=1)
    ax.set_xticks(x)
    ax.set_xticklabels(identities, fontsize=FONT["tick"])
    ax.set_xlabel("Identity masking setting (MMseqs2 AA clusters)", fontsize=FONT["axis"])
    ax.set_ylabel("Broad-function retrieval@10", fontsize=FONT["axis"])
    ax.set_ylim(0.72, 0.92)
    ax.set_title("Phase 0 baseline: MoE vs composition (Jul 6–9)",
                 fontsize=FONT["title"], fontweight="bold", pad=16)
    _subtitle(fig, "leave_genus split · broad labels · n ≈ 5,063–6,392 queries")
    for i, (a, b) in enumerate(zip(f7, bc3)):
        ax.text(x[i] - width / 2, a + 0.008, f"{a:.4f}", ha="center", fontsize=FONT["bar"])
        ax.text(x[i] + width / 2, b + 0.008, f"{b:.4f}", ha="center", fontsize=FONT["bar"])
        ax.text(x[i], b + 0.028, f"Δ {100 * (a - b):+.1f} pp",
                ha="center", fontsize=FONT["note"], color=C_ACCENT, fontweight="bold")
    ax.legend(fontsize=FONT["note"], loc="lower right", framealpha=0.95)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    _footnote(fig, "Negative Δ = MoE below BC3_aa. This was the Phase 0 primary honest finding.")
    return _save(fig, out)


def fig_pooling_ablation() -> Path:
    out = FIG / "fig6_pooling_ablation.png"
    names = [r[0] for r in POOLING]
    vals = [r[1] for r in POOLING]
    colors = [r[2] for r in POOLING]

    fig, ax = plt.subplots(figsize=(9.5, 5.4))
    fig.subplots_adjust(top=0.80, bottom=0.16)
    bars = ax.bar(names, vals, color=colors, width=0.62, edgecolor="white", linewidth=1.2)
    ax.set_ylim(0.74, 0.88)
    ax.set_ylabel("Broad-function retrieval@10", fontsize=FONT["axis"])
    ax.set_xlabel("Feature view (token aggregation method)", fontsize=FONT["axis"])
    ax.set_title("Phase 1A — Pooling ablation vs composition control",
                 fontsize=FONT["title"], fontweight="bold", pad=18)
    _subtitle(
        fig,
        "leave_genus · hard identity · broad@10 · generated 2026-07-10 · commit ada6651",
    )
    ax.axhline(P0_F7, color=C_WARN, ls="--", lw=1.2, label=f"Phase 0 mean F7 = {P0_F7:.4f}")
    ax.axhline(P0_BC3, color=C_CONTROL, ls=":", lw=1.2, label=f"BC3_aa = {P0_BC3:.4f}")
    _bar_labels(ax, bars, vals)
    # Annotate best MoE gap
    best_moe = 0.7691
    ax.annotate(
        f"Best MoE (tertile)\nstill −{100 * (P0_BC3 - best_moe):.1f} pp vs BC3_aa",
        xy=(1, best_moe), xytext=(2.2, 0.82),
        fontsize=FONT["note"], color=C_ACCENT,
        arrowprops=dict(arrowstyle="->", color=C_ACCENT, lw=1.0),
        ha="left",
    )
    ax.legend(fontsize=FONT["note"], loc="upper right", framealpha=0.95)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    _footnote(
        fig,
        "Pooling variants: max · mean+max · tertile (5′/mid/3′) · slide_max (300 bp windows). "
        "All MoE bars use routing fingerprints only.",
    )
    return _save(fig, out)


def fig_family_and_md() -> Path:
    out = FIG / "fig7_family_and_multidomain.png"
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 5.4))
    fig.subplots_adjust(top=0.78, bottom=0.16, wspace=0.32)

    fig.suptitle(
        "Phase 1B/C — Finer labels and multi-domain retrieval",
        fontsize=FONT["title"], fontweight="bold", y=0.98,
    )
    _subtitle(
        fig,
        "Primary comparison setting: leave_genus · hard identity · MoE F7 vs BC3_aa",
        y=0.92,
    )

    # Left: family hit@10
    ax = axes[0]
    names = ["F7 (MoE)", "BC3_aa"]
    vals = [FAM_F7, FAM_BC3]
    colors = [C_MOE, C_CONTROL]
    bars = ax.bar(names, vals, color=colors, width=0.55, edgecolor="white", linewidth=1.2)
    ax.set_ylim(0, 0.35)
    ax.set_ylabel("Family retrieval@10 (exact Pfam hit)", fontsize=FONT["axis"])
    ax.set_xlabel("Feature view", fontsize=FONT["axis"])
    ax.set_title("Family / HMMER Pfam", fontsize=FONT["axis"], fontweight="bold", pad=10)
    for bar, v in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.008, f"{v:.3f}",
                ha="center", fontsize=FONT["bar"])
    ax.text(
        0.5, 0.30,
        f"Δ = {100 * (FAM_F7 - FAM_BC3):+.1f} pp\n"
        f"95% CI [−22.3, −20.5] pp\nn = {FAM_N:,} queries",
        ha="center", va="top", fontsize=FONT["note"], color=C_ACCENT,
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#fdf2f0", edgecolor=C_ACCENT),
    )
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # Right: multidomain full component hit
    ax = axes[1]
    names = [r[0] for r in MD_RECALL]
    full = [r[2] for r in MD_RECALL]
    colors = [r[3] for r in MD_RECALL]
    bars = ax.bar(names, full, color=colors, width=0.62, edgecolor="white", linewidth=1.2)
    ax.set_ylim(0, 0.32)
    ax.set_ylabel("Full Pfam-component hit@10", fontsize=FONT["axis"])
    ax.set_xlabel("Feature view", fontsize=FONT["axis"])
    ax.set_title("Multidomain (HMMER architecture)", fontsize=FONT["axis"], fontweight="bold", pad=10)
    for bar, v in zip(bars, full):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.008, f"{v:.3f}",
                ha="center", fontsize=FONT["bar"])
    ax.text(
        0.55, 0.28,
        f"F7 − BC3_aa = −20.4 pp\n"
        f"95% CI [−21.9, −18.9] pp\nn = {MD_N:,} scored queries",
        ha="center", va="top", fontsize=FONT["note"], color=C_ACCENT,
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#fdf2f0", edgecolor=C_ACCENT),
    )
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    _footnote(
        fig,
        "Family: exact primary Pfam match in top-10. Multidomain: recall=1 over ≥2 distinct "
        "HMMER Pfam domains (20,667 eval-eligible CDS). Tertile/slide pooling do not help.",
        y=0.03,
    )
    return _save(fig, out)


def fig_md_component_recall() -> Path:
    out = FIG / "fig8_multidomain_component_recall.png"
    names = [r[0] for r in MD_RECALL]
    recall = [r[1] for r in MD_RECALL]
    full = [r[2] for r in MD_RECALL]
    x = np.arange(len(names))
    width = 0.38

    fig, ax = plt.subplots(figsize=(9.2, 5.2))
    fig.subplots_adjust(top=0.80, bottom=0.16)
    b1 = ax.bar(x - width / 2, recall, width, label="Mean component recall@10",
                color=C_MOE, edgecolor="white")
    b2 = ax.bar(x + width / 2, full, width, label="Full component hit@10 (recall = 1)",
                color=C_WARN, edgecolor="white")
    # Recolor BC3 bars slightly by overplotting first group index colors via hatch
    b1[0].set_color(C_CONTROL)
    b2[0].set_color("#95a5a6")

    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=FONT["tick"])
    ax.set_xlabel("Feature view", fontsize=FONT["axis"])
    ax.set_ylabel("Score (fraction of multidomain queries)", fontsize=FONT["axis"])
    ax.set_ylim(0, 0.38)
    ax.set_title("Multidomain metrics by view (HMMER Pfam components)",
                 fontsize=FONT["title"], fontweight="bold", pad=16)
    _subtitle(
        fig,
        f"leave_genus · hard · n = {MD_N:,} eval-eligible queries · commit b7d89e2",
    )
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + 0.008, f"{h:.3f}",
                    ha="center", fontsize=FONT["bar"] - 0.5)
    ax.legend(fontsize=FONT["note"], loc="upper right", framealpha=0.95)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    _footnote(
        fig,
        "Component recall = share of query Pfam domains recovered in the union of top-10 "
        "neighbor architectures. Grey/teal pair on left = BC3_aa control.",
    )
    return _save(fig, out)


def fig_progress_board() -> Path:
    out = FIG / "fig9_phase_progress.png"
    names = [r[0] for r in PROGRESS]
    deltas = [r[1] for r in PROGRESS]
    colors = [C_ACCENT if d < -5 else C_WARN for d in deltas]

    fig, ax = plt.subplots(figsize=(9.5, 5.4))
    fig.subplots_adjust(top=0.80, bottom=0.18)
    y = np.arange(len(names))
    bars = ax.barh(y, deltas, color=colors, edgecolor="white", height=0.62)
    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=FONT["tick"])
    ax.set_xlabel("Paired Δ vs BC3_aa (percentage points)\nNegative = MoE loses to composition",
                  fontsize=FONT["axis"])
    ax.set_xlim(-28, 2)
    ax.axvline(0, color="#222", lw=1.0)
    ax.set_title("Progression vs last Monday (Phase 0 → Phase 1)",
                 fontsize=FONT["title"], fontweight="bold", pad=16)
    _subtitle(
        fig,
        "Same panel (20 genomes) · leave_genus · hard · pre-registered paired comparisons",
    )
    for bar, d in zip(bars, deltas):
        ax.text(d - 0.4, bar.get_y() + bar.get_height() / 2, f"{d:.1f} pp",
                va="center", ha="right", fontsize=FONT["bar"], color="white", fontweight="bold")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    _footnote(
        fig,
        "Phase 1 did not reverse the Phase 0 negative. Pooling helped +0.8 pp vs mean F7 on "
        "broad, but family and multidomain losses are larger than Phase 0 broad.",
        y=0.03,
    )
    return _save(fig, out)


def main() -> None:
    for fn in (
        fig_cds_per_genome,
        fig_phase0_moe_vs_bc3,
        fig_pooling_ablation,
        fig_family_and_md,
        fig_md_component_recall,
        fig_progress_board,
    ):
        print(fn())


if __name__ == "__main__":
    main()
