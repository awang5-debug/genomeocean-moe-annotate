"""Locked Phase 1C geometry view definitions shared by builders and reports."""

from __future__ import annotations

F7_PCA_RANKS: tuple[int, ...] = (20, 50, 96, 200)
PRIMARY_VIEW = "F7_pca20"
CONTROL_VIEW = "BC3_aa"
VARIANCE_PRESERVING_VIEW = "F7_pca20_varpres"
F2_PCA_VIEW = "F2_pca20"
F5_PCA_VIEW = "F5_pca20"
BLOCK_BALANCED_VIEW = "F7_blockbalanced_pca20"

# Ordered for deterministic reports. ``preprocessing`` is applied by retrieval
# after loading the matrix: atlas_pc_standardize = whitening-like coordinate
# standardization of retained PCs on the endpoint's evaluable atlas;
# variance_preserving = retain saved PCA score scaling before cosine/L2.
VIEW_SPECS: dict[str, dict[str, object]] = {
    "F7_pca20": {
        "dim": 20, "role": "confirmatory",
        "preprocessing": "atlas_pc_standardize", "family": "pca",
    },
    "F7_pca20_varpres": {
        "dim": 20, "role": "supporting",
        "preprocessing": "variance_preserving", "family": "pca",
    },
    "F7_pca50": {
        "dim": 50, "role": "supporting",
        "preprocessing": "atlas_pc_standardize", "family": "pca",
    },
    "F7_pca96": {
        "dim": 96, "role": "supporting",
        "preprocessing": "atlas_pc_standardize", "family": "pca",
    },
    "F7_pca200": {
        "dim": 200, "role": "exploratory",
        "preprocessing": "atlas_pc_standardize", "family": "pca",
    },
    "F2_pca20": {
        "dim": 20, "role": "supporting",
        "preprocessing": "atlas_pc_standardize", "family": "pca",
    },
    "F5_pca20": {
        "dim": 20, "role": "supporting",
        "preprocessing": "atlas_pc_standardize", "family": "pca",
    },
    "F7_blockbalanced_pca20": {
        "dim": 20, "role": "exploratory",
        "preprocessing": "atlas_pc_standardize", "family": "pca",
    },
    "F7": {
        "dim": 812, "role": "reference",
        "preprocessing": "standardize", "family": "full",
    },
    "F7_no_F5": {
        "dim": 96, "role": "supporting",
        "preprocessing": "standardize", "family": "ablation",
    },
    "F7_no_F2": {
        "dim": 716, "role": "supporting",
        "preprocessing": "standardize", "family": "ablation",
    },
    "F7_drop_F2_L0toL3": {
        "dim": 812, "role": "supporting",
        "preprocessing": "standardize", "family": "ablation",
    },
    "F7_drop_F2_L8toL11": {
        "dim": 812, "role": "supporting",
        "preprocessing": "standardize", "family": "ablation",
    },
    "BC3_aa": {
        "dim": 20, "role": "control",
        "preprocessing": "standardize", "family": "baseline",
    },
}


def retrieval_view_ids() -> tuple[str, ...]:
    return tuple(VIEW_SPECS)


def derived_view_specs() -> dict[str, dict[str, object]]:
    return {
        name: spec for name, spec in VIEW_SPECS.items()
        if spec["family"] in {"pca", "ablation"}
    }


def preprocessing_for_view(name: str) -> str:
    spec = VIEW_SPECS.get(name)
    return str(spec["preprocessing"]) if spec else "standardize"
