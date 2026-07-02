# `hard_negatives.tsv` schema

**Version:** 0.1 (draft).
**Aligned to:** Final Phase 0 Plan §17 (Hard-negative controls) and §10.7 (Hard-negative metrics).
**Purpose:** Persist, for each query, the set of hard-negative CDSs (or synthetic sequences) constructed under each matching criterion, and the resulting MoE distance margin. Consumed by evaluation (AUROC/AUPRC), calibration (per-view margin gates), and per-query reporting.

## Two-file layout

- `hard_negatives_pairs.tsv` — one row per `(query, negative)` pair.
- `hard_negatives_summary.tsv` — one row per `(query, feature_view, matching_criterion)` aggregate.

## `hard_negatives_pairs.tsv` columns

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `query_cds_id` | str | no | Query CDS. |
| `negative_cds_id` | str | yes | Negative CDS. For synthetic negatives (shuffled / synonymous-recoded), a synthetic ID prefixed `SYN:` with a sha256 payload identifier. |
| `matching_criterion` | str | no | One of: `same_genome_diff_family`, `same_genus_diff_family`, `gc_matched_diff_family`, `codon_matched_diff_family`, `length_matched_diff_family`, `same_broad_diff_family`, `aa_composition_matched_diff_family`, `low_complexity_control`, `shuffled_sequence`, `synonymous_recoded_cds`. |
| `criterion_delta` | float32 | yes | For matched criteria, the residual difference (e.g. `abs_gc_diff`, `codon_cosine_distance`). Empty for same-genome / same-genus / same-broad selections. |
| `is_synthetic` | bool | no | `True` for shuffled / synonymous-recoded rows. |
| `synthetic_source_cds_id` | str | yes | For synthetic rows, the seed CDS used to generate the synthetic sequence. |
| `pair_seed` | int64 | no | RNG seed for pair generation (per query). |

## `hard_negatives_summary.tsv` columns

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `query_cds_id` | str | no | Query CDS. |
| `feature_view` | str | no | Feature view (F1–F10). |
| `atlas_id` | str | no | Atlas ID. |
| `identity_setting` | str | no | Identity setting. |
| `matching_criterion` | str | no | Same enum as above. |
| `n_positives` | int32 | no | Number of same-family positives available in the atlas for this query under this identity setting. |
| `n_negatives` | int32 | no | Number of hard negatives sampled. |
| `mean_positive_distance` | float32 | no | Mean MoE distance from query to same-family atlas members. |
| `mean_negative_distance` | float32 | no | Mean MoE distance from query to hard negatives. |
| `min_positive_distance` | float32 | no | Nearest same-family positive. |
| `min_negative_distance` | float32 | no | Nearest hard negative. |
| `positive_negative_margin` | float32 | no | `min_negative_distance - min_positive_distance`. Positive = positive is closer than nearest hard negative. |
| `auroc` | float32 | yes | Per-query AUROC of same-family vs hard-negative distance ranking. Empty when `n_positives == 0`. |
| `auprc` | float32 | yes | Per-query AUPRC. |
| `normalized_auprc` | float32 | yes | `auprc / baseline_auprc` where baseline is `n_positives / (n_positives + n_negatives)`. |
| `hard_negative_margin_pass` | bool | no | `True` iff `positive_negative_margin > 0` (per-query gate for Level-3 confidence per Plan §20). |

## Matching tolerances (from Plan §17)

Recorded in `hard_negatives.provenance.json`, applied at pair generation time:

- GC: within 2–3 percentage points.
- GC3: within 3–5 percentage points.
- Length: within 10–20 %.
- Codon usage: nearest-K by codon-vector cosine distance.
- AA composition: nearest-K by aa-vector cosine distance.
- `n_negatives_per_criterion`: default 20; recorded.
- `low_complexity_source`: how low-complexity controls were generated (e.g. K-repeat AA runs).
- `shuffle_method`: nucleotide-level Fisher-Yates preserving GC.
- `synonymous_recoding_method`: codon-swap preserving translated protein.

## Related

- [cds_metadata.md](cds_metadata.md) — GC / codon / length / aa columns used for matching.
- [feature_manifest.md](feature_manifest.md) — feature arrays used for distance computation.
- [calibration.md](calibration.md) — consumes `hard_negative_margin_pass` as a Level-3 gate.
- Final Phase 0 Plan §17, §10.7, §20.
