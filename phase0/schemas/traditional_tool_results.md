# `traditional_tool_results.tsv` schema

**Version:** 0.1 (draft).
**Aligned to:** Final Phase 0 Plan §14 (Baselines), Final Plan §9 (Fair comparison with BLAST/DIAMOND/HMMER), Final Plan §10.2 (Traditional-tool metrics).
**Purpose:** Normalized long table capturing outputs from every traditional annotation tool that participates in the head-to-head comparison. Each tool's native output is parsed into a common row format so the head-to-head pipeline can consume all tools with one code path.

## Row grain

One row per `(query_cds_id, tool, tool_mode, atlas_id, identity_setting, hit_rank)`.

## Columns

### Query context

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `query_cds_id` | str | no | Query CDS ID. Foreign key to `cds_metadata.tsv`. |
| `query_split` | str | no | Split policy: `random`, `leave_genome`, `leave_genus`. |
| `run_id` | str | no | Foreign key to `traditional_runs.tsv` for per-run metadata. |

### Tool context

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `tool` | str | no | One of `diamond`, `mmseqs2`, `hmmer_pfam`, `hmmer_tigrfam`, `interproscan`, `eggnog_mapper`, `foldseek`. |
| `tool_mode` | str | no | Tool-specific mode: DIAMOND `blastp` / `blastx`; MMseqs2 `search` / `easy-search`; HMMER `hmmscan` / `hmmsearch`; InterProScan `full`; eggNOG `diamond` / `hmmer`; Foldseek `easy-search`. |
| `tool_version` | str | no | Version string as reported by the tool. |
| `database` | str | no | Reference database used. For same-universe comparisons: `atlas_{atlas_id}`. For full-database: `pfam_37.0`, `refseq_2024_06`, `eggnog_5.0`, etc. |
| `atlas_id` | str | yes | For same-universe comparisons, the atlas version restricting the search space. Empty for full-database runs. |
| `identity_setting` | str | yes | For same-universe comparisons: `easy` / `medium` / `hard` / `very_hard`. Empty for full-database. |

### Hit

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `hit_rank` | int32 | no | 1-based rank among returned hits for this query under this tool+mode+database. |
| `hit_target_id` | str | yes | For sequence tools: target `cds_id` (same-universe) or subject accession (full-database). For HMMER: Pfam / TIGRFAM accession. For InterProScan: signature accession. For eggNOG: OG ID. |
| `hit_target_family_label` | str | yes | Normalized family label of the hit — for sequence hits, joined via `family_labels.primary_family_label` of the hit target; for profile hits, the profile accession itself. |
| `hit_target_broad_label` | str | yes | Normalized broad label of the hit (same join). |
| `bit_score` | float32 | yes | Bit score (sequence tools). Nullable for tools that don't emit one. |
| `e_value` | float64 | yes | E-value (sequence + profile tools). |
| `percent_identity` | float32 | yes | Percent identity (sequence tools). |
| `alignment_length` | int32 | yes | Alignment length in aa or bp depending on tool_mode. |
| `query_coverage` | float32 | yes | Fraction of query covered by the alignment. |
| `target_coverage` | float32 | yes | Fraction of target/profile covered by the alignment. |
| `domain_start_aa` | int32 | yes | For profile tools: domain start on query protein. |
| `domain_end_aa` | int32 | yes | Domain end on query protein. |

### Derived per-hit fields (correctness)

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `same_family_hit` | bool | no | `True` iff `hit_target_family_label == family_labels.primary_family_label[query_cds_id]` and both non-empty. |
| `same_pfam_clan_hit` | bool | no | Pfam-clan match. |
| `same_broad_hit` | bool | no | Broad-function match. |
| `same_genus_hit` | bool | no | Same-genus (sequence tools only). |
| `identity_bin` | str | yes | For sequence tools: identity binning `≥90` / `70-90` / `50-70` / `30-50` / `<30`. |

## Companion: `traditional_runs.tsv`

| Column | Description |
|--------|-------------|
| `run_id` | Unique per (tool, tool_mode, database, atlas_id, identity_setting, run_utc). |
| `run_utc`, `code_commit`, `wall_time_s` | Standard run metadata. |
| `command_line` | Full command line executed. |
| `search_config_json` | Tool-specific parameters as JSON (e.g. `{"evalue": 1e-5, "sensitivity": "very-sensitive"}`). |
| `database_sha256` | Hash of the reference database used. |
| `n_queries` | Query count. |
| `top_hits_kept` | `top_hits_kept` per query in this run. |

## Aggregate summary sidecar: `traditional_summary.tsv`

Per (tool, tool_mode, database, atlas_id, identity_setting): top-hit correctness rate, top-10 correctness rate, mean bit score, mean identity, coverage at fixed precision, and per-identity-bin correctness — a single-row-per-condition summary used directly by the metrics dashboard so the head-to-head does not need to re-aggregate the long table for every plot.

## Related

- [head_to_head_comparison.md](head_to_head_comparison.md) — direct consumer.
- [metrics_dashboard.md](metrics_dashboard.md) — aggregate consumer.
- [family_labels.md](family_labels.md) — source of `hit_target_family_label`.
- Final Phase 0 Plan §14, §22; Final Plan §9, §10.2.
