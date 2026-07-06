#!/usr/bin/env python3
"""Generate team status figures for phase0 MoE retrieval prototype.

Data sources (verified Jul 2026):
  - Head-to-head job 23586124 / validation_report.md (Jul 3)
  - Merge job 23747202 logs (Jul 6)
  - In-flight eval job 23747203 stderr snapshot (Jul 6 ~45 min)
  - genomes_manifest.tsv (20 genomes, CDS counts)
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
FIG = HERE / "figures"
FIG.mkdir(parents=True, exist_ok=True)

# Job 23586124 — matched head-to-head, medium identity, retrieval@10
# random | broad: n_scored=6392 (validation_report.md)
HEAD2HEAD_RANDOM_BROAD = {
    "BC3_aa\n(control)": 0.8766,
    "F2+BC3_aa\n(hybrid)": 0.8586,
    "F2\n(MoE)": 0.7691,
}

# Job 23747203 partial stderr — random | genus | medium, n_scored=13725 (DIAGNOSTIC ONLY)
GENUS_PARTIAL = {
    "F1": 0.8880,
    "F2": 0.8868,
    "F3": 0.8830,
    "F4": 0.8984,
    "F5": 0.9010,
}

PIPELINE_STAGES = [
    ("CPU pipeline\n(20 genomes)", "done", 0.08, "Jul 2–3"),
    ("GPU MoE extract\n(F1+F3+F4+F5)", "done", 2.0, "Jul 4 (save bug)"),
    ("Shard recovery\n+ merge F1–F7", "done", 0.46, "Jul 6 job 23747202"),
    ("MoE-native eval\n(23747203)", "running", 6.0, "SLURM limit 10 hr"),
    ("Hard-id MoE vs BC3\n(23747204)", "pending", 2.0, "SLURM limit 4 hr"),
    ("MoE annotator F7\n(23747205)", "pending", 1.0, "SLURM limit 2 hr"),
]

EVAL_WORKLOAD = [
    ("MoE views", 7),
    ("Eval blocks", 4),
    ("Identity levels (blocks 1–3)", 3),
    ("Identity levels (block 4)", 1),
    ("View × identity passes", 7 * (3 + 3 + 3 + 1)),  # 70
]


def fig_head_to_head() -> Path:
    out = FIG / "fig1_head_to_head_prior.png"
    names = list(HEAD2HEAD_RANDOM_BROAD.keys())
    vals = list(HEAD2HEAD_RANDOM_BROAD.values())
    colors = ["#95a5a6", "#9b59b6", "#3498db"]
    fig, ax = plt.subplots(figsize=(7, 4))
    bars = ax.bar(names, vals, color=colors, edgecolor="white", linewidth=0.8)
    ax.set_ylim(0.72, 0.90)
    ax.set_ylabel("broad retrieval@10")
    ax.set_title(
        "Prior head-to-head (Jul 3, job 23586124)\n"
        "random split · medium identity · n=6,392 queries",
        fontsize=10,
    )
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.003, f"{v:.4f}",
                ha="center", fontsize=9)
    ax.text(
        0.02, 0.04,
        "F2-era views only (before F3–F7).\n"
        "leave_genus | broad: same ranking — see report §4.",
        transform=ax.transAxes, fontsize=8, va="bottom", color="#444",
    )
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def fig_genus_partial() -> Path:
    out = FIG / "fig2_moe_views_genus_partial.png"
    names = list(GENUS_PARTIAL.keys())
    vals = list(GENUS_PARTIAL.values())
    fig, ax = plt.subplots(figsize=(7, 4))
    bars = ax.bar(names, vals, color="#3498db", edgecolor="white", alpha=0.85)
    ax.set_ylim(0.878, 0.906)
    ax.set_ylabel("genus retrieval@10")
    ax.set_title(
        "IN-PROGRESS eval snapshot (Jul 6, job 23747203 ~45 min)\n"
        "random | genus | medium · n=13,725 — QA metric only",
        fontsize=10,
    )
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.0005, f"{v:.4f}",
                ha="center", fontsize=9)
    ax.text(
        0.02, 0.02,
        "F6/F7 not yet scored in this snapshot.\n"
        "Do NOT use genus@10 for functional-annotation claims.",
        transform=ax.transAxes, fontsize=8, va="bottom", color="#c0392b",
    )
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def fig_pipeline_status() -> Path:
    out = FIG / "fig3_pipeline_status.png"
    status_color = {"done": "#27ae60", "running": "#f39c12", "pending": "#bdc3c7"}
    labels = [s[0] for s in PIPELINE_STAGES]
    statuses = [s[1] for s in PIPELINE_STAGES]
    hours = [s[2] for s in PIPELINE_STAGES]
    notes = [s[3] for s in PIPELINE_STAGES]
    y = np.arange(len(labels))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    colors = [status_color[s] for s in statuses]
    ax.barh(y, hours, color=colors, edgecolor="white", height=0.6)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=9)
    ax.set_xlabel("wall time (hours)")
    ax.set_title("Phase 0 pipeline timeline — Jul 6 status", fontsize=11)
    for i, (st, h, note) in enumerate(zip(statuses, hours, notes)):
        ax.text(h + 0.05, i, f"{st.upper()}  ({note})", va="center", fontsize=7, color="#333")
    from matplotlib.patches import Patch
    ax.legend(
        handles=[Patch(facecolor=c, label=l) for l, c in status_color.items()],
        loc="lower right", fontsize=8,
    )
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def fig_eval_workload() -> Path:
    out = FIG / "fig4_eval_workload.png"
    labels = [w[0] for w in EVAL_WORKLOAD]
    vals = [w[1] for w in EVAL_WORKLOAD]
    fig, ax = plt.subplots(figsize=(7, 3.5))
    bars = ax.bar(labels, vals, color=["#3498db", "#9b59b6", "#e67e22", "#e74c3c"])
    ax.set_ylabel("count")
    ax.set_title("Why MoE-native eval (23747203) is slow\n"
                 "70 view×identity passes across 4 blocks (intended design)",
                 fontsize=10)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 1, str(v), ha="center", fontsize=10)
    ax.text(
        0.5, 0.92,
        "Each pass: ~13k queries × ~45k atlas × cosine in 96–812 dims (1 CPU node, 8 cores)",
        transform=ax.transAxes, ha="center", fontsize=8, color="#444",
    )
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def fig_cds_per_genome() -> Path:
    out = FIG / "fig5_cds_per_genome.png"
    import csv
    manifest = HERE.parent / "data" / "genomes_manifest.tsv"
    genomes, counts = [], []
    with open(manifest) as f:
        for row in csv.DictReader(f, delimiter="\t"):
            genomes.append(row["genome_id"].replace("_", "\n", 1))
            counts.append(int(row["n_cds_annotated"]))
    order = np.argsort(counts)
    genomes = [genomes[i] for i in order]
    counts = [counts[i] for i in order]
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.barh(genomes, counts, color="#16a085", edgecolor="white", height=0.7)
    ax.set_xlabel("annotated CDS (manifest)")
    ax.set_title("20-genome panel — CDS count varies ~1.5k–8.2k (mean ~3.5k)", fontsize=11)
    ax.axvline(np.mean(counts), color="#c0392b", ls="--", lw=1, label=f"mean={np.mean(counts):.0f}")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def main() -> None:
    for fn in (
        fig_head_to_head,
        fig_genus_partial,
        fig_pipeline_status,
        fig_eval_workload,
        fig_cds_per_genome,
    ):
        print(fn())


if __name__ == "__main__":
    main()
