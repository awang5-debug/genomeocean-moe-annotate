# `broad_labels.tsv` schema

**Version:** 0.1 (draft).
**Aligned to:** Final Phase 0 Plan §9 (Broad-function labels) and consumer of `broad_label_rules.yaml`.
**Purpose:** Per-CDS broad-function assignment with rule provenance. Level-2 evaluation (`broad_retrieval@k`, `broad_precision`, `broad_recall`) reads this file exclusively.

## Columns

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `cds_id` | str | no | Primary key. Foreign key to `cds_metadata.tsv`. |
| `broad_label` | str | no | One of the 20 categories from `broad_label_rules.yaml` `vocabulary`. Never empty — CDSs with no evidence fall through to `hypothetical-uncharacterized`; multi-category matches fall through to `mixed-ambiguous`. |
| `broad_label_rule_id` | str | yes | `\|`-separated list of rule IDs from `broad_label_rules.yaml` that fired. Empty when `broad_label` came from the `fallback` clause. |
| `broad_label_confidence` | str | no | One of `high`, `medium`, `low`, `none`. `high` = single rule fired on Pfam/InterPro evidence; `medium` = single rule on eggNOG/KEGG/COG; `low` = product-name-only; `none` = fallback path. |
| `contributing_evidence` | str | yes | `\|`-separated evidence items that matched (e.g. `pfam:PF00005\|interpro:IPR003439`). |
| `alternate_categories` | str | yes | `\|`-separated categories that would have matched under lower-priority rules — useful when auditing near-misses / rule ordering. |
| `evaluation_eligible` | bool | no | `True` iff the CDS is eligible for Level-2 evaluation (i.e., `broad_label` is not `mixed-ambiguous` and not `hypothetical-uncharacterized`, unless the regime explicitly targets the latter). |

## Row-level rules

- Exactly one row per CDS in `cds_metadata.tsv`; row order matches.
- `broad_label` values must be members of the vocabulary in `broad_label_rules.yaml`. Loader validates.
- `mixed-ambiguous` and `hypothetical-uncharacterized` are legal `broad_label` values but flagged `evaluation_eligible = False` by default.

## Regime overrides

Some regimes explicitly target `hypothetical-uncharacterized` (Plan §16 Regime 7 — hypothetical-but-evidenced). In that regime, evaluation uses `family_labels.primary_family_label` for scoring, not `broad_label`. This file's `evaluation_eligible` reflects the *default* Level-2 regime; regime-specific eligibility is applied at metric-computation time and not persisted here.

## Related

- [broad_label_rules.md](broad_label_rules.md) — the rule set that produced this file.
- [cds_metadata.md](cds_metadata.md) — source of raw evidence columns.
- Final Phase 0 Plan §9, §22.
