# Tip — overnight post-concordant family / remote / E LRC bundle

**Date:** 2026-07-22  
**Status:** **TIPPED for overnight LRC**  
**Commit:** `3e39015`  
**Acceptance:** `team_reviews/2026-07-21_overnight_readiness_patch_acceptance.md`  
**Parent review:** `team_reviews/2026-07-21_post_concordant_family_remote_E_thorough_critical_review.md`  
**Coder ack:** `team_reviews/2026-07-21_coder_ack_post_concordant_family_remote_E_review.md`

---

## Tip line (science lead)

```text
Tip: AW  Date: 2026-07-22
Authorize: overnight post-concordant LRC bundle (family / remote / E)
Commit: 3e39015 (six blocking fixes accepted)
MUST: REMOTE_MIN_HIT_RATE=0.90 before submit (packaging honesty)
Chain: HMMER → family retrieval → 63 → remote → reseal → concordant refresh → E
Product: DIAMOND_BC3 unchanged; MoE not default gap filler
Goal: finish A multi-metric Fail + re-ask MoE-value (Q2/remote/R_family)
FORBID: MoE Pass, DIAMOND_MoE_BC3, D1, entropy GPU, panel expansion,
        broad-only niche sales, Phase1 label joins, cherry-pick family metric
```

---

## Launch (LRC)

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j
git pull origin retrieval-based-pipeline-awang

export REMOTE_MIN_HIT_RATE=0.90
# optional: DRY_RUN=1 bash submit/p0a/run_phase2_post_complementarity_bundle.sh
bash submit/p0a/run_phase2_post_complementarity_bundle.sh
```

If remote `hit_rate` &lt; 0.90 → `incomplete_remote` → `external_packaging_complete=false`.

---

## Success criteria (post-LRC, non-Pass for MoE)

- Family fill-rate ≥ 0.50; Phase2-only labels used  
- `63` complete with family MV + hit@10 + precision@10; strengthen Fail only if none beat BC3  
- Remote join hit_rate ≥ 0.90; no-hit ≠ remote  
- Concordant refresh with Q2/remote/`R_family`; E package shows real `n_concordant`  
- Product still `DIAMOND_BC3`; MoE not in default stack  
