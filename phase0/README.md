# Phase 0 — MoE-Upcycled Retrieval-Based Functional Annotation

This directory implements Phase 0 of the retrieval-based annotation prototype.
It is the *reference implementation* of the two plans committed to this
branch:

- `../Final Plan- MoE-Upcycled Retrieval-Based Functional Annotation of DNA Sequences.pdf`
- `../Final_Phase0_MoE_Annotation_Plan.pdf`

## Layout

```
phase0/
├── README.md                     (this file)
├── schemas/                      Data-model contracts (19 markdown docs)
│   ├── README.md                 Index of all schemas
│   ├── cds_metadata.md           Primary CDS metadata table
│   ├── genomes_manifest.md       Selected genomes
│   ├── ... (17 more)             Labels, splits, atlases, features, metrics
│   └── decision_gates.md         SQL-like PASS / PARTIAL / FAIL predicates
├── lib/                          Reusable stdlib-only utilities
│   ├── fasta_io.py               Minimal FASTA reader/writer
│   ├── gff_io.py                 Minimal GFF3 parser
│   ├── codon_utils.py            Codon table, translation, GC / entropy
│   ├── schema_columns.py         Canonical cds_metadata column order (47 cols)
│   └── provenance.py             Provenance JSON helpers
├── p0a/                          P0-A scripts (small-scale technical smoke)
│   ├── 00_build_genomes_manifest.py   Build genomes_manifest.tsv for 20 genomes
│   ├── 01_extract_cds.py              Extract CDSs → metadata + FASTAs (stdlib)
│   ├── 01b_compute_cds_vectors.py     Codon/aa/tetra vectors → npz (numpy)
│   ├── 04_identity_clusters.py        MMseqs2 easy-cluster at 90/70/50% identity
│   └── audit_tools.sh                 Portable annotation-tool audit
├── tests/
│   └── test_schema_columns.py    Guardrail: code column order = schema doc
├── data/
│   └── genomes_manifest.tsv      Curated P0-A 20-genome manifest (committed)
├── genomes/                      Raw FASTA + GFF3 (gitignored, ~115 MB)
│   ├── fasta/*.fna
│   └── gff3/*.gff
└── cds/                          Extractor outputs (gitignored, regenerable)
    ├── cds_metadata.tsv
    ├── cds_sequences.fna
    ├── protein_sequences.faa
    ├── cds_vectors.npz
    └── cds_metadata.provenance.json
```

## Phase-stage summary (from Plan §1-§4)

- **P0-A** — Technical smoke on 20 model genomes (Junho's set). No scientific
  claims; validates the pipeline end-to-end and enforces the schema contract.
- **P0-B** — Core scientific benchmark on 40 taxonomically-balanced genomes.
  Applies the identity controls, splits, atlases, and decision gates.
- **P0-C** — Robustness sweep on 80–120 genomes. Optional depending on P0-B.

## Running P0-A

Requires Python 3.9+ (Dori login has `/usr/bin/python3.11`). Numpy is only
required for the vector computer.

```bash
cd genomeocean-moe-j
export PY=/usr/bin/python3.11   # or `module load python/3.11.0-2iadih5`

# 1. Build the 20-genome manifest from FASTA + GFF pragmas
$PY phase0/p0a/00_build_genomes_manifest.py \
    --fasta_dir phase0/genomes/fasta \
    --gff_dir   phase0/genomes/gff3  \
    --output    phase0/data/genomes_manifest.tsv

# 2. Extract CDSs → metadata + protein/nt FASTAs
$PY phase0/p0a/01_extract_cds.py \
    --manifest   phase0/data/genomes_manifest.tsv \
    --fasta_dir  phase0/genomes/fasta \
    --gff_dir    phase0/genomes/gff3 \
    --output_dir phase0/cds

# 3. Compute aligned vector features (needs numpy, run on compute node)
$PY phase0/p0a/01b_compute_cds_vectors.py \
    --input_dir phase0/cds

# 4. Identity clustering with MMseqs2 (uses ~/bin/mmseqs; ~2.5 min on 68k proteins)
$PY phase0/p0a/04_identity_clusters.py \
    --metadata    phase0/cds/cds_metadata.tsv \
    --protein_faa phase0/cds/protein_sequences.faa \
    --output_dir  phase0/identity \
    --threads 8

# 5. Sanity: schema doc ↔ code column order guardrail
$PY phase0/tests/test_schema_columns.py

# 6. Tool audit (portable; run on Dori and LRC separately)
bash phase0/p0a/audit_tools.sh                    # human-readable
bash phase0/p0a/audit_tools.sh --json > phase0/data/tools_audit_dori.json
```

Typical smoke output (20 genomes, ~4600 CDSs/genome average):

```
wrote 70120 CDS rows (68635 eligible) to phase0/cds/cds_metadata.tsv
```

## Eligibility criteria (§7)

The extractor emits **every** CDS but marks each with an `eligible` flag.
Downstream evaluation uses `eligible == True` unless a stress-test regime
(§16 Regime T4 low-complexity, etc.) opts in.

Defaults (all configurable on the CLI):

| Flag | Excludes row from `eligible=True` if... |
|------|------------------------------------------|
| `pseudogene_flag` | Gene annotated as pseudogene |
| `partial_flag`    | Gene has `partial=true` or `nt_length % 3 != 0` |
| `internal_stop_flag` | Translation has a `*` before the terminal stop |
| `nonstandard_code_flag` | `transl_table != 11` |
| — | `aa_length < 33` (`--min_aa_length`) |
| — | `ambiguous_frac > 0.01` (`--max_ambig_frac`) |
| `low_complexity_flag` | *(flag only — not used in default `eligible`)* |

## What's not yet implemented (open work)

- `02_traditional_labels.py` — run DIAMOND/HMMER/eggNOG-mapper to populate
  raw label columns (`pfam_ids`, `interpro_ids`, `eggnog_og`, …). Depends on
  HMMER install + eggNOG container access — see `phase0/data/tools_audit.md`.
- `03_family_and_broad_labels.py` — apply the §9 hierarchy and
  `broad_label_rules.yaml` to fill `primary_family_label` / `broad_label`.
- `05_splits.py` — three splits (`random`, `leave_genome`, `leave_genus`).
- `06_atlas_build.py` — assemble A1..A4 atlases from split rows + labels.
- `07_features_moe.py` — F1..F10 MoE feature extraction (GPU, NeMo container).
- `08_retrieval.py`, `09_baselines.py`, `10_metrics.py`, `11_decision_gates.py`.

See `schemas/README.md` for the full plan-to-file mapping.

## Provenance discipline

Every output file has a sibling `*.provenance.json` recording:
- generation timestamp (UTC)
- git commit of the code
- input file paths and SHA-256s
- CLI arguments used

This is how §22 (reproducibility) is enforced without a separate wrapper.
