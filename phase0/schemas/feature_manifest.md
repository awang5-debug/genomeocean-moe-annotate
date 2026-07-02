# `feature_manifest.json` + per-view arrays schema

**Version:** 0.1 (draft).
**Aligned to:** Final Phase 0 Plan §12 (MoE feature extraction), §26 (Reproducibility requirements).
**Purpose:** Record which feature views (F1-F10) exist, their shape, dtype, storage location, and the extraction provenance needed to reproduce them. Retrieval, leakage tests, and calibration read this file to discover what's available.

## File shape

One JSON file at `phase0/features/feature_manifest.json`; per-view arrays stored as `phase0/features/{view_id}.npy` (or `.npz` for multi-array views).

## `feature_manifest.json` structure

```json
{
  "schema_version": "0.1",
  "generated_utc": "…",
  "cds_metadata_path": "phase0/cds/cds_metadata.tsv",
  "cds_metadata_sha256": "…",
  "n_rows": 16384,
  "row_alignment": "matches cds_metadata.tsv row order exactly",

  "checkpoint": {
    "pilot": "pilot4",
    "path": "/global/scratch/users/junhohong2028/genomeocean_moe/outputs/lr_match_dropout05/stage1/step-step=49999",
    "path_sha256_of_weights": "…",
    "n_params_total": 714000000,
    "n_params_active_per_token": 205000000,
    "n_layers": 12,
    "n_experts": 8,
    "top_k": 2,
    "hidden_size": 768,
    "ffn_hidden": 3072
  },

  "tokenizer": {
    "name": "DOEJGI/GenomeOcean-4B",
    "vocab_size": 4096,
    "bp_per_token_approx": 4.89,
    "sha256_of_tokenizer_files": "…"
  },

  "extraction": {
    "code_commit": "…",
    "extraction_script": "phase0/p0a/05_feature_extraction.py",
    "container_image_sha256": "…",
    "container_tag": "nemo_25.09.sif",
    "gpu_type": "A40|V100|GRTX2080TI|H200",
    "batch_size": 4,
    "max_input_tokens": 1024,
    "seed": 0,
    "extraction_utc": "…"
  },

  "views": {
    "F1": {
      "description": "Raw router: mean router probabilities across tokens, 12 layers × 8 experts = 96 dims",
      "path": "phase0/features/F1.npy",
      "dtype": "float32",
      "shape": [16384, 96],
      "sha256": "…",
      "processing": {
        "layer_order": "0..11 (embed → head)",
        "expert_order_per_layer": "0..7 (matches Megatron router index)",
        "flatten_order": "layer-major: [L0E0, L0E1, …, L0E7, L1E0, …, L11E7]",
        "pooling": "mean over sequence tokens (masked to non-padding)",
        "post_hoc_norm": "none"
      },
      "atlas_fit": {
        "fit_split": "atlas",
        "scaler_type": "none",
        "scaler_path": null
      }
    },
    "F2": {
      "description": "CLR-transformed router: smoothed centered log-ratio of F1 with epsilon smoothing",
      "path": "phase0/features/F2.npy",
      "dtype": "float32",
      "shape": [16384, 96],
      "processing": {
        "smoothing_epsilon": 1e-6,
        "clr_axis": "per-layer (8-dim simplex → 8-dim CLR)",
        "concat_across_layers": true
      },
      "atlas_fit": {"fit_split": "atlas", "scaler_type": "standardize_per_dim"}
    },
    "F3": {
      "description": "Top-1 expert histogram per layer: frequency of the most-selected expert",
      "path": "phase0/features/F3.npy",
      "dtype": "float32",
      "shape": [16384, 96],
      "processing": {"encoding": "one-hot argmax per token, mean-pooled"}
    },
    "F4": {
      "description": "Top-2 expert-pair summary: frequency of each unordered {i,j} expert pair per layer",
      "path": "phase0/features/F4.npy",
      "dtype": "float32",
      "shape": [16384, 336],
      "processing": {"pairs_per_layer": 28, "n_layers": 12, "flatten_order": "layer-major"}
    },
    "F5": {
      "description": "Expert-path summary: layer-by-layer routing trajectory features",
      "path": "phase0/features/F5.npy",
      "dtype": "float32",
      "shape": [16384, "TBD"],
      "processing": {"encoding": "sequence-of-top1 → transition counts + expert-marginal disagreement"}
    },
    "F6": {
      "description": "Hidden-state mean pooling from selected layer",
      "path": "phase0/features/F6.npy",
      "dtype": "float32",
      "shape": [16384, 768],
      "processing": {"selected_layer": 11, "pooling": "mean over tokens", "atlas_fit": "standardize_per_dim"}
    },
    "F7": {
      "description": "Router + expert-path concatenation (F2 || F5)",
      "path": "phase0/features/F7.npy",
      "dtype": "float32",
      "shape": [16384, "TBD"],
      "processing": {"components": ["F2", "F5"], "post_concat_scaler": "standardize_per_dim"}
    },
    "F8": {
      "description": "Hidden + router concatenation — exploratory, gated on leakage test",
      "path": "phase0/features/F8.npy",
      "dtype": "float32",
      "shape": [16384, "TBD"],
      "gate": "leakage_status_F6 != HIGH_TAXONOMY",
      "processing": {"components": ["F6", "F2"], "post_concat_scaler": "standardize_per_dim"}
    },
    "F9": {
      "description": "Window-level router features from 300/600/900 bp windows inside known CDSs",
      "storage": "phase0/features/F9/",
      "sidecar_index": "phase0/features/F9/index.tsv",
      "window_sizes_bp": [300, 600, 900],
      "overlap_frac": 0.5,
      "shape_note": "One row per window in index.tsv; per-size .npy arrays aligned to that index"
    },
    "F10": {
      "description": "Likelihood + entropy: NLL, routing entropy, expert concentration — for coding plausibility and OOD",
      "path": "phase0/features/F10.npy",
      "dtype": "float32",
      "shape": [16384, 5],
      "columns": ["mean_nll_per_token", "routing_entropy_mean", "routing_entropy_std", "expert_gini_mean", "expert_max_frac_mean"]
    }
  }
}
```

## Constraints

- Every view's array MUST have `shape[0] == n_rows` and row order matching `cds_metadata.tsv` exactly.
- Scalers fit on the `atlas` split only (§12). Fit statistics stored alongside the array (e.g. `F2.scaler.npz` with `mean`, `std`, `fit_split_hash`).
- If a view is not produced in a given run, its entry may be absent from `views`; downstream code must handle missing views gracefully.

## Per-view sidecar for windows (F9)

`phase0/features/F9/index.tsv`:

| Column | Type | Description |
|--------|------|-------------|
| `window_id` | str | `{cds_id}#w{window_size_bp}_{start_within_cds}_{end_within_cds}` |
| `cds_id` | str | Foreign key. |
| `window_size_bp` | int32 | 300 / 600 / 900. |
| `start_within_cds` | int32 | 0-based inclusive start relative to strand-corrected CDS. |
| `end_within_cds` | int32 | 0-based exclusive end. |
| `window_index` | int32 | Ordinal along the CDS. |
| `crosses_boundary` | bool | Always `False` for P0 (per §19). Retained for future raw-contig use. |

`phase0/features/F9/300bp.npy`, `phase0/features/F9/600bp.npy`, `phase0/features/F9/900bp.npy` are aligned to the rows of `index.tsv` where `window_size_bp` matches.

## Related

- [cds_metadata.md](cds_metadata.md) — row alignment target.
- [retrieval_topk.md](retrieval_topk.md) — records which `view_id` produced each nearest-neighbor result.
- Final Phase 0 Plan §12, §26.
