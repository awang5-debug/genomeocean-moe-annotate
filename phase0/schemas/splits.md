# `splits_{random,leave_genome,leave_genus}.tsv` schema

**Version:** 0.1 (draft).
**Aligned to:** Final Phase 0 Plan §7 (split sizes), §10 (Atlas and split design), §16 Regime 3 (leave-genome-out and leave-genus-out).
**Purpose:** Persist split assignments produced by the split pipeline. Three files, identical schema, differing in the constraint applied at assignment time.

Three files: `splits_random.tsv`, `splits_leave_genome.tsv`, `splits_leave_genus.tsv`.

## Columns

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `cds_id` | str | no | Primary key. Foreign key to `cds_metadata.tsv`. |
| `split` | str | no | One of `atlas`, `calibration`, `query`, `excluded`. |
| `split_reason` | str | yes | For `excluded` rows, a short reason code (`ineligible`, `taxonomy_balance`, `family_cap`, `low_complexity_reserved`, `no_family_label`, `duplicate_of`). Empty for atlas/calibration/query. |
| `split_policy` | str | no | Redundant self-describing field: `random`, `leave_genome`, or `leave_genus`. Constant per file — kept so joined tables are self-explanatory. |
| `seed` | int64 | no | Split RNG seed used. Constant per file. |
| `holdout_group` | str | yes | For `leave_genome` / `leave_genus`: the held-out `genome_id` or `genus` that the row's query membership derives from. Empty for `random` and for atlas/calibration rows. |

## Constraints per policy

### `splits_random.tsv`
- Simple stratified random split targeting the Plan §7 sizes: atlas 12,000–20,000; calibration 4,000–6,000; query/test 4,000–6,000 for P0-B.
- Stratified on `(genome_id, primary_family_label)` where family labels are known; falls back to `(genome_id, broad_label)`.
- No taxonomy constraint — any genome may contribute to any split.

### `splits_leave_genome.tsv`
- Query CDSs come from a set of held-out genomes; atlas contains only the remaining genomes; calibration is drawn from the atlas genome pool.
- Held-out genome set chosen to preserve GC and taxonomic coverage per §5.2.

### `splits_leave_genus.tsv`
- Same idea, one level up: held-out genera; atlas contains only genomes outside those genera.
- Assignment enforces that at least K genera per phylum remain in the atlas so cross-genus retrieval is testable.

## Row-count guarantees

- Each file has exactly one row per `cds_id` in `cds_metadata.tsv`.
- Ineligible CDSs (`cds_metadata.eligible == False`) always get `split = excluded, split_reason = ineligible`.
- Sum of `atlas + calibration + query` sizes must match the plan's targets ± 10% per split file; deviations are logged.

## Denormalization

`cds_metadata.tsv` carries `split_random`, `split_leave_genome`, `split_leave_genus` columns duplicated from these files, so no join is needed at retrieval time. This file is the authoritative source; the metadata columns are a materialized view.

## Related

- [cds_metadata.md](cds_metadata.md) — `split_random` / `split_leave_genome` / `split_leave_genus` columns.
- [atlas_manifest.md](atlas_manifest.md) — atlas versions are built as further filters on top of the atlas rows here.
- Final Phase 0 Plan §7, §10, §16 Regime 3.
