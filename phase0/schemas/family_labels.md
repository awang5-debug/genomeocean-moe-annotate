# `family_labels.tsv` schema

**Version:** 0.1 (draft).
**Aligned to:** Final Phase 0 Plan §9 (Family-level labels priority hierarchy).
**Purpose:** Per-CDS family label with a full evidence trail. The label pipeline populates this from `cds_metadata.tsv` raw label columns using the §9 priority: Pfam → InterPro → TIGRFAM → eggNOG → KEGG → COG → PGAP-if-specific. Retrieval evaluation reads this file to compute same-family retrieval@k, atlas hit capacity (E0-E4), and hard-negative construction.

## Columns

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `cds_id` | str | no | Primary key. Foreign key to `cds_metadata.tsv`. |
| `primary_family_label` | str | yes | Canonical family label. Empty string if the CDS has no non-generic evidence at any level of the hierarchy. |
| `primary_family_source` | str | yes | One of `pfam`, `interpro`, `tigrfam`, `eggnog`, `kegg`, `cog`, `pgap`, or empty. |
| `primary_family_confidence` | str | no | One of `high`, `medium`, `low`, `none`. `high` = Pfam / InterPro / TIGRFAM; `medium` = eggNOG / KEGG; `low` = COG / PGAP-if-specific; `none` = empty label. |
| `label_pfam` | str | yes | Pfam-derived candidate label (accession + short name, e.g. `PF00005:ABC_tran`). `\|`-separated if multiple. |
| `label_interpro` | str | yes | InterPro-derived candidate label. |
| `label_tigrfam` | str | yes | TIGRFAM-derived candidate label. |
| `label_eggnog` | str | yes | eggNOG OG-derived candidate label. |
| `label_kegg` | str | yes | KEGG KO-derived candidate label. |
| `label_cog` | str | yes | COG-derived candidate label. |
| `label_pgap` | str | yes | PGAP product-name-derived candidate label (only if `product_is_generic == False`). |
| `all_labels` | str | yes | `\|`-separated union of the non-empty candidate labels across all sources — used for looser same-family matching modes. |
| `pfam_clan` | str | yes | `\|`-separated Pfam clan accessions (e.g. `CL0181`). Enables "same clan, different family" as a natural relaxation of same-family. |
| `is_generic` | bool | no | `True` if all candidate labels collapsed to a generic term after the deny list. `primary_family_label` is empty when `True`. |
| `n_evidence_sources` | int64 | no | Count of non-empty candidate label columns (0–7). |
| `disagreement_flag` | bool | no | `True` if two sources yielded non-generic labels that map to different families under the family-equivalence table (see below). Useful diagnostic — retrieval evaluation may exclude these to avoid ambiguous ground truth. |

## Family-equivalence handling

Pfam accessions, InterPro entries, TIGRFAM IDs, and eggNOG OGs are not directly comparable. For same-family evaluation, define an equivalence rule:

- **Default same-family test:** `primary_family_label` equality (source-aware — a Pfam-labeled query is compared to Pfam-labeled atlas entries).
- **Extended same-family test:** `pfam_clan` equality (Pfam-clan-level match) — reported as a separate column in `retrieval_topk.tsv`.
- **Union same-family test:** any overlap in `all_labels` after normalizing across sources via an external mapping table (`phase0/data/family_equivalence.tsv`, out of scope for this schema doc).

The retrieval evaluator writes which mode was used into the run manifest so head-to-head results are traceable.

## Ordering and completeness

- One row per CDS in `cds_metadata.tsv`.
- Missing CDSs (i.e., CDSs with no label evidence at all) are still present here with `primary_family_label = ""` and `primary_family_confidence = "none"`.
- Row order matches `cds_metadata.tsv` for efficient join.

## Related

- [cds_metadata.md](cds_metadata.md) — source of raw label columns.
- [broad_labels.md](broad_labels.md) — parallel per-CDS labels at the broad-function level.
- Final Phase 0 Plan §9 (hierarchy definition and generic-label deny list).
