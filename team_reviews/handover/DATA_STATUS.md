# Handover data status (GitHub vs Drive pack)

**Updated:** 2026-07-25

## Verdict

**GitHub does not hold the full science tree.** MoE features (`F*.npy`), Phase2 CDS/labels/DIAMOND, and HMMER outputs ship in the Google Drive folder `leann_handover_<stamp>/`.  

Anthony’s LRC scratch (`/global/scratch/users/awang5/...`) is **ephemeral** and will be cleaned — do not treat those absolute paths as the handoff.

## On GitHub (this branch)

| Present | Notes |
|---------|--------|
| `phase0/p0a/`, `lib/`, `schemas/`, `tests/`, `submit/p0a/` | Code |
| `team_reviews/` (docs, HTML, figures, sealed artifacts) | Small / medium docs |
| Talks / posters under `team_reviews/` | PPTX/PDF as tracked |
| Root `README.md`, `HANDOVER.md` | Entry points |

## Must come from Drive pack (after untar → relative paths)

- `phase0/features/F1.npy` … `F9.npy`, `feature_manifest.json`
- `phase0/cds_phase2/`, `labels_phase2/`, `identity_phase2/`, `diamond_phase2/`, `retrieval_phase2/`
- `phase0/cds/` vectors / full panels as packed
- HMMER `pfam*.domtblout` / family labels
- Full metrics tables used for retrieval summaries

## Operator

See root [`HANDOVER.md`](../../HANDOVER.md). Pack with `submit/p0a/package_leann_handover.sh`, upload **entire** stamp folder to Drive, confirm LeAnn can download **before** LRC cleanup.
