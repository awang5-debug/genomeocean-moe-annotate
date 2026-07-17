#!/usr/bin/env python3
"""Build PCA-reduced MoE views (atlas-only fit).

Writes ``F7_pca{20,50,96}.npy`` and ``F2_pca20.npy`` under ``--features-dir``.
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

from lib.pca_numpy import pca_fit_atlas  # noqa: E402
from lib.provenance import git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("build_reduced_views")


def _atlas_rows(
    metadata: Path, split_col: str = "split_leave_genus",
) -> tuple[np.ndarray, list[str]]:
    rows = list(csv.DictReader(open(metadata), delimiter="\t"))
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
) -> dict:
    if not src.is_file():
        raise FileNotFoundError(src)
    mat = np.load(src)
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
        source=np.asarray(str(src)),
    )
    prov = {
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]) or "",
        "source": str(src),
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
    }
    out.with_suffix(".provenance.json").write_text(json.dumps(prov, indent=2) + "\n")
    LOG.info(
        "wrote %s shape=%s cum_evr=%.4f atlas_fit=%d",
        out, reduced.shape, float(evr.sum()), finite_atlas,
    )
    return prov


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--features-dir", type=Path, default=Path("phase0/features"))
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--ranks", default="20,50,96",
                   help="Comma-separated PCA ranks for F7 (default 20,50,96).")
    p.add_argument("--also-f2-pca20", action="store_true", default=True)
    p.add_argument("--no-f2-pca20", action="store_true")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if not args.metadata.is_file():
        LOG.error("missing metadata %s", args.metadata)
        return 1
    atlas_idx, cds_ids = _atlas_rows(args.metadata)
    if atlas_idx.size < 10:
        LOG.error("too few atlas indices (%d)", atlas_idx.size)
        return 1
    LOG.info("atlas fit rows (eligible leave_genus atlas): %d", atlas_idx.size)

    ranks = sorted({int(x.strip()) for x in args.ranks.split(",") if x.strip()})
    f7 = args.features_dir / "F7.npy"
    if not ranks or any(k <= 0 for k in ranks):
        LOG.error("--ranks must contain positive integers")
        return 1
    # One exact SVD at the largest locked rank; lower-rank PCA is the leading
    # component slice of the same fit, not a separate decomposition.
    f7_mat = np.load(f7)
    max_rank = max(ranks)
    f7_fit = pca_fit_atlas(f7_mat, atlas_idx, max_rank)
    for k in ranks:
        _reduce_one(
            f7, args.features_dir / f"F7_pca{k}.npy", atlas_idx, k,
            tag=f"F7_pca{k}", cds_ids=cds_ids,
            fit_result=f7_fit, fit_reused_from_rank=max_rank,
        )

    if args.also_f2_pca20 and not args.no_f2_pca20:
        _reduce_one(
            args.features_dir / "F2.npy",
            args.features_dir / "F2_pca20.npy",
            atlas_idx, 20, tag="F2_pca20", cds_ids=cds_ids,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
