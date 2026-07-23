# For reviewer — Workstream C: BLAST ceiling on DIAMOND gaps vs MoE

**Date:** 2026-07-22  
**Branch:** `retrieval-based-pipeline-awang`  
**Commit:** `249c4f5`  
**Tip:** `team_reviews/2026-07-22_blast_vs_moe_on_diamond_gaps_tip.md`  
**Coder ack:** `team_reviews/2026-07-22_coder_ack_blast_gap_ceiling.md`  
**Audience:** science reviewer / project lead  

Please review the **methods and claim boundary** for this arm **before LRC**. It does **not** block the overnight family/remote/E chain. Numbers that are already sealed stay locked; BLAST/ultra results are **pending LRC**.

---

## Ask of reviewer

| # | Question | Suggested answer space |
|---|----------|------------------------|
| 1 | Accept hypothesis: some DIAMOND gaps may be under-search (sensitivity-for-speed), so MoE “rescues” there may not be non-homology biology? | Yes / narrow |
| 2 | Accept primary cohort = `gap_phenotype=no_raw_alignment` (~3.5k), with all-gap strata only as secondary? | Yes / require full 21k primary |
| 3 | Accept required control = DIAMOND `--ultra-sensitive` on the same IDs (isolates BLAST vs more-DIAMOND)? | Yes / drop ultra |
| 4 | Accept same postmask / MV@k=10 / bitscore+qcov gates as Phase2 DIAMOND (`57`) — no softer BLAST voting? | Yes / amend gates |
| 5 | Authorize LRC submit after overnight A/E finishes (`which blastp` first)? | Tip / wait / amend |

**Not asking:** MoE as default gap filler, `DIAMOND_MoE_BC3`, MoE Pass, D1, entropy GPU, panel expansion, or treating `postmask_shortfall` as a DIAMOND-speed failure.

---

## Locked science (do not reopen)

| Claim | Status |
|-------|--------|
| Product stack **`DIAMOND_BC3`** confirmation Pass | **Sealed** (B) |
| MoE as **default gap filler** | **Closed** |
| Concordant complementarity | **Powered negative** (non-product) |
| Overnight A/remote/E | **In flight / separate** — do not cancel for C |

**Phase2 DIAMOND already uses `--sensitive`.** This arm is BLAST vs DIAMOND-sensitive (+ ultra control), not vs default-fast DIAMOND.

---

## Motivation (one paragraph)

DIAMOND may abstain partly because it trades sensitivity for speed. If BLAST (or DIAMOND-ultra) recovers correct labels on genes where Phase2 DIAMOND had **no raw hit**, then MoE wins on those genes are evidence of an **under-powered sequence-search reference**, not of MoE complementarity beyond homology search. Most confirmation gaps are **`postmask_shortfall`** (~15.5k) — DIAMOND had hits; mask left &lt;topk — so the speed hypothesis is tested primarily on **`no_raw_alignment`** (~3.5k).

---

## Locked experiment

```text
Primary:   confirmation gaps with phenotype = no_raw_alignment
Secondary: all confirmation gaps, stratified by phenotype
Arms:      BLAST_gap | DIAMOND_ultra_gap | sealed MoE_gap | sealed BC3_gap
Rules:     same atlas, leave_genus/hard postmask, MV@k=10, bitscore≥50, qcov≥0.5
Metrics:   broad_mv_k10 primary; hit@10 + precision@10 supporting
```

| Arm | Role |
|-----|------|
| `BLAST_gap` | NCBI `blastp` sensitivity ceiling |
| `DIAMOND_ultra_gap` | Mode control (“need BLAST” vs “need more DIAMOND”) |
| `MoE_gap` / `BC3_gap` | Sealed gap comparators |

### Decision table (claim boundary)

| Outcome | Interpretation | Product |
|---------|----------------|---------|
| BLAST recovers + correct on `no_raw_alignment`; MoE≪BLAST | Under-searched gaps | Traditional fill candidate (BLAST/ultra); MoE still not default filler |
| BLAST recovers hits but labels wrong / abstains | Search→label path issue | Not a MoE win |
| BLAST ≈ DIAMOND empty on `no_raw_alignment` | Not a speed artifact | Hard cases; MoE complementarity still **non-product** research |
| MoE-only correct where BLAST also empty | Candidate non-homology signal | Still **non-Pass** |

---

## Code / ops

| Item | Path |
|------|------|
| Search | `phase0/p0a/71_blast_gap_ceiling.py` |
| Compare + report | `phase0/p0a/72_compare_blast_moe_on_gaps.py` |
| Submit | `submit/p0a/run_blast_gap_ceiling.sh` |
| Tests | `phase0/tests/test_blast_gap_ceiling.py` (6 passed) |

**LRC (after overnight; confirm BLAST+):**
```bash
which blastp makeblastdb diamond
sbatch submit/p0a/run_blast_gap_ceiling.sh
# optional full-gap secondary:
# COHORT=all_gaps sbatch --export=ALL submit/p0a/run_blast_gap_ceiling.sh
```

Artifacts (pending): `phase0/reports/blast_gap_ceiling.{md,json}` and `team_reviews/artifacts/blast_gap_ceiling.*`.

---

## Verdict we are proposing

1. **Authorize Workstream C** as tipped non-product science after overnight A/E.  
2. **Primary claim space** = BLAST/ultra vs MoE/BC3 on `no_raw_alignment` only.  
3. **Product unchanged:** `DIAMOND_BC3`; MoE not default gap filler.  
4. **Re-read MoE complementarity** only after the BLAST stratum is known.

---

## Forbidden (unchanged)

MoE Pass · `DIAMOND_MoE_BC3` · D1 · entropy GPU · panel expansion · softer BLAST voting · “BLAST proves MoE useless” without BC3 on the same IDs · treating `postmask_shortfall` as DIAMOND-speed failure
