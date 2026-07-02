# Phase 0 data model — standardized files

**Purpose:** Every Phase 0 pipeline stage reads and writes files that conform to schemas in this directory. This freezes the on-disk data model so downstream code (baselines, retrieval, metrics, calibration, reporting) never has to guess column names, dtypes, or file layouts.

**Plan alignment:** Final Plan §16.1 (Required files) and Final Phase 0 Plan §8 / §9 / §10 / §13 / §22 / §25.

## File index

| File | Schema doc | Purpose | Written by | Read by |
|------|-----------|---------|------------|---------|
| `genomes_manifest.tsv` | [genomes_manifest.md](genomes_manifest.md) | Selected genomes with taxonomy, GC, accession, download provenance | genome selection | CDS extraction, atlas builder, taxonomy-balanced sampling |
| `cds_metadata.tsv` | [cds_metadata.md](cds_metadata.md) | Per-CDS metadata (identity, coords, seq stats, eligibility flags, taxonomy, labels, splits, cluster IDs) | CDS extraction + label pipeline + split pipeline | Everything downstream |
| `cds_sequences.fna` | (plain FASTA, header = `cds_id`) | Strand-corrected nucleotide sequences | CDS extraction | Feature extraction, identity clustering, DIAMOND/MMseqs2, HMMER (after translation) |
| `protein_sequences.faa` | (plain FASTA, header = `cds_id`) | Translated protein sequences | CDS extraction | Identity clustering, DIAMOND blastp, HMMER, InterProScan, eggNOG-mapper |
| `cds_vectors.npz` | (sidecar of `cds_metadata.tsv`) | Aligned composition vectors: codon_usage (N×64), aa_composition (N×20), tetranucleotide (N×256) | CDS extraction | Composition baselines (BC1-BC4) |
| `broad_label_rules.yaml` | [broad_label_rules.md](broad_label_rules.md) | Deterministic rules mapping raw annotations → 20 broad-function categories | Human-authored | Label pipeline (produces `broad_labels.tsv`) |
| `family_labels.tsv` | [family_labels.md](family_labels.md) | Per-CDS primary family label + full evidence trail (Pfam/InterPro/TIGRFAM/eggNOG/KEGG/COG/PGAP) | Label pipeline | Retrieval evaluation, atlas eligibility (E0-E4), hard-negative construction |
| `broad_labels.tsv` | [broad_labels.md](broad_labels.md) | Per-CDS broad-function label with rule provenance | Label pipeline | Level-2 evaluation |
| `domain_architecture.tsv` | [domain_architecture.md](domain_architecture.md) | Per-CDS ordered domain architecture from Pfam/InterPro | Label pipeline | Level-4 (multi-domain) evaluation |
| `identity_clusters_{90,70,50}.tsv` | [identity_clusters.md](identity_clusters.md) | MMseqs2 easy-cluster output at 90 / 70 / 50 % aa identity | Identity clustering | Atlas identity-removal (easy/medium/hard/very-hard) |
| `splits_{random,leave_genome,leave_genus}.tsv` | [splits.md](splits.md) | Split assignments per split policy | Split pipeline | Atlas construction, calibration, query/test |
| `atlas_manifest.tsv` | [atlas_manifest.md](atlas_manifest.md) | The 4 atlas versions A1-A4 (balanced / family-capped / taxonomy-balanced / composition-balanced) with build parameters + hit-capacity summary | Atlas builder | Retrieval |
| `feature_manifest.json` + per-view `.npy` | [feature_manifest.md](feature_manifest.md) | F1-F10 feature arrays (aligned to `cds_metadata.tsv` row order) with extraction provenance | Feature extraction | Retrieval, leakage tests, calibration |
| `retrieval_topk.tsv` | [retrieval_topk.md](retrieval_topk.md) | One row per query-neighbor pair, with everything §13 mandates (distance, atlas version, identity setting, label match, GC diff, length diff, etc.) | Retrieval | Metrics, head-to-head, calibration, error analysis |
| `traditional_tool_results.tsv` | [traditional_tool_results.md](traditional_tool_results.md) | Normalized outputs from DIAMOND / MMseqs2 / HMMER-Pfam / InterProScan / eggNOG-mapper in a single long table | Traditional tool runners | Head-to-head comparison, complementarity |
| `hard_negatives.tsv` | [hard_negatives.md](hard_negatives.md) | Per-query hard-negative CDS IDs by matching criterion (§17) with resulting AUROC/AUPRC and margins | Hard-negative pipeline | Retrieval evaluation, calibration confidence rules |
| `leakage_report.json` + supporting tables | [leakage_report.md](leakage_report.md) | Per-feature-view leakage stats (GC/GC3/genus/phylum prediction, same-genus wrong-family rate, drop after excluding same genus) | Leakage pipeline | Feature-view selection, calibration leakage-risk gate |
| `head_to_head_comparison.tsv` | [head_to_head_comparison.md](head_to_head_comparison.md) | 8-cell head-to-head matrix per (query, feature view, atlas version, identity setting), plus MoE added-value and unsafe-disagreement rates | Head-to-head pipeline | Final decision |
| `calibration.json` + reliability tables | [calibration.md](calibration.md) | Level-2 and Level-3 thresholds, per-feature-view weights, expected calibration error, reliability plots, abstention reason-code counts | Calibration pipeline | Final scoring / abstention |
| `metrics_dashboard.tsv` | [metrics_dashboard.md](metrics_dashboard.md) | Every metric that goes into the decision memo, in long format: `(metric_name, method, feature_view, distance_metric, tool, baseline_name, atlas_id, identity_setting, split_policy, eligibility_class, regime, output_level, stratifier, matching_criterion, value, ci_low, ci_high, n_sample)` | Metrics pipeline | Final report, decision memo, decision gates |
| `phase0_gates.tsv` | [decision_gates.md](decision_gates.md) | Pass/partial/fail predicates over `metrics_dashboard.tsv`; one row per gate with observed value, CI, threshold, and evidence row IDs | Metrics aggregator | Decision memo |
| `phase0_decision_memo.md` | (free-form markdown) | Pass/partial/fail decision citing `phase0_gates.tsv` row-by-row | Human, at end of P0 | — |

## Ordering conventions

- **Primary key:** `cds_id` (defined in [cds_metadata.md](cds_metadata.md)) is the join key across every CDS-level file.
- **Row order:** `cds_metadata.tsv` defines the canonical CDS row order. All aligned sidecars (`cds_vectors.npz`, feature `.npy` arrays) must match that order.
- **Multi-value fields:** encoded as `|`-separated strings in TSV columns.
- **Nullable string fields:** empty string `""`, not `NA` or `null`.
- **Booleans:** written as literal `True` / `False` (Python default), read back by explicit dtype cast.
- **Timestamps:** ISO-8601 UTC.

## Change control

- **Draft phase (now → end of P0-A):** schemas may be revised freely.
- **Freeze point:** at the end of P0-A go/no-go, all schemas are frozen for the duration of P0-B and P0-C.
- **After freeze:** columns can be added (with a `# Added in vX.Y` note) but never removed or retyped. Any change requires a version bump in the `Version:` line of the affected schema doc and a fresh `_provenance.json` sidecar entry.

## Non-goals of this data model

- **Not a database schema.** Everything is flat files. If we ever want SQL, we import these into a temporary DuckDB session; we do not run a live database.
- **Not immutable.** Files can be regenerated; row order and column definitions must not silently change.
- **Not a general-purpose annotation format.** These schemas exist to support Phase 0 evaluation. Any prototype built after Phase 0 defines its own IO format for end users.
