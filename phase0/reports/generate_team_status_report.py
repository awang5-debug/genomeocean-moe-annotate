#!/usr/bin/env python3
"""Generate team status figures for phase0 MoE retrieval prototype.

Data sources (verified Jul 6, 2026 — LRC jobs 23747202–23747205):
  - moe_native_summary.md / job 23747203
  - moe_hard_identity_summary.md / job 23747204
  - Head-to-head job 23586124 (Jul 3, F2-era baseline)
  - genomes_manifest.tsv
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

# Shared palette
C_MOE = "#2980b9"
C_MOE_BEST = "#27ae60"
C_CONTROL = "#7f8c8d"
C_HYBRID = "#8e44ad"
C_ACCENT = "#c0392b"

# Job 23586124 — Jul 3 head-to-head, random | broad | medium, n=6392
HEAD2HEAD_RANDOM_BROAD = [
    ("BC3_aa\n(control)", 0.8766, C_CONTROL),
    ("F2+BC3_aa\n(hybrid)", 0.8586, C_HYBRID),
    ("F2\n(MoE)", 0.7691, C_MOE),
]

# Job 23747203 — MoE-native, random | broad | medium, n=6392
MOE_VIEWS_BROAD = [
    ("F7", 0.7696, C_MOE_BEST),
    ("F2", 0.7691, C_MOE),
    ("F5", 0.7636, C_MOE),
    ("F4", 0.7620, C_MOE),
    ("F3", 0.7588, C_MOE),
    ("F1", 0.7538, C_MOE),
]

# Job 23747204 (+ Jul 3 BC3_aa @ random/medium)
MOE_VS_BC3_RANDOM = [
    ("medium", 0.7696, 0.8766, True),   # BC3 from job 23586124
    ("hard", 0.7672, 0.8728, False),
    ("very_hard", 0.7653, 0.8634, False),
]
MOE_VS_BC3_LEAVE = [
    ("hard", 0.7612, 0.8532),
    ("very_hard", 0.7586, 0.8428),
]

# sacct wall times (hours) for Jul 6 jobs
PIPELINE_STAGES = [
    ("CPU pipeline (20 genomes)", 0.08, "Jul 2–3"),
    ("GPU MoE extract (20 genomes)", 2.00, "Jul 4 · save bug"),
    ("Shard recovery + merge F1–F7", 27 / 60, "23747202"),
    ("MoE-native eval F1–F7", 85 / 60, "23747203"),
    ("Hard-id MoE vs BC3_aa", 9 / 60, "23747204"),
    ("MoE annotator (F7)", 55 / 3600, "23747205"),
]


def _save(fig: plt.Figure, out: Path) -> Path:
    fig.savefig(out, dpi=DPI, bbox_inches="tight", pad_inches=0.35, facecolor="white")
    plt.close(fig)
    return out


def _subtitle(fig: plt.Figure, text: str) -> None:
    fig.text(0.5, 0.97, text, ha="center", va="top", fontsize=FONT["subtitle"], color="#444")


def _bar_labels(ax, bars, vals, *, inside_threshold: float | None = None) -> None:
    """Place value labels above bars (or inside tall bars)."""
    ymax = ax.get_ylim()[1]
    for bar, val in zip(bars, vals):
        x = bar.get_x() + bar.get_width() / 2
        if inside_threshold is not None and val > inside_threshold:
            y = val - (ymax - ax.get_ylim()[0]) * 0.04
            color = "white"
            va = "top"
        else:
            y = val + (ymax - ax.get_ylim()[0]) * 0.012
            color = "#222"
            va = "bottom"
        ax.text(x, y, f"{val:.4f}", ha="center", va=va, fontsize=FONT["bar"], color=color)


def fig_head_to_head() -> Path:
    out = FIG / "fig1_head_to_head_prior.png"
    names = [r[0] for r in HEAD2HEAD_RANDOM_BROAD]
    vals = [r[1] for r in HEAD2HEAD_RANDOM_BROAD]
    colors = [r[2] for r in HEAD2HEAD_RANDOM_BROAD]

    fig, ax = plt.subplots(figsize=(7.5, 4.8))
    fig.subplots_adjust(top=0.82)
    bars = ax.bar(names, vals, color=colors, width=0.55, edgecolor="white", linewidth=1.2)
    ax.set_ylim(0.74, 0.905)
    ax.set_ylabel("broad retrieval@10", fontsize=FONT["axis"])
    ax.tick_params(labelsize=FONT["tick"])
    ax.set_title(
        "Prior head-to-head (Jul 3 · job 23586124)",
        fontsize=FONT["title"], fontweight="bold", pad=18,
    )
    _subtitle(
        fig,
        "random split · medium identity · n = 6,392 queries · F2-era views only",
    )
    _bar_labels(ax, bars, vals)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    return _save(fig, out)


def fig_moe_views_broad() -> Path:
    out = FIG / "fig2_moe_views_broad_final.png"
    names = [r[0] for r in MOE_VIEWS_BROAD]
    vals = [r[1] for r in MOE_VIEWS_BROAD]
    colors = [r[2] for r in MOE_VIEWS_BROAD]

    fig, ax = plt.subplots(figsize=(8, 4.8))
    fig.subplots_adjust(top=0.82, bottom=0.14)
    bars = ax.bar(names, vals, color=colors, width=0.62, edgecolor="white", linewidth=1.2)
    ax.set_ylim(0.750, 0.776)
    ax.set_ylabel("broad retrieval@10", fontsize=FONT["axis"])
    ax.tick_params(labelsize=FONT["tick"])
    ax.set_title(
        "MoE view ranking (Jul 6 · job 23747203)",
        fontsize=FONT["title"], fontweight="bold", pad=18,
    )
    _subtitle(
        fig,
        "random split · medium identity · n = 6,392 queries",
    )
    ax.axhline(0.7691, color="#e67e22", ls="--", lw=1.2, label="F2 baseline (Jul 3)")
    _bar_labels(ax, bars, vals)
    ax.legend(fontsize=FONT["note"], loc="upper right", framealpha=0.95)
    fig.text(
        0.5, 0.02,
        "F7 beats F2 by +0.0005 only. BC3_aa control is ~0.11 higher (see next figure).",
        ha="center", va="bottom", fontsize=FONT["note"], color="#555",
    )
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    return _save(fig, out)


def _paired_bars_panel(
    ax,
    identities: list[str],
    f7_vals: list[float],
    bc3_vals: list[float],
    *,
    bc3_asterisk: list[bool] | None = None,
    title: str,
) -> None:
    x = np.arange(len(identities))
    width = 0.34
    bars_moe = ax.bar(x - width / 2, f7_vals, width, label="F7 (best MoE)",
                      color=C_MOE, edgecolor="white", linewidth=1)
    bars_bc3 = ax.bar(x + width / 2, bc3_vals, width, label="BC3_aa (control)",
                      color=C_CONTROL, edgecolor="white", linewidth=1)
    ax.set_xticks(x)
    ax.set_xticklabels(identities, fontsize=FONT["tick"])
    ax.set_ylabel("broad retrieval@10", fontsize=FONT["axis"])
    ax.set_title(title, fontsize=FONT["axis"], fontweight="bold", pad=8)
    ax.set_ylim(0.74, 0.92)
    ax.tick_params(labelsize=FONT["tick"])

    for i, (f7, bc3) in enumerate(zip(f7_vals, bc3_vals)):
        ax.text(x[i] - width / 2, f7 + 0.0025, f"{f7:.4f}",
                ha="center", va="bottom", fontsize=FONT["bar"] - 0.5)
        suffix = "*" if bc3_asterisk and bc3_asterisk[i] else ""
        ax.text(x[i] + width / 2, bc3 + 0.0025, f"{bc3:.4f}{suffix}",
                ha="center", va="bottom", fontsize=FONT["bar"] - 0.5)
        gap = bc3 - f7
        ax.text(
            x[i], bc3 + 0.024, f"Δ {gap:.3f}",
            ha="center", va="bottom", fontsize=FONT["note"],
            color=C_ACCENT, fontweight="bold",
        )

    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    return bars_moe, bars_bc3


def fig_moe_vs_bc3() -> Path:
    out = FIG / "fig3_moe_vs_bc3_final.png"
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 5.2), sharey=True)
    fig.subplots_adjust(top=0.78, wspace=0.22)

    fig.suptitle(
        "MoE vs composition baseline (job 23747204)",
        fontsize=FONT["title"], fontweight="bold", y=0.98,
    )
    _subtitle(fig, "F7 (best MoE) vs BC3_aa · broad@10 · n = 6,392 queries per setting")

    ids_r = [r[0] for r in MOE_VS_BC3_RANDOM]
    f7_r = [r[1] for r in MOE_VS_BC3_RANDOM]
    bc3_r = [r[2] for r in MOE_VS_BC3_RANDOM]
    ast_r = [r[3] for r in MOE_VS_BC3_RANDOM]

    ids_l = [r[0] for r in MOE_VS_BC3_LEAVE]
    f7_l = [r[1] for r in MOE_VS_BC3_LEAVE]
    bc3_l = [r[2] for r in MOE_VS_BC3_LEAVE]

    moe_patch, bc3_patch = _paired_bars_panel(
        axes[0], ids_r, f7_r, bc3_r, bc3_asterisk=ast_r,
        title="random split",
    )
    _paired_bars_panel(
        axes[1], ids_l, f7_l, bc3_l,
        title="leave_genus split",
    )
    axes[1].legend(
        handles=[moe_patch[0], bc3_patch[0]],
        labels=["F7 (best MoE)", "BC3_aa (control)"],
        fontsize=FONT["note"], loc="lower right", framealpha=0.95,
    )
    fig.text(
        0.5, 0.03,
        "* BC3_aa @ medium from Jul 3 head-to-head (job 23586124); all other BC3_aa values from job 23747204.",
        ha="center", fontsize=FONT["note"] - 0.5, color="#666",
    )
    return _save(fig, out)


def fig_pipeline_status() -> Path:
    out = FIG / "fig4_pipeline_complete.png"
    labels = [s[0] for s in PIPELINE_STAGES]
    hours = [s[1] for s in PIPELINE_STAGES]
    notes = [s[2] for s in PIPELINE_STAGES]
    y = np.arange(len(labels))

    fig, ax = plt.subplots(figsize=(9.5, 5.8))
    fig.subplots_adjust(left=0.38, right=0.96)
    bars = ax.barh(y, hours, color="#27ae60", edgecolor="white", height=0.58)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=FONT["tick"])
    ax.set_xlabel("wall time (hours)", fontsize=FONT["axis"])
    ax.set_xlim(0, 2.25)
    ax.set_title(
        "Phase 0 pipeline — completed Jul 6",
        fontsize=FONT["title"], fontweight="bold",
    )
    _subtitle(fig, "Jobs 23747202–23747205 · Jul 6 wall times from sacct")

    for i, (bar, h, note) in enumerate(zip(bars, hours, notes)):
        if h >= 0.12:
            ax.text(h - 0.04, i, f"{h:.2f} h", va="center", ha="right",
                    fontsize=FONT["note"], color="white", fontweight="bold")
            ax.text(h + 0.06, i, note, va="center", ha="left",
                    fontsize=FONT["note"], color="#333")
        else:
            label = "< 1 min" if h < 0.02 else f"{h * 60:.0f} min"
            ax.text(h + 0.06, i, f"{label}  ·  {note}", va="center", ha="left",
                    fontsize=FONT["note"], color="#333")

    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    return _save(fig, out)


def _genome_display_name(genome_id: str) -> str:
    """Short single-line label for y-axis."""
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

    fig, ax = plt.subplots(figsize=(9, 7.5))
    fig.subplots_adjust(left=0.22)
    bars = ax.barh(genomes, counts, color="#16a085", edgecolor="white", height=0.72)
    ax.set_xlabel("annotated CDS (manifest)", fontsize=FONT["axis"])
    ax.set_title(
        "20-genome evaluation panel",
        fontsize=FONT["title"], fontweight="bold",
    )
    _subtitle(fig, f"CDS count range 1,529–8,199 · mean {mean_c:,.0f} · 18 bacteria + 2 archaea")
    ax.axvline(mean_c, color=C_ACCENT, ls="--", lw=1.2, label=f"mean = {mean_c:,.0f}")
    ax.tick_params(axis="y", labelsize=FONT["tick"])
    ax.tick_params(axis="x", labelsize=FONT["tick"])

    for bar, c in zip(bars, counts):
        ax.text(c + 80, bar.get_y() + bar.get_height() / 2, f"{c:,}",
                va="center", ha="left", fontsize=FONT["note"] - 0.5, color="#333")

    ax.set_xlim(0, max(counts) * 1.12)
    ax.legend(fontsize=FONT["note"], loc="lower right")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    return _save(fig, out)


def main() -> None:
    for fn in (
        fig_head_to_head,
        fig_moe_views_broad,
        fig_moe_vs_bc3,
        fig_pipeline_status,
        fig_cds_per_genome,
    ):
        print(fn())


if __name__ == "__main__":
    main()
