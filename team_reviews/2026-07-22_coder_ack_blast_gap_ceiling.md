# Coder ack — Workstream C BLAST gap ceiling tipped + implemented

**Date:** 2026-07-22  
**Tip:** `team_reviews/2026-07-22_blast_vs_moe_on_diamond_gaps_tip.md`  
**Code:** `phase0/p0a/71_blast_gap_ceiling.py`, `72_compare_blast_moe_on_gaps.py`, `submit/p0a/run_blast_gap_ceiling.sh`

---

## Ack

| Point | Coder |
|-------|-------|
| Tip Workstream C (BLAST + DIAMOND-ultra on gaps) | **Done** — status tipped |
| Primary = `no_raw_alignment`; do not treat postmask_shortfall as speed failure | **Locked** |
| Same postmask/MV as `57` | **Done** |
| Do not block overnight A/E | **Locked** |
| No MoE Pass / `DIAMOND_MoE_BC3` | **Locked** in provenance + compare package |

---

## LRC (after overnight finishes; confirm `blastp`)

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j
git pull origin retrieval-based-pipeline-awang
which blastp makeblastdb diamond
sbatch submit/p0a/run_blast_gap_ceiling.sh
```

Primary cohort only by default (`COHORT=primary`). Full gaps: `COHORT=all_gaps sbatch --export=ALL submit/p0a/run_blast_gap_ceiling.sh`.
