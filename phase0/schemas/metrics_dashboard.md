# `metrics_dashboard.tsv` schema

**Version:** 0.1 (draft).
**Aligned to:** Final Phase 0 Plan §22 (Metrics) and §23 (Decision gates); Final Plan §10.
**Purpose:** Every scalar metric that goes into the Phase 0 decision memo lives in this one long-format table. The dashboard, the decision memo, and any per-condition plot read directly from here. Storing everything in long format avoids a proliferation of one-off per-metric tables and makes bootstrap CIs first-class.

## Long-format columns

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `metric_family` | str | no | Coarse grouping: `retrieval`, `broad_function`, `traditional_tool`, `head_to_head`, `hard_negative`, `leakage`, `calibration`, `stability`, `coverage_hitcap`, `time_cost`. |
| `metric_name` | str | no | Fully-qualified metric name (e.g. `retrieval_at_10`, `precision_at_10`, `map`, `macro_family_retrieval_at_10`, `moe_added_value_rate`, `moe_unsafe_disagreement_rate`, `broad_precision_at_coverage_20`, `level_3_family_precision_at_coverage_10`, `gc_r2`, `genus_macro_f1`, `topk_drop_after_excluding_same_genus`, `hard_negative_margin_pass_rate`, `expected_calibration_error_level_2`, `bootstrap_stability_atlas_agreement_frac`). |
| `method` | str | no | `moe` (with `feature_view` + `distance_metric` populated) or `traditional` (with `tool` populated) or `baseline` (with `baseline_name`) or `random`. |
| `feature_view` | str | yes | For MoE rows: view ID from `feature_manifest.json` (`F1`–`F10`). Empty for non-MoE rows. |
| `distance_metric` | str | yes | For MoE rows: distance metric (`cosine`, `euclidean`, `jensen_shannon`, `standardized_cosine`). Empty for non-MoE rows. |
| `tool` | str | yes | For traditional-tool rows: `diamond` / `mmseqs2` / `hmmer_pfam` / `hmmer_tigrfam` / `interproscan` / `eggnog_mapper` / `foldseek`. Empty otherwise. |
| `tool_mode` | str | yes | Tool mode (`blastp`, `blastx`, `search`, `hmmscan`, `hmmsearch`, `easy-search`, `full`, `diamond`, `hmmer`). Empty for non-traditional rows. |
| `baseline_name` | str | yes | For composition baseline rows: `BC0_random_label_frequency` / `BC1_gc` / `BC2_codon` / `BC3_kmer_tetranucleotide` / `BC4_aa_composition` / `BC5_length`. Empty otherwise. |
| `atlas_id` | str | yes | Atlas version (`A1`–`A4`, `A0_smoke`). Empty for atlas-agnostic metrics (e.g., atlas quality itself). |
| `identity_setting` | str | yes | `easy` / `medium` / `hard` / `very_hard`. Empty for identity-agnostic metrics. |
| `split_policy` | str | no | `random` / `leave_genome` / `leave_genus`. |
| `eligibility_class` | str | yes | One of `all` / `atlas_eligible` / `E0` / `E1` / `E2` / `E3` / `E4` / `level_2_accepted` / `level_3_accepted` / `subset`. Empty means the metric was not stratified by eligibility. `level_2_accepted` / `level_3_accepted` denote the subset of queries where the calibrated Level-2 / Level-3 gate fired. `subset` is used with `stratifier` for calibration-defined selected subsets. |
| `regime` | str | yes | `easy_full_length` / `medium_full_length` / `remote_family` / `short_fragment_300bp` / `short_fragment_600bp` / `short_fragment_900bp` / `multi_domain` / `hypothetical_but_evidenced` / `truly_unknown`. Empty for regime-agnostic metrics. See "Regime cross-reference" below for mapping to Plan Regime N / T N labels. |
| `output_level` | str | yes | `level_2_broad` / `level_3_family` / `level_4_architecture` / `level_5_name`. Empty for retrieval-level metrics. |
| `stratifier` | str | yes | Optional per-family / per-category / per-genome stratification. Format: `family:{primary_family_label}`, `category:{broad_label}`, `genome:{genome_id}`, `genus:{genus}`, or `family:*` (all families, one row per family) / `category:*` / `genome:*` / `genus:*` as a wildcard stratifier. Empty for fully aggregated rows. Referenced by G-PASS-05 / G-PASS-06 in [decision_gates.md](decision_gates.md). |
| `matching_criterion` | str | yes | For hard-negative-scoped metrics, the criterion this row is restricted to. Values: `same_genome_diff_family`, `same_genus_diff_family`, `gc_matched_diff_family`, `codon_matched_diff_family`, `length_matched_diff_family`, `same_broad_diff_family`, `aa_composition_matched_diff_family`, `low_complexity_control`, `shuffled_sequence`, `synonymous_recoded_cds`, or `aggregate` (combined across all criteria). Empty for non-hard-negative metrics. |
| `value` | float64 | no | The metric value. |
| `ci_low` | float32 | yes | Bootstrap 95 % CI low (empty if not computed). |
| `ci_high` | float32 | yes | Bootstrap 95 % CI high. |
| `bootstrap_type` | str | yes | `by_query` / `by_family` / `by_genome` — determines what was resampled per Plan §22 (bootstrap by query CDS, family, and genome). |
| `n_bootstrap` | int32 | yes | Number of bootstrap iterations. |
| `n_sample` | int64 | no | Denominator used in the metric computation. |
| `computed_utc` | str | no | ISO-8601 timestamp. |
| `code_commit` | str | no | git SHA of the metric code. |
| `notes` | str | yes | Free-text. |

## Regime cross-reference

Regime enum values in this file collapse the two overlapping Plan numbering schemes (Phase 0 Plan §15-16 "Regime N", Final Plan §9.2 "T N") into a single canonical set. The table below documents the mapping so the dashboard is unambiguously joinable with either plan text.

| Enum value | Phase 0 Plan §15-16 | Final Plan §9.2 |
|------------|---------------------|-----------------|
| `easy_full_length` | Regime 1 | T1 |
| `medium_full_length` | Regime 2 | T2 |
| `remote_family` | Regime 4 | T3 |
| `short_fragment_300bp` | Regime 5 (300 bp) | T4 (300 bp) |
| `short_fragment_600bp` | Regime 5 (600 bp) | T4 (600 bp) |
| `short_fragment_900bp` | Regime 5 (900 bp) | T4 (900 bp) |
| `multi_domain` | Regime 6 | T5 |
| `hypothetical_but_evidenced` | Regime 7 | T6 |
| `truly_unknown` | — | T7 |

Phase 0 Plan Regime 3 (leave-genome-out / leave-genus-out) is not a `regime` value here; it is captured by `split_policy = leave_genome` / `leave_genus`.

## Decision-gate expansions

Plan §23 pass criteria are boolean predicates over specific rows of this table. Documented in [decision_gates.md](decision_gates.md) as SQL-style expressions referencing `metric_family`, `metric_name`, `method`, `feature_view`, `distance_metric`, `output_level`, `eligibility_class`, `stratifier`, `matching_criterion`, `regime`, `split_policy`, `atlas_id`, `identity_setting`, and thresholds — so the "pass / partial / fail" decision is fully derivable from the dashboard.

## Companion: `metrics_dashboard.provenance.json`

Records how the table was built:

- Which upstream files were joined (`retrieval_topk.tsv` + `family_labels.tsv` + `broad_labels.tsv` + `traditional_tool_results.tsv` + `hard_negatives.tsv` + `leakage_report.json`) with their sha256.
- Code commit of the aggregator.
- Aggregator seed (for bootstrap reproducibility).
- Wall time.

## Related

- [retrieval_topk.md](retrieval_topk.md), [traditional_tool_results.md](traditional_tool_results.md), [head_to_head_comparison.md](head_to_head_comparison.md), [hard_negatives.md](hard_negatives.md), [leakage_report.md](leakage_report.md), [calibration.md](calibration.md) — all upstream tables aggregated here.
- Final Phase 0 Plan §22, §23; Final Plan §10, §18.
