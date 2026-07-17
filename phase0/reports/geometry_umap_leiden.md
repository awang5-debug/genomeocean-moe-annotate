# UMAP-15D / Leiden routing diagnostic (Phase 1C RQ-D)

**Generated:** 2026-07-17T19:49:49Z
**code_commit:** `9a1eecc1435cd0daa954dda0b23b5dada3eec92e`

> **Not a Pass metric.** The 2-D map is visualization only.

Scope: family-labeled, broad-evaluable CDS only (shared broad-stratified sample); not all panel CDS and not non-coding RNA classes.

Parameters: n=8000, neighbors=30, min_dist=0.1, Leiden resolution=1.0, seed=7, shuffles=50.

| view | clusters | AMI genus | AMI broad | median best-Pfam F1 | shuffle mean ± sd | silhouette 15D |
|------|---------:|----------:|----------:|--------------------:|------------------:|---------------:|
| `BC3_aa` | 21 | 0.2907 | 0.1462 | 0.0878 | 0.0398 ± 0.0016 | — |
| `F7_pca20` | 19 | 0.3823 | 0.0496 | 0.0393 | 0.0411 ± 0.0020 | — |

Figure: `phase0/reports/geometry_umap_leiden.png`
Embeddings: `phase0/reports/geometry_umap_leiden_embeddings.npz`

