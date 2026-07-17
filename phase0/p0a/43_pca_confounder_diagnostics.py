#!/usr/bin/env python3
"""Diagnose what atlas-fit F7 principal components encode (Phase 1C RQ-D)."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
from lib.provenance import git_head_sha, utc_now  # noqa: E402
from lib.phase1c_geometry_config import F7_PCA_RANKS  # noqa: E402
from lib.broad_rules import NON_EVAL_LABELS  # noqa: E402

LOG = logging.getLogger("pca_confounder_diagnostics")


def _numeric(rows: list[dict[str, str]], names: tuple[str, ...]) -> np.ndarray:
    values = []
    for row in rows:
        raw = next((row.get(name, "") for name in names if row.get(name, "")), "")
        try:
            values.append(float(raw))
        except (TypeError, ValueError):
            values.append(float("nan"))
    return np.asarray(values, dtype=np.float64)


def _corr(x: np.ndarray, y: np.ndarray) -> float:
    valid = np.isfinite(x) & np.isfinite(y)
    if valid.sum() < 3:
        return float("nan")
    xx, yy = x[valid], y[valid]
    if xx.std() < 1e-12 or yy.std() < 1e-12:
        return float("nan")
    return float(np.corrcoef(xx, yy)[0, 1])


def _max_abs_corr(x: np.ndarray, matrix: np.ndarray) -> tuple[float, int | None]:
    values = np.asarray([_corr(x, matrix[:, j]) for j in range(matrix.shape[1])])
    if not np.isfinite(values).any():
        return float("nan"), None
    idx = int(np.nanargmax(np.abs(values)))
    return float(values[idx]), idx


def eta_squared(values: np.ndarray, labels: np.ndarray) -> float:
    """One-way ANOVA eta-squared; diagnostic association, not causal effect."""
    valid = np.isfinite(values) & (labels.astype(str) != "")
    y, groups = values[valid], labels[valid].astype(str)
    if len(y) < 3 or len(set(groups.tolist())) < 2:
        return float("nan")
    grand = float(y.mean())
    total = float(((y - grand) ** 2).sum())
    if total <= 0:
        return float("nan")
    between = 0.0
    for group in set(groups.tolist()):
        subset = y[groups == group]
        between += len(subset) * float((subset.mean() - grand) ** 2)
    return between / total


def adjusted_eta_squared(values: np.ndarray, labels: np.ndarray) -> float:
    """Bias-adjusted eta-squared; may be negative when association is weak."""
    valid = np.isfinite(values) & (labels.astype(str) != "")
    n = int(valid.sum())
    groups = len(set(labels[valid].astype(str).tolist()))
    eta = eta_squared(values, labels)
    if not np.isfinite(eta) or groups < 2 or n <= groups:
        return float("nan")
    return float(1.0 - (1.0 - eta) * (n - 1) / (n - groups))


def _family_map(path: Path) -> dict[str, str]:
    with open(path) as f:
        return {
            row["cds_id"]: row.get("primary_family_label", "")
            for row in csv.DictReader(f, delimiter="\t") if row.get("cds_id")
        }


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _threshold_ranks(evr: np.ndarray) -> dict[str, int | None]:
    cumulative = np.cumsum(evr)
    return {
        f"k{int(threshold * 100)}": (
            int(np.searchsorted(cumulative, threshold) + 1)
            if len(cumulative) and cumulative[-1] >= threshold else None
        )
        for threshold in (0.80, 0.90, 0.95)
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--vectors", type=Path, default=Path("phase0/cds/cds_vectors.npz"))
    p.add_argument("--features-dir", type=Path, default=Path("phase0/features"))
    p.add_argument("--family-labels", type=Path,
                   default=Path("phase0/labels/family_labels_hmmer.tsv"))
    p.add_argument("--view", default="F7_pca200")
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/pca_confounder_diagnostics.md"))
    p.add_argument("--per-pc-output", type=Path, default=None)
    p.add_argument("--figure", type=Path, default=None)
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    score_path = args.features_dir / f"{args.view}.npy"
    model_path = args.features_dir / f"{args.view}.model.npz"
    provenance_path = args.features_dir / f"{args.view}.provenance.json"
    f2_path, f5_path = args.features_dir / "F2.npy", args.features_dir / "F5.npy"
    if not all(path.is_file() for path in (
        args.metadata, args.vectors, args.family_labels, score_path, model_path,
        provenance_path, f2_path, f5_path,
    )):
        LOG.error("missing PCA diagnostic input")
        return 1
    commit = git_head_sha(_HERE.parents[1]) or ""
    panel_fingerprint = hashlib.sha256(args.metadata.read_bytes()).hexdigest()
    provenance = json.loads(provenance_path.read_text())
    if (
        provenance.get("view") != args.view
        or provenance.get("code_commit") != commit
        or provenance.get("metadata_sha256") != panel_fingerprint
        or provenance.get("source_f2_sha256") != _file_sha256(f2_path)
        or provenance.get("source_f5_sha256") != _file_sha256(f5_path)
        or "split_leave_genus atlas" not in provenance.get("source", "")
    ):
        LOG.error("PCA score/model provenance is stale or incompatible")
        return 1
    rows = list(csv.DictReader(open(args.metadata), delimiter="\t"))
    scores = np.asarray(np.load(score_path), dtype=np.float32)
    model = np.load(model_path)
    components = np.asarray(model["components"], dtype=np.float64)
    evr = np.asarray(
        model["full_explained_variance_ratio"]
        if "full_explained_variance_ratio" in model
        else model["explained_variance_ratio"],
        dtype=np.float64,
    )
    vectors = np.load(args.vectors)
    bc3 = np.asarray(vectors["aa_composition"], dtype=np.float32)
    bc2 = (
        np.asarray(vectors["codon_usage"], dtype=np.float32)
        if "codon_usage" in vectors else np.empty((len(rows), 0), dtype=np.float32)
    )
    if scores.shape[0] != len(rows) or bc3.shape[0] != len(rows):
        LOG.error("row mismatch metadata=%d scores=%d BC3=%d",
                  len(rows), len(scores), len(bc3))
        return 1
    if components.shape[1] != 812:
        LOG.error("PCA confounder diagnostics require 812-d F7 input, got %s",
                  components.shape)
        return 1
    analysis_idx = np.asarray([
        i for i, row in enumerate(rows)
        if row.get("eligible") == "True" and np.isfinite(scores[i]).all()
    ], dtype=int)
    rows = [rows[int(i)] for i in analysis_idx]
    scores = scores[analysis_idx]
    bc3 = bc3[analysis_idx]
    if bc2.shape[1]:
        bc2 = bc2[analysis_idx]

    family_by_id = _family_map(args.family_labels)
    gc = _numeric(rows, ("gc_content", "gc"))
    length = _numeric(rows, ("nt_length", "cds_length", "length"))
    genome = np.asarray([row.get("genome_id", "") for row in rows])
    genus = np.asarray([row.get("genus", "") for row in rows])
    broad = np.asarray([
        row.get("broad_label", "")
        if row.get("broad_label", "") not in NON_EVAL_LABELS else ""
        for row in rows
    ])
    family = np.asarray([family_by_id.get(row["cds_id"], "") for row in rows])
    split = np.asarray([row.get("split_leave_genus", "") for row in rows])
    atlas_mask = split == "atlas"
    query_mask = split == "query"

    per_pc = []
    for pc in range(scores.shape[1]):
        score = scores[:, pc].astype(np.float64)
        bc3_corr, bc3_idx = _max_abs_corr(score, bc3)
        bc2_corr, bc2_idx = _max_abs_corr(score, bc2) if bc2.shape[1] else (float("nan"), None)
        loading = components[pc]
        loading_sq = loading ** 2
        total_loading = float(loading_sq.sum()) or 1.0
        f2_sq = loading_sq[:96]
        f5_sq = loading_sq[96:]
        per_pc.append({
            "pc": pc + 1,
            "evr": float(evr[pc]) if pc < len(evr) else None,
            "corr_gc": _corr(score, gc),
            "corr_log10_nt_length": _corr(
                score, np.log10(np.where(length > 0, length, np.nan)),
            ),
            "max_corr_bc3": bc3_corr,
            "max_corr_bc3_dim": bc3_idx,
            "max_corr_bc2": bc2_corr,
            "max_corr_bc2_dim": bc2_idx,
            "eta2_genome": eta_squared(score, genome),
            "eta2_genus": eta_squared(score, genus),
            "eta2_broad": eta_squared(score, broad),
            "eta2_family": eta_squared(score, family),
            "corr_gc_atlas": _corr(
                np.where(atlas_mask, score, np.nan), gc,
            ),
            "corr_gc_query": _corr(
                np.where(query_mask, score, np.nan), gc,
            ),
            "adjusted_eta2_genus_atlas": adjusted_eta_squared(
                score[atlas_mask], genus[atlas_mask],
            ),
            "adjusted_eta2_genus_query": adjusted_eta_squared(
                score[query_mask], genus[query_mask],
            ),
            "adjusted_eta2_broad_atlas": adjusted_eta_squared(
                score[atlas_mask], broad[atlas_mask],
            ),
            "adjusted_eta2_broad_query": adjusted_eta_squared(
                score[query_mask], broad[query_mask],
            ),
            "adjusted_eta2_family_atlas": adjusted_eta_squared(
                score[atlas_mask], family[atlas_mask],
            ),
            "adjusted_eta2_family_query": adjusted_eta_squared(
                score[query_mask], family[query_mask],
            ),
            "loading_fraction_f2": float(f2_sq.sum() / total_loading),
            "loading_fraction_f5": float(f5_sq.sum() / total_loading),
            "loading_fraction_f5_transition": float(f5_sq[:704].sum() / total_loading),
            "loading_fraction_f5_entropy": float(f5_sq[704:].sum() / total_loading),
            "f2_layer_loading_fractions": [
                float(f2_sq[layer * 8:(layer + 1) * 8].sum() / total_loading)
                for layer in range(12)
            ],
        })

    thresholds = _threshold_ranks(evr)
    boundary_gaps = {
        str(rank): {
            "evr_gap": float(evr[rank - 1] - evr[rank]),
            "evr_ratio_pc_k_to_kplus1": (
                float(evr[rank - 1] / evr[rank]) if evr[rank] > 0 else None
            ),
        }
        for rank in F7_PCA_RANKS if rank < len(evr)
    }
    per_pc_path = args.per_pc_output or args.output.with_name(
        args.output.stem + "_per_pc.tsv"
    )
    per_pc_path.parent.mkdir(parents=True, exist_ok=True)
    scalar_fields = [key for key in per_pc[0] if key != "f2_layer_loading_fractions"]
    with open(per_pc_path, "w", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=scalar_fields + [f"f2_layer_{i}_loading" for i in range(12)],
            delimiter="\t",
        )
        writer.writeheader()
        for block in per_pc:
            row = {key: block[key] for key in scalar_fields}
            row.update({
                f"f2_layer_{i}_loading": value
                for i, value in enumerate(block["f2_layer_loading_fractions"])
            })
            writer.writerow(row)

    figure = args.figure or args.output.with_name(args.output.stem + "_scree.png")
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        x = np.arange(1, len(evr) + 1)
        fig, axes = plt.subplots(1, 2, figsize=(11, 4))
        axes[0].plot(x, evr, linewidth=1)
        axes[0].set(xlabel="PC", ylabel="Explained variance ratio", title="Scree")
        axes[1].plot(x, np.cumsum(evr), linewidth=1)
        for threshold in (0.80, 0.90, 0.95):
            axes[1].axhline(threshold, linestyle="--", linewidth=0.7)
        axes[1].set(
            xlabel="Number of PCs", ylabel="Cumulative explained variance",
            title="Cumulative EVR", ylim=(0, 1.01),
        )
        fig.tight_layout()
        fig.savefig(figure, dpi=180)
        plt.close(fig)
    except Exception as exc:  # noqa: BLE001
        LOG.error("scree plot failed: %s", exc)
        return 2

    lines = [
        "# PCA confounder diagnostics (Phase 1C RQ-D)",
        "",
        f"**Generated:** {utc_now()}",
        f"**View:** `{args.view}`",
        f"**Rows / PCs:** {len(rows)} / {scores.shape[1]}",
        f"**Variance thresholds:** {thresholds}",
        f"**Rank-boundary EVR gaps:** {boundary_gaps}",
        "",
        "Associations are diagnostic and not causal. PCs are not removed based on "
        "query-label associations.",
        f"Atlas/query rows: {int(atlas_mask.sum())}/{int(query_mask.sum())}. "
        "Split-specific categorical effects use bias-adjusted eta-squared.",
        "",
        "| PC | EVR | r(GC) | r(log length) | adj η² genus A/Q | "
        "adj η² broad A/Q | F2 loading | F5 loading |",
        "|---:|----:|------:|--------------:|-----------------:|"
        "-----------------:|-----------:|-----------:|",
    ]
    for block in per_pc[:30]:
        lines.append(
            f"| {block['pc']} | {block['evr']:.4f} | {block['corr_gc']:.3f} | "
            f"{block['corr_log10_nt_length']:.3f} | "
            f"{block['adjusted_eta2_genus_atlas']:.3f}/"
            f"{block['adjusted_eta2_genus_query']:.3f} | "
            f"{block['adjusted_eta2_broad_atlas']:.3f}/"
            f"{block['adjusted_eta2_broad_query']:.3f} | "
            f"{block['loading_fraction_f2']:.3f} | "
            f"{block['loading_fraction_f5']:.3f} |"
        )
    lines.extend(["", f"Per-PC table: `{per_pc_path}`", f"Scree: `{figure}`", ""])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    args.output.with_suffix(".json").write_text(json.dumps({
        "claim": "RQ-D_PCA_diagnostic",
        "not_a_pass_metric": True,
        "complete": True,
        "status": "diagnostic_complete",
        "view": args.view,
        "variance_threshold_ranks": thresholds,
        "rank_boundary_gaps": boundary_gaps,
        "n_rows": len(rows),
        "n_components_reported": scores.shape[1],
        "split_counts": {
            "atlas": int(atlas_mask.sum()), "query": int(query_mask.sum()),
        },
        "group_counts": {
            "atlas_genus": len(set(genus[atlas_mask].tolist()) - {""}),
            "query_genus": len(set(genus[query_mask].tolist()) - {""}),
            "atlas_family": len(set(family[atlas_mask].tolist()) - {""}),
            "query_family": len(set(family[query_mask].tolist()) - {""}),
        },
        "per_pc": per_pc,
        "per_pc_tsv": str(per_pc_path),
        "figure": str(figure),
        "metadata_sha256": panel_fingerprint,
        "panel_fingerprint_sha256": panel_fingerprint,
        "source_provenance": str(provenance_path),
        "code_commit": commit,
        "generated_utc": utc_now(),
    }, indent=2) + "\n")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
