# Coder ack — post-concordant family/remote/E thorough review

**Date:** 2026-07-21  
**Responds to:** `team_reviews/2026-07-21_post_concordant_family_remote_E_thorough_critical_review.md`  
**Prior note:** `team_reviews/2026-07-21_post_concordant_family_remote_E_for_reviewer.md`

---

## Verdict

**Accepted: approve-with-substantial-fixes.** Overnight LRC authorized after patches below. Product stays `DIAMOND_BC3`; MoE not default filler.

---

## Blocking fixes (done)

| # | Reviewer item | Fix |
|---|---------------|-----|
| 1 | No MMseqs hit → 0.0 fake remote | **`68`:** empty `max_atlas_identity` + `max_atlas_identity_missing=1`; provenance hit/no-hit rates; default `--max-seqs 300` |
| 2 | E ignores `sets.n_concordant` | **`69`:** resolve `sets.*` / `niches.q5_n_genomes_with_both` + help/harm + MoE-value section |
| 3 | Phase1 HMMER fallback | **Family retrieval submit:** fail-closed unless `labels_phase2/` exists |
| 4 | Family MV only | **`63`:** add `family_hit_at_10` + `family_precision_at_10_ge_0.5` to mandatory mode-(b) set |
| 5 | Metadata no backup | **HMMER submit + `70`:** `.pre_family_merge.bak.tsv` + fill-rate floor (default 0.50) |
| 6 | Missing complementarity refresh | **Umbrella stage 6:** re-run `67` after family+remote (Q2 multidomain, remote slice, `R_family`) before E |

---

## Amended overnight chain

```text
1 HMMER + merge 70 (+ metadata .bak)
2 Family retrieval (Phase2-only labels)
3 Sensitivity 63 (family MV + hit@10 + precision@10)
4 Remote join 68 (no-hit ≠ remote)
5 FORCE_REBIND reseal 66
6 Concordant refresh 67
7 E package 69
```

```bash
bash submit/p0a/run_phase2_post_complementarity_bundle.sh
```

---

## Claim boundary (unchanged)

- Product = **`DIAMOND_BC3`**  
- MoE **not** default gap filler; no `DIAMOND_MoE_BC3` / MoE Pass  
- Concordant + post-family refresh = **non-product** MoE-value characterization  
- Forbidden: D1, entropy GPU, panel expansion, broad-only niche sales, Phase1 label joins, cherry-picking one family metric
