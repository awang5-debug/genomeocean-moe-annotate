# `leakage_report.json` + supporting tables schema

**Version:** 0.1 (draft).
**Aligned to:** Final Phase 0 Plan §18 (Leakage analysis) and §10.6.
**Purpose:** Quantify, per feature view, how much of the retrieval signal is driven by confounders (GC, GC3, length, genome ID, genus, phylum, source dataset, codon usage) rather than function. Feeds the feature-view selection decision and the Level-2 / Level-3 confidence gate ("leakage risk").

## Files in this group

- `leakage_report.json` — top-level summary keyed by feature view.
- `leakage_probes.tsv` — per-feature-view probe results in long format.
- `leakage_neighbor_stats.tsv` — retrieval-based leakage stats (same-genus wrong-family rate, drop after excluding same genus).

## `leakage_report.json` structure

```json
{
  "schema_version": "0.1",
  "generated_utc": "…",
  "feature_manifest_sha256": "…",
  "atlas_manifest_sha256": "…",
  "per_view": {
    "F1": {
      "gc_r2": 0.42,
      "gc3_r2": 0.51,
      "length_r2": 0.08,
      "genome_macro_f1": 0.61,
      "genus_macro_f1": 0.55,
      "phylum_macro_f1": 0.72,
      "source_dataset_accuracy": null,
      "same_genus_wrong_family_rate": 0.18,
      "topk_drop_after_excluding_same_genus": 0.05,
      "codon_distance_correlation": 0.44,
      "leakage_status": "LOW | MEDIUM | HIGH_TAXONOMY | HIGH_GC | HIGH_CODON",
      "acceptable_for_level_2": true,
      "acceptable_for_level_3": true,
      "notes": "…"
    },
    "F6": {
      "gc_r2": 0.29,
      "gc3_r2": 0.31,
      "length_r2": 0.15,
      "genome_macro_f1": 0.88,
      "genus_macro_f1": 0.83,
      "phylum_macro_f1": 0.92,
      "same_genus_wrong_family_rate": 0.34,
      "topk_drop_after_excluding_same_genus": 0.31,
      "leakage_status": "HIGH_TAXONOMY",
      "acceptable_for_level_2": false,
      "acceptable_for_level_3": false,
      "notes": "Hidden state dominated by taxonomy per §18; not usable as primary annotation evidence."
    }
  }
}
```

## `leakage_probes.tsv` columns

Every probe is trained on the atlas split, evaluated on the query split. One row per `(feature_view, probe_target, probe_type)`.

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `feature_view` | str | no | F1–F10. |
| `probe_target` | str | no | One of `gc_content`, `gc3_content`, `nt_length`, `genome_id`, `genus`, `phylum`, `source_dataset`, `codon_usage_dim`. |
| `probe_type` | str | no | `linear_regression`, `logistic_regression`, `xgboost_classifier`, `mlp_regression`. |
| `probe_hyperparams` | str | yes | JSON string with hyperparameters (regularization, learning rate, epochs). |
| `train_split` | str | no | Always `atlas` per §12. |
| `eval_split` | str | no | Usually `query`. |
| `metric_name` | str | no | `r2`, `macro_f1`, `accuracy`, `pearson`. |
| `metric_value` | float32 | no | The metric. |
| `n_train` | int64 | no | Rows used for training. |
| `n_eval` | int64 | no | Rows used for evaluation. |
| `seed` | int64 | no | RNG seed. |
| `run_utc` | str | no | Timestamp. |

## `leakage_neighbor_stats.tsv` columns

Retrieval-based leakage: does MoE tend to retrieve same-genus wrong-family neighbors more often than same-family neighbors?

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `feature_view` | str | no | Feature view. |
| `atlas_id` | str | no | Atlas ID. |
| `identity_setting` | str | no | Identity setting. |
| `same_genus_wrong_family_rate_top10` | float32 | no | Fraction of top-10 neighbors that share `query_genus` but not `query_family_label`. |
| `same_family_rate_top10` | float32 | no | Fraction of top-10 neighbors sharing `query_family_label`. |
| `ratio_same_genus_wrong_over_same_family` | float32 | no | `same_genus_wrong_family_rate_top10 / same_family_rate_top10`. Values > 1 indicate taxonomy-dominated retrieval. |
| `topk_drop_after_excluding_same_genus` | float32 | no | Difference in family retrieval@10 between including and excluding same-genus atlas members. Large positive = same-genus neighbors were carrying most of the "correct" signal. |
| `n_eval_queries` | int32 | no | Queries used. |

## Leakage-status enum

Determined at report-writing time from the numeric probe results per hard-coded thresholds (subject to refinement during P0-A):

- `LOW` — all `_r2 < 0.3` and `genus_macro_f1 < 0.5` and `same_genus_wrong_family_rate < 0.1`.
- `MEDIUM` — some probe elevated but no single dominant confounder.
- `HIGH_TAXONOMY` — `genus_macro_f1 > 0.7` OR `topk_drop_after_excluding_same_genus > 0.2`.
- `HIGH_GC` — `gc_r2 > 0.6`.
- `HIGH_CODON` — `codon_distance_correlation > 0.7`.

`acceptable_for_level_2` and `acceptable_for_level_3` are derived booleans defined in `calibration.md`.

## Related

- [feature_manifest.md](feature_manifest.md) — provides feature arrays.
- [cds_metadata.md](cds_metadata.md) — provides probe targets.
- [calibration.md](calibration.md) — consumes `acceptable_for_level_X`.
- Final Phase 0 Plan §18, §10.6.
