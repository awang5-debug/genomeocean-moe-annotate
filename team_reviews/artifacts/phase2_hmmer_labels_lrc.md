# Phase2 HMMER family labels — LRC closeout snippet

**Status:** ok (supporting labels only — does **not** reopen Workstream B or MoE Pass)  
**Date:** 2026-07-25  
**Code commit (labels write):** `6c38a377e8ba38eb5f1ffb0090e4520e91ba80cb`

## Provenance (canonical on LRC)

| Item | Path / ID |
|------|-----------|
| HMMER resume job | `24229657` — exit code **0**, wall **~35.5 h** (`sacct` End `2026-07-25T12:30:36`) |
| Merged domtbl | `phase0/.scratch/hmmer_phase2_resume/pfam.merged.domtblout` (~401 MB) |
| Family labels | `phase0/labels_phase2/family_labels_hmmer.tsv` |
| Domain architecture | `phase0/labels_phase2/domain_architecture.tsv` |
| Label provenance JSON | `phase0/labels_phase2/domain_architecture.provenance.json` (and related) |
| Metadata merge log | `70_merge_phase2_family_into_metadata.py` → `cds_phase2/cds_metadata.tsv` |
| Pre-merge backup | `phase0/cds_phase2/cds_metadata.tsv.pre_family_merge.bak.tsv` |

## Headline counts (from LRC run)

| Metric | Value |
|--------|------:|
| Rows in family labels TSV | 562550 |
| Multidomain architecture rows | 210086 |
| n_family / n_pfam_ids after metadata merge | 461720 |
| Eligible fill_rate | 0.821 |
| Merge status | ok |

## Claim boundary

Phase2 Pfam/HMMER labels unblocking **supporting** family retrieval / Q2 multidomain hygiene. **Not** a product Pass. **Not** authorization of MoE as default gap filler.
