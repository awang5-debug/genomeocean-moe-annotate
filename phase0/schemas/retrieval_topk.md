# `retrieval_topk.tsv` schema

**Version:** 0.1 (draft).
**Aligned to:** Final Phase 0 Plan §13 (Retrieval design) — column list is a direct implementation of §13's "For every query-neighbor pair, save …" requirement.
**Purpose:** One row per (query, feature_view, atlas_id, identity_setting, distance_metric, neighbor_rank). This is the canonical result of retrieval — every metric, head-to-head comparison, error analysis, and calibration input reads from this file.

## Columns

### Query context

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `query_id` | str | no | Query entity ID. For whole-CDS feature views (F1-F8, F10), this is a `cds_id` and joins to `cds_metadata.tsv`. For window-level views (F9), this is a window ID from `phase0/features/F9/index.tsv` in the format `{cds_id}#w{window_size_bp}_{start}_{end}`. Use `query_id_type` to disambiguate. |
| `query_id_type` | str | no | `cds` or `window`. Trivially derivable from `feature_view` (whole-CDS views → `cds`; `F9` → `window`) but denormalized for join safety. |
| `query_cds_id` | str | no | The parent `cds_id`. Equal to `query_id` when `query_id_type == cds`. For windows, the underlying CDS. Enables per-CDS aggregation of window results. |
| `query_split_policy` | str | no | Which split policy: `random`, `leave_genome`, `leave_genus`. |
| `feature_view` | str | no | View ID from `feature_manifest.json` (`F1`–`F10`). |
| `atlas_id` | str | no | Atlas version from `atlas_manifest.tsv` (`A0_smoke`, `A1`–`A4`). |
| `identity_setting` | str | no | One of `easy`, `medium`, `hard`, `very_hard` per §11. Records which atlas members were removed for this query. |
| `distance_metric` | str | no | One of `cosine`, `euclidean`, `jensen_shannon`, `standardized_cosine`. Records which metric produced the ranking. |
| `query_eligibility_class` | str | no | E0–E4 from atlas hit capacity. `E0` rows are retained for provenance but excluded from family-level metrics. |
| `run_id` | str | no | Unique ID for the retrieval run producing this row; joins to `retrieval_runs.tsv` for run-level metadata. |

### Neighbor result

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `neighbor_rank` | int32 | no | 1-based rank in the top-k list. |
| `neighbor_id` | str | no | Retrieved atlas entity ID. For whole-CDS views, a `cds_id`. For F9 windows, a window ID. |
| `neighbor_cds_id` | str | no | Parent `cds_id` of the neighbor. Equal to `neighbor_id` when the atlas is whole-CDS. |
| `distance` | float32 | no | Distance value under `distance_metric`. Lower is closer. |

### Label match (from `family_labels.tsv` and `broad_labels.tsv`)

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `query_family_label` | str | yes | From `family_labels.primary_family_label`. |
| `query_family_source` | str | yes | From `family_labels.primary_family_source`. |
| `neighbor_family_label` | str | yes | Neighbor's primary family label. |
| `neighbor_family_source` | str | yes | Neighbor's primary family source. |
| `same_family` | bool | no | `True` iff `query_family_label == neighbor_family_label` and both non-empty. |
| `same_pfam_clan` | bool | no | `True` iff query and neighbor share any Pfam clan (from `family_labels.pfam_clan`). |
| `query_broad_label` | str | yes | From `broad_labels.broad_label`. |
| `neighbor_broad_label` | str | yes | Neighbor's broad label. |
| `same_broad` | bool | no | `True` iff `query_broad_label == neighbor_broad_label` and both are not `mixed-ambiguous` / `hypothetical-uncharacterized`. |

### Taxonomy match

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `query_genus` | str | yes | Query genus. |
| `neighbor_genus` | str | yes | Neighbor genus. |
| `same_genus` | bool | no | Genus equality. |
| `same_phylum` | bool | no | Phylum equality. |

### Compositional context

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `query_gc` | float32 | no | Query GC content. |
| `neighbor_gc` | float32 | no | Neighbor GC content. |
| `abs_gc_diff` | float32 | no | `|query_gc - neighbor_gc|`. |
| `query_length` | int64 | no | Query nt length. |
| `neighbor_length` | int64 | no | Neighbor nt length. |
| `abs_length_diff` | int64 | no | `|query_length - neighbor_length|`. |

### Naming / architecture context

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `neighbor_product_name` | str | yes | Neighbor's raw product name. |
| `neighbor_product_is_generic` | bool | no | Whether the product name is on the generic deny list. |
| `neighbor_domain_architecture` | str | yes | Neighbor's `architecture_pfam` string. |
| `same_architecture_exact` | bool | no | Exact domain-architecture equality. |
| `same_architecture_partial` | bool | no | Overlap in at least one domain between query and neighbor architecture. |

## Row-count expectation

For each (query_id, feature_view, atlas_id, identity_setting, distance_metric), write exactly `topk` rows (typically topk ∈ {1, 5, 10, 50}; retain the max — usually 50 — and derive smaller-k metrics by filtering `neighbor_rank <= k`).

Total row count is `n_queries × n_feature_views × n_atlas_versions × n_identity_settings × n_distance_metrics × topk`. This can be large; the file is expected to grow to millions of rows. Store as TSV during P0-A for grep-ability; **switch to Parquet at P0-B** if the row count exceeds ~10M (documented at the P0-A freeze).

## Companion file: `retrieval_runs.tsv`

Small per-run metadata table joined via `run_id`:

| Column | Description |
|--------|-------------|
| `run_id` | Unique run ID. |
| `run_utc` | Timestamp. |
| `code_commit` | git SHA. |
| `feature_manifest_path` | Which manifest was used. |
| `feature_manifest_sha256` | Its hash. |
| `atlas_manifest_path` | Which atlas manifest. |
| `wall_time_s` | Runtime. |
| `n_queries` | Query count. |
| `topk` | Top-k requested. |
| `notes` | Free-text. |

## Related

- [feature_manifest.md](feature_manifest.md) — source of `feature_view`.
- [atlas_manifest.md](atlas_manifest.md) — source of `atlas_id`.
- [family_labels.md](family_labels.md), [broad_labels.md](broad_labels.md) — source of label columns.
- [head_to_head_comparison.md](head_to_head_comparison.md) — consumer that joins this file with `traditional_tool_results.tsv`.
- Final Phase 0 Plan §13.
