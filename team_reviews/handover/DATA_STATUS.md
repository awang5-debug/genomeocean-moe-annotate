# Handover data status (Dori vs LRC)

**Updated:** 2026-07-24

## Verdict

**Dori does not hold the full LRC result set.** MoE features (`F*.npy`), Phase2 CDS/labels/DIAMOND, and HMMER outputs are on Lawrencium only. Package from LRC with `submit/p0a/package_leann_handover.sh`, upload tarballs to Google Drive, commit only `github_safe/` leftovers to GitHub.

## On Dori now

| Present | Notes |
|---------|--------|
| `phase0/cds/*.tsv`, `*.faa`, `*.fna` | Metadata + sequences; **no** `cds_vectors.npz` |
| `phase0/features/BC*.npz` | Composition baselines only |
| `phase0/identity/`, `phase0/splits/` | Phase1 |
| `phase0/retrieval/` (partial) | Some geometry + large top-k dumps |
| `phase0/reports/` (partial) | Summaries / talk figures |
| `team_reviews/artifacts/` | Sealed small JSON/MD |

## Missing on Dori (must come from LRC package)

- `phase0/features/F1.npy` … `F9.npy`, `feature_manifest.json` (F6 may be absent — packer copies if present)
- `phase0/cds_phase2/`, `labels_phase2/`, `identity_phase2/`, `diamond_phase2/`, `retrieval_phase2/`
- `phase0/cds/cds_vectors.npz`
- `phase0/data/phase2_panel_genomes.tsv` (canonical panel; not `phase2_panel_manifest.tsv`)
- HMMER `pfam*.domtblout` / family labels from resume job
- Full metrics tables used for hit@10 / F1-style retrieval summaries

## Operator commands

See [`HANDOVER.md`](../../HANDOVER.md) §4.1–4.2 and [`PROJECT_FULL_REPORT.md`](PROJECT_FULL_REPORT.md) §7.

**Before packing:** `DRY_RUN=1 bash submit/p0a/package_leann_handover.sh`  
**Full pack (laptop/Drive):** `INCLUDE_SHARDS=1 INCLUDE_TOPK=1 INCLUDE_GENOMES=1 bash submit/p0a/package_leann_handover.sh`

Archive names are explicit (`00_docs_talks_figures`, `01_cds_sequences_labels_splits`, `02_moe_and_baseline_features`, …).
