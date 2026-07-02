# `domain_architecture.tsv` schema

**Version:** 0.1 (draft).
**Aligned to:** Final Phase 0 Plan §9 (Domain architecture labels), §16 Regime 6 (Multi-domain protein benchmark), §19 (Window-level benchmark).
**Purpose:** Per-CDS ordered domain architecture string built from Pfam/InterPro annotations. Enables Level-4 (domain-architecture) evaluation, multi-domain protein regime T5, and window-level architecture-match scoring.

## Columns

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `cds_id` | str | no | Primary key. Foreign key to `cds_metadata.tsv`. |
| `n_domains` | int32 | no | Number of Pfam/InterPro domain hits on the protein (0 if none). |
| `architecture_pfam` | str | yes | `\|`-separated ordered Pfam short names by protein N→C position (e.g. `ABC_tran\|TM_region`). Empty if no Pfam hits. |
| `architecture_interpro` | str | yes | `\|`-separated ordered InterPro short names by position. |
| `architecture_pfam_acc` | str | yes | `\|`-separated ordered Pfam accessions (same order as `architecture_pfam`). |
| `architecture_interpro_acc` | str | yes | `\|`-separated ordered InterPro accessions. |
| `domain_starts_aa` | str | yes | `\|`-separated 1-based start positions in amino-acid coordinates (one per domain in `architecture_pfam_acc`). |
| `domain_ends_aa` | str | yes | `\|`-separated 1-based end positions. |
| `domain_evalues` | str | yes | `\|`-separated E-values (same order). |
| `domain_bitscores` | str | yes | `\|`-separated bit scores. |
| `is_multidomain` | bool | no | `True` iff `n_domains >= 2` and at least two domains have non-overlapping coordinates. |
| `architecture_class` | str | yes | Coarse architecture class for stratification: `single`, `tandem_repeat`, `multi_distinct`, `signal_plus_core`, `unresolved`. |
| `evaluation_eligible` | bool | no | `True` if the row is usable for Level-4 evaluation (i.e., `n_domains >= 2` and non-overlapping). |

## Ordering and format

- Domains are ordered by `domain_starts_aa` ascending. Ties (same start) broken by descending E-value.
- Pfam short name is preferred over accession in `architecture_pfam` for readability; accessions are always available in `architecture_pfam_acc` for machine matching.
- Overlapping domain hits from the same source: keep the one with the better E-value; the other is dropped from the ordered list but remains discoverable via the raw HMMER/InterProScan output stored under `phase0/data/traditional/`.

## Regime-specific consumers

- **Regime T5 (multi-domain proteins):** filters on `is_multidomain == True`.
- **Regime 6 (window benchmark, plan §19):** joins on `cds_id` to compute window-to-domain retrieval and adjacent-window agreement.
- **Level-4 scoring:** compares predicted architecture from windowed retrieval to `architecture_pfam` under exact-match, partial-match, and clan-level relaxation modes.

## Related

- [cds_metadata.md](cds_metadata.md) — `domain_architecture` column is populated as `architecture_pfam` at extraction time for convenience; this file holds the full picture.
- [family_labels.md](family_labels.md) — Pfam-clan info lives there.
