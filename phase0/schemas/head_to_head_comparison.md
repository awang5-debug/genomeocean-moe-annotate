# `head_to_head_comparison.tsv` schema

**Version:** 0.1 (draft).
**Aligned to:** Final Phase 0 Plan §22 (head-to-head comparison, added-value / unsafe-disagreement rates); Final Plan §10.3.
**Purpose:** Cell-by-cell head-to-head confusion between MoE (per feature view) and one traditional tool, under matched query / atlas / identity conditions. The primary artifact used to compute MoE added-value and MoE unsafe-disagreement — the two metrics that determine whether MoE has a defensible niche.

## Row grain

One row per `(feature_view, distance_metric, atlas_id, identity_setting, tool, tool_mode, database, output_level, eligibility_class, split_policy, regime)`.

## Columns

### Condition

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `feature_view` | str | no | MoE view being compared (`F1`–`F10`). |
| `distance_metric` | str | no | Distance metric used by MoE (`cosine` / `euclidean` / `jensen_shannon` / `standardized_cosine`). |
| `atlas_id` | str | no | Atlas version (`A0_smoke` / `A1`–`A4`). |
| `identity_setting` | str | no | `easy` / `medium` / `hard` / `very_hard`. |
| `tool` | str | no | Traditional tool: `diamond` / `mmseqs2` / `hmmer_pfam` / `hmmer_tigrfam` / `interproscan` / `eggnog_mapper` / `foldseek`. |
| `tool_mode` | str | no | Tool mode. |
| `database` | str | no | Reference DB used by the tool. For fair head-to-head, this is the same-universe atlas (`atlas_{atlas_id}`); full-DB comparisons live in separate rows and are annotated in `notes`. |
| `output_level` | str | no | `level_2_broad` or `level_3_family`. |
| `eligibility_class` | str | no | `E1` / `E2` / `E3` / `E4` / `all` / `atlas_eligible` (E0 rows are excluded from head-to-head). |
| `split_policy` | str | no | `random` / `leave_genome` / `leave_genus`. |
| `regime` | str | no | One of `easy_full_length` / `medium_full_length` / `remote_family` / `short_fragment_300bp` / `short_fragment_600bp` / `short_fragment_900bp` / `multi_domain` / `hypothetical_but_evidenced` / `truly_unknown`. Determines which queries are eligible (e.g. `multi_domain` restricts to `domain_architecture.is_multidomain == True`). See [metrics_dashboard.md](metrics_dashboard.md) "Regime cross-reference". |

### 8-cell head-to-head counts (§22)

Every count is the number of queries in this condition falling into each cell.

| Column | Type | Description |
|--------|------|-------------|
| `n_queries` | int64 | Total queries in this condition. |
| `n_moe_correct_trad_correct` | int64 | Both correct. |
| `n_moe_correct_trad_wrong` | int64 | MoE right, traditional wrong (with confident calls both sides). |
| `n_moe_correct_trad_nocall` | int64 | MoE right, traditional has no confident call (E-value / bit-score / coverage below threshold). |
| `n_moe_wrong_trad_correct` | int64 | MoE wrong, traditional correct. **This is the unsafe-disagreement pool.** |
| `n_moe_abstains_trad_correct` | int64 | MoE abstains, traditional correct. |
| `n_moe_abstains_trad_wrong` | int64 | MoE abstains, traditional wrong. |
| `n_both_abstain_or_nocall` | int64 | Neither made a confident call. |
| `n_conflicting_confident` | int64 | Both confident, disagreeing labels. Subset of `n_moe_wrong_trad_correct` or `n_moe_correct_trad_wrong` depending on ground truth. |

### Derived summary metrics

| Column | Type | Description |
|--------|------|-------------|
| `moe_added_value_rate` | float32 | `(n_moe_correct_trad_wrong + n_moe_correct_trad_nocall) / n_queries`. Plan's primary "MoE adds signal" metric. |
| `moe_unsafe_disagreement_rate` | float32 | `n_conflicting_confident_where_trad_correct / n_queries_where_trad_has_strong_correct_call`. Must be low per Plan §22. |
| `moe_precision` | float32 | Precision of MoE confident calls in this condition. |
| `moe_coverage` | float32 | Fraction of queries where MoE made a confident call. |
| `trad_precision` | float32 | Precision of traditional-tool top-hit calls. |
| `trad_coverage` | float32 | Fraction of queries where traditional tool made a confident call. |
| `ci_low_added_value` | float32 | Bootstrap 95 % CI low for `moe_added_value_rate`. |
| `ci_high_added_value` | float32 | Bootstrap 95 % CI high. |
| `ci_low_unsafe` | float32 | Bootstrap 95 % CI low for `moe_unsafe_disagreement_rate`. |
| `ci_high_unsafe` | float32 | Bootstrap 95 % CI high. |

### Correctness definitions

- **MoE correct at Level 2:** the query's `broad_label` matches the plurality broad label among the MoE top-k neighbors, AND the calibrated confidence exceeds the Level-2 threshold.
- **MoE correct at Level 3:** the query's `primary_family_label` matches the plurality (or top-purity) family label among MoE top-k neighbors, AND calibrated confidence exceeds Level-3 threshold, AND the required minimum rules (cross-genome support, hard-negative margin, bootstrap stability, feature-view agreement) all pass.
- **Traditional correct:** for sequence tools, top-hit's family label matches query's. For profile tools, top domain hit's Pfam accession matches (or is in the query's Pfam clan). For eggNOG, OG assignment matches (or COG category matches, depending on `output_level`).
- **Confident call:** tool-specific — DIAMOND `bit_score > 40 AND e_value < 1e-5`; HMMER `e_value < 1e-5`; MoE per calibration.

## Related

- [retrieval_topk.md](retrieval_topk.md) — supplies MoE calls.
- [traditional_tool_results.md](traditional_tool_results.md) — supplies traditional calls.
- [calibration.md](calibration.md) — defines MoE confident-call threshold.
- Final Phase 0 Plan §22; Final Plan §10.3, §10.4.
