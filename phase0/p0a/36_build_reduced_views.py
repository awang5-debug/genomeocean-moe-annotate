#!/usr/bin/env python3
"""Build PCA-reduced MoE views (atlas-only fit).

Writes locked primary/supporting/exploratory PCA views under ``--features-dir``.
PCA is fit on leave_genus **atlas** rows with finite features — never on queries.

Claim G1 geometry control (Phase 1C prereg).
"""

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

from lib.pca_numpy import pca_fit_atlas, pca_fit_atlas_with_spectrum  # noqa: E402
from lib.moe_feature_views import (  # noqa: E402
    compute_f7, standardize_fit_transform_rows,
)
from lib.phase1c_geometry_config import (  # noqa: E402
    BLOCK_BALANCED_VIEW, F2_PCA_VIEW, F5_PCA_VIEW, F7_PCA_RANKS,
    VARIANCE_PRESERVING_VIEW, preprocessing_for_view,
)
from lib.provenance import git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("build_reduced_views")


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _atlas_rows(
    metadata: Path, split_col: str = "split_leave_genus",
    atlas_members: Path | None = None,
) -> tuple[np.ndarray, list[str]]:
    rows = list(csv.DictReader(open(metadata), delimiter="\t"))
    member_set = (
        {line.strip() for line in atlas_members.read_text().splitlines() if line.strip()}
        if atlas_members is not None else None
    )
    if member_set is not None:
        # Authoritative member list (Phase 2): eligible rows in the set only.
        # Do not require split_leave_genus == atlas — Phase 0 splits are secondary.
        idx = [
            i for i, r in enumerate(rows)
            if r.get("cds_id", "") in member_set
            and r.get("eligible", "True") == "True"
        ]
        selected = {rows[i].get("cds_id", "") for i in idx}
        missing = sorted(member_set - selected)
        if missing:
            raise ValueError(
                f"atlas member IDs absent/ineligible in metadata: {missing[:5]} "
                f"({len(missing)} missing)"
            )
        extra = sorted(selected - member_set)
        if extra:
            raise ValueError(f"internal atlas selection error extras={extra[:5]}")
    else:
        idx = [
            i for i, r in enumerate(rows)
            if r.get(split_col) == "atlas" and r.get("eligible", "True") == "True"
        ]
    return np.asarray(idx, dtype=int), [r.get("cds_id", "") for r in rows]


def _reduce_one(
    src: Path,
    out: Path,
    atlas_idx: np.ndarray,
    n_comp: int,
    *,
    tag: str,
    cds_ids: list[str],
    fit_result: tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray] | None = None,
    fit_reused_from_rank: int | None = None,
    matrix_override: np.ndarray | None = None,
    source_definition: str | None = None,
    model_extras: dict[str, np.ndarray] | None = None,
    provenance_extras: dict[str, object] | None = None,
) -> dict:
    if not src.is_file():
        raise FileNotFoundError(src)
    mat = np.load(src) if matrix_override is None else matrix_override
    if fit_result is None:
        mean, components, evr, reduced = pca_fit_atlas(mat, atlas_idx, n_comp)
    else:
        mean, all_components, all_evr, all_reduced = fit_result
        if n_comp > all_components.shape[0]:
            raise ValueError(
                f"requested rank {n_comp} exceeds fitted rank {all_components.shape[0]}"
            )
        components = all_components[:n_comp]
        evr = all_evr[:n_comp]
        reduced = all_reduced[:, :n_comp]
    # Keep only atlas-finite rows that were used for fit statistics
    finite_atlas = int(np.isfinite(mat[atlas_idx]).all(axis=1).sum())
    fit_idx = atlas_idx[np.isfinite(mat[atlas_idx]).all(axis=1)]
    fit_ids = [cds_ids[int(i)] for i in fit_idx]
    fit_ids_sha256 = hashlib.sha256(
        ("\n".join(fit_ids) + "\n").encode()
    ).hexdigest()
    out.parent.mkdir(parents=True, exist_ok=True)
    np.save(out, reduced)
    model_path = out.with_suffix(".model.npz")
    if src.stem == "F7" and mat.shape[1] == 812:
        feature_names = (
            [f"F2_{i}" for i in range(96)]
            + [f"F5_{i}" for i in range(716)]
        )
    else:
        feature_names = [f"{src.stem}_{i}" for i in range(mat.shape[1])]
    feature_order = np.asarray(feature_names, dtype="U32")
    np.savez_compressed(
        model_path,
        mean=mean,
        components=components,
        explained_variance_ratio=evr,
        feature_order=feature_order,
        fit_cds_ids=np.asarray(fit_ids, dtype="U256"),
        fit_cds_ids_sha256=np.asarray(fit_ids_sha256),
        source=np.asarray(source_definition or str(src)),
        **(model_extras or {}),
    )
    prov = {
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]) or "",
        "source": source_definition or str(src),
        "output": str(out),
        "model": str(model_path),
        "view": tag,
        "n_components": int(components.shape[0]),
        "n_features_in": int(mat.shape[1]),
        "n_rows": int(mat.shape[0]),
        "n_atlas_fit_finite": finite_atlas,
        "fit_cds_ids_sha256": fit_ids_sha256,
        "explained_variance_ratio": [float(x) for x in evr],
        "explained_variance_ratio_cumsum": float(evr.sum()),
        "fit_policy": "leave_genus atlas eligible finite rows only",
        "solver": "numpy_exact_svd",
        "fit_reused_from_rank": fit_reused_from_rank,
        "post_pca_preprocessing": preprocessing_for_view(tag),
        **(provenance_extras or {}),
    }
    out.with_suffix(".provenance.json").write_text(json.dumps(prov, indent=2) + "\n")
    LOG.info(
        "wrote %s shape=%s cum_evr=%.4f atlas_fit=%d",
        out, reduced.shape, float(evr.sum()), finite_atlas,
    )
    return prov


def _scaler_model(
    mat: np.ndarray, atlas_idx: np.ndarray, cds_ids: list[str], prefix: str,
) -> dict[str, np.ndarray]:
    finite_idx = atlas_idx[np.isfinite(mat[atlas_idx]).all(axis=1)]
    if not len(finite_idx):
        raise ValueError(f"no finite atlas rows for {prefix} scaler")
    ref = mat[finite_idx].astype(np.float64)
    mean = ref.mean(axis=0)
    raw_std = ref.std(axis=0)
    std = np.where(raw_std < 1e-8, 1.0, raw_std)
    fit_hash = hashlib.sha256(
        ("\n".join(cds_ids[int(i)] for i in finite_idx) + "\n").encode()
    ).hexdigest()
    return {
        f"{prefix}_scaler_mean": mean,
        f"{prefix}_scaler_std": std,
        f"{prefix}_scaler_fit_cds_ids_sha256": np.asarray(fit_hash),
    }


def _variance_threshold_ranks(full_evr: np.ndarray) -> dict[str, int | None]:
    cumulative = np.cumsum(full_evr)
    return {
        f"k{int(threshold * 100)}": (
            int(np.searchsorted(cumulative, threshold) + 1)
            if cumulative[-1] >= threshold else None
        )
        for threshold in (0.80, 0.90, 0.95)
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--features-dir", type=Path, default=Path("phase0/features"))
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--atlas-members", type=Path, default=None,
                   help="Exact frozen retrieval-atlas member manifest.")
    p.add_argument(
        "--panel", type=Path, default=None,
        help="Optional phase2 panel TSV; refuse fit rows whose genome phase2_role "
             "is in --forbid-phase2-roles.",
    )
    p.add_argument(
        "--forbid-phase2-roles", default="confirmation",
        help="Comma-separated phase2_role values forbidden in PCA fit "
             "(default: confirmation). Ignored without --panel.",
    )
    default_ranks = ",".join(str(rank) for rank in F7_PCA_RANKS)
    p.add_argument("--ranks", default=default_ranks,
                   help=f"Comma-separated PCA ranks for F7 (default {default_ranks}).")
    p.add_argument("--also-f2-pca20", action="store_true", default=True)
    p.add_argument("--no-f2-pca20", action="store_true")
    p.add_argument("--no-secondary-views", action="store_true",
                   help="Skip F7 variance-preserving, F5, and block-balanced views.")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if not args.metadata.is_file():
        LOG.error("missing metadata %s", args.metadata)
        return 1
    if args.atlas_members is not None and not args.atlas_members.is_file():
        LOG.error("missing atlas member manifest %s", args.atlas_members)
        return 1
    atlas_idx, cds_ids = _atlas_rows(
        args.metadata, atlas_members=args.atlas_members,
    )
    if atlas_idx.size < 10:
        LOG.error("too few atlas indices (%d)", atlas_idx.size)
        return 1
    if args.atlas_members is not None:
        LOG.info(
            "atlas fit rows (authoritative --atlas-members): %d",
            atlas_idx.size,
        )
    else:
        LOG.info("atlas fit rows (eligible leave_genus atlas): %d", atlas_idx.size)

    if args.panel is not None:
        if not args.panel.is_file():
            LOG.error("missing panel %s", args.panel)
            return 1
        forbid = {
            x.strip() for x in args.forbid_phase2_roles.split(",") if x.strip()
        }
        role_by = {
            r["genome_id"]: r.get("phase2_role", "")
            for r in csv.DictReader(open(args.panel), delimiter="\t")
        }
        meta_rows = list(csv.DictReader(open(args.metadata), delimiter="\t"))
        bad = []
        for i in atlas_idx.tolist():
            gid = meta_rows[i].get("genome_id", "")
            role = role_by.get(gid, "")
            if role in forbid:
                bad.append((meta_rows[i].get("cds_id", ""), gid, role))
        if bad:
            LOG.error(
                "PCA fit includes forbidden phase2_role rows (first): %s",
                bad[:5],
            )
            return 1
        LOG.info(
            "panel role check OK (forbid=%s); fit genomes=%d",
            sorted(forbid),
            len({meta_rows[i].get("genome_id", "") for i in atlas_idx.tolist()}),
        )

    ranks = sorted({int(x.strip()) for x in args.ranks.split(",") if x.strip()})
    f7 = args.features_dir / "F7.npy"
    if not ranks or any(k <= 0 for k in ranks):
        LOG.error("--ranks must contain positive integers")
        return 1
    # One exact SVD at the largest locked rank; lower-rank PCA is the leading
    # component slice of the same fit, not a separate decomposition.
    # F7.npy itself was historically scaled on split_random atlas rows. For
    # confirmatory G1 PCA, rebuild the same F7 definition from F2/F5 with the
    # leave_genus atlas so query covariates cannot influence pre-PCA scaling.
    f2_mat = np.load(args.features_dir / "F2.npy")
    f5_mat = np.load(args.features_dir / "F5.npy")
    if f2_mat.shape != (len(cds_ids), 96):
        LOG.error("F2 shape %s != expected (%d, 96)", f2_mat.shape, len(cds_ids))
        return 1
    if f5_mat.shape != (len(cds_ids), 716):
        LOG.error("F5 shape %s != expected (%d, 716)", f5_mat.shape, len(cds_ids))
        return 1
    complete_atlas_idx = atlas_idx[
        np.isfinite(f2_mat[atlas_idx]).all(axis=1)
        & np.isfinite(f5_mat[atlas_idx]).all(axis=1)
    ]
    if complete_atlas_idx.size < 2:
        LOG.error("fewer than two complete frozen-atlas F2/F5 rows")
        return 1
    f7_mat = compute_f7(f2_mat, f5_mat, complete_atlas_idx)
    f7_source = (
        "compute_f7(F2.npy,F5.npy; scaling=frozen split_leave_genus atlas members)"
    )
    source_hashes = {
        "source_f2_sha256": _file_sha256(args.features_dir / "F2.npy"),
        "source_f5_sha256": _file_sha256(args.features_dir / "F5.npy"),
        "metadata_sha256": _file_sha256(args.metadata),
    }
    if args.atlas_members is not None:
        source_hashes["atlas_members_sha256"] = _file_sha256(args.atlas_members)
    f7_scalers = {
        **_scaler_model(f2_mat, complete_atlas_idx, cds_ids, "f2"),
        **_scaler_model(f5_mat, complete_atlas_idx, cds_ids, "f5"),
    }
    max_rank = max(ranks)
    mean, components, evr, reduced, full_evr = pca_fit_atlas_with_spectrum(
        f7_mat, complete_atlas_idx, max_rank,
    )
    f7_fit = (mean, components, evr, reduced)
    source_hashes["variance_threshold_ranks"] = _variance_threshold_ranks(full_evr)
    f7_model_extras = {
        **f7_scalers, "full_explained_variance_ratio": full_evr,
    }
    for k in ranks:
        _reduce_one(
            f7, args.features_dir / f"F7_pca{k}.npy", complete_atlas_idx, k,
            tag=f"F7_pca{k}", cds_ids=cds_ids,
            fit_result=f7_fit, fit_reused_from_rank=max_rank,
            matrix_override=f7_mat, source_definition=f7_source,
            model_extras=f7_model_extras,
            provenance_extras=source_hashes,
        )
    # Same PCA-20 scores as the locked primary, but retrieval retains PCA score
    # variances rather than re-standardizing each PC. This is a scientific
    # preprocessing comparison, not a second PCA fit.
    if not args.no_secondary_views:
        if max_rank < 20:
            LOG.error("secondary PCA-20 views require maximum F7 rank >=20")
            return 1
        _reduce_one(
            f7, args.features_dir / f"{VARIANCE_PRESERVING_VIEW}.npy",
            complete_atlas_idx, 20, tag=VARIANCE_PRESERVING_VIEW,
            cds_ids=cds_ids,
            fit_result=f7_fit, fit_reused_from_rank=max_rank,
            matrix_override=f7_mat, source_definition=f7_source,
            model_extras=f7_model_extras,
            provenance_extras=source_hashes,
        )

    if args.also_f2_pca20 and not args.no_f2_pca20:
        f2_standardized = standardize_fit_transform_rows(
            f2_mat, complete_atlas_idx,
        )
        _reduce_one(
            args.features_dir / "F2.npy",
            args.features_dir / f"{F2_PCA_VIEW}.npy",
            complete_atlas_idx, 20, tag=F2_PCA_VIEW, cds_ids=cds_ids,
            matrix_override=f2_standardized,
            source_definition=(
                "F2.npy; scaling=complete frozen split_leave_genus atlas members"
            ),
            model_extras={
                key: value for key, value in f7_scalers.items()
                if key.startswith("f2_")
            },
            provenance_extras={
                "source_f2_sha256": source_hashes["source_f2_sha256"],
                "metadata_sha256": source_hashes["metadata_sha256"],
                **({
                    "atlas_members_sha256": source_hashes["atlas_members_sha256"],
                } if "atlas_members_sha256" in source_hashes else {}),
            },
        )
    if not args.no_secondary_views:
        f5_standardized = standardize_fit_transform_rows(
            f5_mat, complete_atlas_idx,
        )
        _reduce_one(
            args.features_dir / "F5.npy",
            args.features_dir / f"{F5_PCA_VIEW}.npy",
            complete_atlas_idx, 20, tag=F5_PCA_VIEW, cds_ids=cds_ids,
            matrix_override=f5_standardized,
            source_definition=(
                "F5.npy; scaling=complete frozen split_leave_genus atlas members"
            ),
            model_extras={
                key: value for key, value in f7_scalers.items()
                if key.startswith("f5_")
            },
            provenance_extras={
                "source_f5_sha256": source_hashes["source_f5_sha256"],
                "metadata_sha256": source_hashes["metadata_sha256"],
                **({
                    "atlas_members_sha256": source_hashes["atlas_members_sha256"],
                } if "atlas_members_sha256" in source_hashes else {}),
            },
        )

        f7_blockbalanced = f7_mat.copy()
        finite = np.isfinite(f7_blockbalanced).all(axis=1)
        f7_blockbalanced[finite, :96] /= np.sqrt(96.0)
        f7_blockbalanced[finite, 96:] /= np.sqrt(716.0)
        block_source = (
            "compute_f7(F2.npy,F5.npy; scaling=complete frozen "
            "split_leave_genus atlas members); "
            "block weights F2/sqrt(96), F5/sqrt(716)"
        )
        _reduce_one(
            f7, args.features_dir / f"{BLOCK_BALANCED_VIEW}.npy",
            complete_atlas_idx, 20, tag=BLOCK_BALANCED_VIEW, cds_ids=cds_ids,
            matrix_override=f7_blockbalanced, source_definition=block_source,
            model_extras={
                **f7_scalers,
                "f2_block_weight": np.asarray(1.0 / np.sqrt(96.0)),
                "f5_block_weight": np.asarray(1.0 / np.sqrt(716.0)),
            },
            provenance_extras=source_hashes,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
