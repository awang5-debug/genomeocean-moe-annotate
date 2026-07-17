# Probe beyond BC3 (Phase 1C · RQ-G2)

**Generated:** 2026-07-17T19:25:26Z
**code_commit:** `9a1eecc1435cd0daa954dda0b23b5dada3eec92e`
**Endpoint:** broad macro-F1 only
**CV:** strict leave-one-genome; fold-fit F2/F5 scaling and PCA-20
**PCA:** sklearn randomized, random_state=7, iterated_power=4, n_oversamples=10
**Classifier:** balanced multinomial logistic regression (scikit-learn)

## Results

| representation | folds | macro-F1 | accuracy | balanced accuracy | MCC |
|----------------|------:|---------:|---------:|------------------:|----:|
| `BC3_aa` | 20 | 0.1860 ± 0.0282 | 0.2610 | 0.2900 | 0.2258 |
| `F7_pca20_foldfit` | 20 | 0.0726 ± 0.0125 | 0.1204 | 0.1264 | 0.0869 |
| `concat_BC3_F7_pca20_foldfit` | 20 | 0.1908 ± 0.0267 | 0.2738 | 0.2854 | 0.2362 |

## G2 gate

- Expected/completed folds: **20/20**
- All 60 classifier fits converged: **YES**
- Δ macro-F1 (concat − BC3): **0.0049**, 95% CI [-0.0003, 0.0105] (genome-fold bootstrap)
- Status: **fail**
- Per-CDS predictions: `phase0/reports/probe_beyond_bc3_predictions.tsv`

The approximately 20-fold bootstrap has limited resolution.
A Pass supports development of a supervised MoE sidecar; it does not establish a retrieval sidecar.

