# `atlas_manifest.tsv` schema

**Version:** 0.1 (draft).
**Aligned to:** Final Phase 0 Plan §10 (Atlas and split design), §6.1 (Atlas versions A1-A4).
**Purpose:** Record the atlas versions built for retrieval — their construction parameters, member counts, and hit-capacity summaries. Retrieval keys off `atlas_id` and expects this file to be the single source of truth.

## File shape

Wide table, one row per atlas version. For P0-B, 4 rows: A1, A2, A3, A4. For P0-A, typically 1 row (`A1` only).

## Columns

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `atlas_id` | str | no | Stable atlas ID: `A1`, `A2`, `A3`, `A4` (P0-B); `A0_smoke` (P0-A). **Primary key.** |
| `label` | str | no | Human-readable label: `balanced`, `family_capped_100`, `taxonomy_balanced`, `composition_balanced`. |
| `split_policy` | str | no | Which splits file this atlas is built from: one of `random`, `leave_genome`, `leave_genus`. |
| `construction_rule` | str | no | Short JSON string capturing atlas-specific caps. Examples: `{"max_per_family": 100}` for A2; `{"max_per_genus": 10}` for A3; `{"gc_bins": 5, "length_bins": 4, "max_per_bin": 500}` for A4; `{}` for A1. Full JSON kept in the provenance sidecar. |
| `n_members` | int64 | no | Number of CDSs in the atlas. |
| `n_families` | int64 | no | Number of distinct `primary_family_label` values represented (empty labels excluded). |
| `n_genomes` | int64 | no | Number of distinct `genome_id` values represented. |
| `n_genera` | int64 | no | Number of distinct genera. |
| `n_phyla` | int64 | no | Number of distinct phyla. |
| `frac_pfam_labeled` | float32 | no | Fraction of atlas members with non-empty `pfam_ids`. |
| `frac_interpro_labeled` | float32 | no | Fraction with non-empty `interpro_ids`. |
| `frac_eggnog_labeled` | float32 | no | Fraction with non-empty `eggnog_og`. |
| `frac_kegg_labeled` | float32 | no | Fraction with non-empty `kegg_ko`. |
| `frac_hypothetical` | float32 | no | Fraction with `broad_label == "hypothetical-uncharacterized"`. |
| `median_family_size` | int64 | no | Median CDSs per family in the atlas. |
| `n_families_ge_3_genera` | int64 | no | Number of families represented across ≥3 distinct genera. Enables Plan §22 macro-family metrics. |
| `gc_p05` | float32 | no | 5th percentile of member GC content. |
| `gc_p95` | float32 | no | 95th percentile of member GC content. |
| `length_p05` | int64 | no | 5th percentile of member nucleotide length. |
| `length_p95` | int64 | no | 95th percentile of member nucleotide length. |
| `hit_capacity_E0_frac` | float32 | no | Fraction of `query` split CDSs with no same-family positive in this atlas (E0). |
| `hit_capacity_E1_frac` | float32 | no | Fraction with 1–4 same-family positives. |
| `hit_capacity_E2_frac` | float32 | no | Fraction with 5–19 same-family positives. |
| `hit_capacity_E3_frac` | float32 | no | Fraction with ≥20 same-family positives. |
| `hit_capacity_E4_frac` | float32 | no | Fraction with ≥5 same-family positives outside the query's genus. |
| `member_list_path` | str | no | Filesystem path (relative to `phase0/atlas/`) to `atlas_{atlas_id}_members.tsv` — a `cds_id`-only newline-separated list defining the atlas membership. |
| `build_utc` | str | no | ISO-8601 timestamp of atlas construction. |
| `code_commit` | str | no | git SHA of the builder code. |
| `seed` | int64 | no | RNG seed used for sampling / capping. |

## Sidecar files

- `phase0/atlas/atlas_{atlas_id}_members.tsv` — plain newline-separated `cds_id` list.
- `phase0/atlas/atlas_{atlas_id}_hitcap.tsv` — per-query, per-atlas hit-capacity detail: `(cds_id, atlas_id, n_same_family, n_same_family_cross_genus, eligibility_class)`. Retrieval evaluation joins on this rather than recomputing.
- `phase0/atlas/atlas_manifest.provenance.json` — full construction parameters (JSON), tool versions, input file hashes.

## Rebuild semantics

- Atlas construction is deterministic given `seed`, `construction_rule`, and the current `cds_metadata.tsv` + `splits_{...}.tsv`.
- Rebuilding an atlas with a different rule produces a new `atlas_id` (never overwrite `A2` with different `max_per_family`).
- Once frozen at end of P0-A, atlas manifests are appended-only through P0-B and P0-C.

## Related

- [cds_metadata.md](cds_metadata.md) — atlas members are a subset of eligible CDSs.
- [splits.md](splits.md) — atlas is drawn from the `atlas` rows of the specified `split_policy`.
- [family_labels.md](family_labels.md) — hit-capacity classes are computed off `primary_family_label`.
- Final Phase 0 Plan §6, §10.
