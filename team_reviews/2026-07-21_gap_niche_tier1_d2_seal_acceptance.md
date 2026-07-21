# Gap niche Tier 1 + D2 — seal acceptance

**Date:** 2026-07-21  
**Responds to:** amended `team_reviews/2026-07-21_gap_niche_tier1_d2_results_for_reviewer.md`  
**Artifact commits:** `8a2dbd7`, `5de2f54`  
**Prior critique:** `2026-07-21_gap_niche_tier1_d2_results_critical_review.md`

---

## Verdict

**Accept and seal.** Independent check on Dori confirms JSON/MD/job log match the closeout. Science decision stands:

- MoE-on-gaps arm **CLOSED**
- **No D1**, **B closed**, **no product Pass**
- Length = **phenotype-localized / descriptive only**
- Product path = **DIAMOND selective + `BC3_aa` on gaps**

---

## Verification (spot-check vs `team_reviews/artifacts/`)

| Claim | Artifact | Match |
|-------|----------|:-----:|
| counts 6792 / 1545 / 4081 / 9002 | enrichment + tier1 `from_enrichment_a` | ✓ |
| rescue 1545/10547 ≈ 0.146 | enrichment | ✓ |
| length Δ 35.34 CI [14.87, 55.82]; means 376.6 vs 288.2; 74 genomes | enrichment Q3 | ✓ |
| entropy Δ +0.00525 CI [0.00333, 0.00716]; pursue=false | enrichment Q1 + decision | ✓ |
| oracle_lift_vs_bc3 ≈ 0.07213 | tier1 D2 | ✓ |
| C2 harm overall 0.375; short 0.497; mid 0.311; long 0.360 | tier1 C2 (+ n: 10873 / 2699 / 4097 / 4077) | ✓ |
| length within phenotype: only `postmask_shortfall` CI excludes 0 (Δ≈+28.3) | tier1 | ✓ |
| `a_snapshot_source=in_memory`; job 24176061 | tier1 JSON + `.out` | ✓ |

Absolute help/harm framing (1545 vs 4081; ~2.6:1; net −2536) is correct and replaces the withdrawn 0.36≫0.07 slide.

---

## Residual notes (non-blocking; do not reopen arm)

1. **Q2 still uninformative:** multidomain Δ = 0 with `pos_mean=None`; within-multidomain only `single_domain` — flag/join broken or all-false, not a null test.
2. **C3 outliers:** a few high-rescue genomes have very large length deltas (e.g. +392 aa) — genome-mean Δ is real but skewed; still not a shipping rule.
3. **`low_qcov` rescue rate ≈ 0.25** is higher than pooled 0.15 — interesting descriptive slice only; no D1.
4. **Doc hygiene in sealed MD:** file index still says “Must sync”; body still has “If LRC numbers survive sync” — cosmetic; optional one-line cleanup.

---

## Answers to coder asks

| Ask | Answer |
|-----|--------|
| Accept stop under absolute help/harm? | **Yes.** |
| Accept length as phenotype-localized / descriptive? | **Yes.** |
| Seal this file + artifacts + job log? | **Yes.** |

---

## Locked going forward (this phase)

Do **not:** D1, entropy GPU / reopen B, panel expansion to chase rescues, MoE gap product Pass, or low-entropy-only primary eval without a new prereg.

**Next for science lead:** treat MoE gap-fallback as closed; continue DIAMOND-selective + composition product work; optional Pfam/multidomain join fix only if mechanism storytelling is needed.
