# `broad_label_rules.yaml` schema

**Version:** 0.1 (draft).
**Aligned to:** Final Phase 0 Plan §9 (Broad-function labels) and Final Plan §5.4.
**Purpose:** Deterministic rule set that maps raw annotation evidence (Pfam IDs, InterPro IDs, eggNOG OG, COG ID, KEGG KO, product name) to one of 20 broad-function categories. Produced by hand from the plan's controlled vocabulary. Consumed by the label pipeline to write `broad_labels.tsv`. Must be reproducible: the same input always yields the same broad label.

## Top-level YAML structure

```yaml
schema_version: "0.1"
generated_utc: "…"                # ISO-8601 UTC
authors: ["…"]

vocabulary:                        # the 20 categories from §9, in canonical order
  - transporter-like
  - ribosomal-protein-like
  - translation-related
  - transcription-related
  - dna-replication-repair-recombination-related
  - rna-metabolism-related
  - protein-folding-chaperone-like
  - central-metabolism-enzyme-like
  - energy-metabolism-related
  - membrane-protein-like
  - cell-envelope-related
  - signal-transduction-like
  - secretion-system-related
  - defense-system-associated
  - phage-mobile-element-related
  - biosynthetic-gene-cluster-associated
  - cofactor-vitamin-metabolite-biosynthesis-related
  - stress-response-related
  - hypothetical-uncharacterized
  - mixed-ambiguous

generic_products:                   # product-name deny list; §9 forbids these as family truth
  - "hypothetical protein"
  - "uncharacterized protein"
  - "conserved protein"
  - "membrane protein"
  - "transporter"                   # generic — matched only if no more specific transporter Pfam
  - "ATP-binding protein"
  - "transcriptional regulator"
  - "oxidoreductase"
  - "enzyme"
  - "DUF*"                          # glob — DUF-only labels are generic unless tested separately
  # …extended list committed with the rules

resolution_order:                   # which evidence source is checked first
  - pfam
  - interpro
  - tigrfam
  - eggnog_og
  - kegg_ko
  - cog_id
  - product_name_specific           # only if product_is_generic == False

rules:                              # ordered list; first match wins per (evidence type, CDS) pair
  - id: R001                        # stable rule ID for provenance
    category: ribosomal-protein-like
    evidence:
      pfam_any:
        - PF00189   # Ribosomal_S3_C
        - PF00297   # Ribosomal_L3
        - PF00318   # Ribosomal_S2
        # …
    priority: 100                   # higher = earlier when multiple rules could apply
    notes: "Ribosomal protein Pfam families."

  - id: R002
    category: transporter-like
    evidence:
      pfam_any:
        - PF00083   # Sugar_tr (MFS)
        - PF00005   # ABC_tran
        - PF00664   # ABC_membrane
        # …
    priority: 90

  - id: R003
    category: transcription-related
    evidence:
      interpro_any:
        - IPR000524  # Trns_reg_HTH_TetR
        - IPR001416  # Sigma_54
        # …
      pfam_any:
        - PF00196   # GerE (LuxR)
        - PF00126   # HTH_1
        # …
    priority: 85

  # …one rule per (category, evidence-source) combination

fallback:
  category: mixed-ambiguous          # if none of the rules match but some evidence exists
  hypothetical_category: hypothetical-uncharacterized  # if all evidence sources are empty or generic
```

## Rule semantics

- **Evidence keys accepted per rule:**
  `pfam_any`, `pfam_all`, `interpro_any`, `interpro_all`, `tigrfam_any`, `eggnog_og_any`, `kegg_ko_any`, `cog_any`, `product_regex`.
  `_any` = at least one member of the list must match; `_all` = all must match.
- **Rule application:** iterate `rules` in `priority` desc, then `id` asc. For each CDS, the first rule whose `evidence` matches sets `broad_label = rule.category`. Record `broad_label_rule_id` for provenance.
- **Ties:** rules with the same priority are only allowed if they map to the same category; otherwise the loader fails with a clear error at load time.
- **Multi-domain proteins:** if two rules with distinct categories match a single CDS via `pfam_any`, `broad_label = mixed-ambiguous`, and both rule IDs are recorded in `broad_label_rule_id`.
- **Generic products:** `product_name` is used only if `product_is_generic == False` (see `cds_metadata.md`).

## Consumer contract

The label pipeline consumes this YAML by:
1. Loading and validating shape (schema version match, vocabulary complete, priorities well-defined, no unknown evidence keys).
2. Iterating CDSs in `cds_metadata.tsv`.
3. For each CDS, resolving `broad_label` per the rules above.
4. Writing `broad_labels.tsv` with `(cds_id, broad_label, broad_label_rule_id, broad_label_confidence)` — see [broad_labels.md](broad_labels.md).

## Provenance

A `broad_label_rules.provenance.json` sidecar records:
- `rules_yaml_sha256`, `code_commit`, `evaluation_utc`
- counts per category applied to the current `cds_metadata.tsv`
- rules that fired zero times (candidates for removal or evidence-list widening)
- CDSs assigned to `mixed-ambiguous` and to `hypothetical-uncharacterized`

## Change control

Rules can be added freely. Removing a rule requires re-running the label pipeline and re-freezing splits (because family label distributions may shift). The `schema_version` bumps whenever the vocabulary changes; adding rules for existing categories does not bump it.
