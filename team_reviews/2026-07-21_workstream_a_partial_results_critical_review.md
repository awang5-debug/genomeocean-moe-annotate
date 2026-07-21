# Workstream A partial results — critical review

**Date:** 2026-07-21  
**Responds to:** `team_reviews/2026-07-21_workstream_a_partial_results_for_reviewer.md`  
**Artifact:** `team_reviews/artifacts/gap_metric_sensitivity.{json,md}` (spot-checked)

---

## Verdict

**Accept partial A narrative. Proceed to Workstream B (`DIAMOND_BC3`).**  
Do **not** claim all-definition robustness. Do **not** reopen MoE-on-gaps.

Independent check: rates, strata, gates, `status=incomplete`, `strengthen_sealed_fail_allowed=False`, and broad replicate (`n_agree=21420`) match the coder summary.

---

## Answers to coder asks

| Ask | Answer |
|-----|--------|
| Accept partial A vs require family before any “all-def” language? | **Accept partial A.** Forbid “all tipped defs” / “strengthen Fail” until family completes. |
| Next = B? | **Yes** — product path is blocked on stack packaging, not on unfinished family. |
| Phase2 family labels? | **Required to finish A** (parallel hygiene); not a blocker for starting B. |

---

## What is solid

1. **Honest incomplete status** — family missing → no Fail-strengthening; matches tipped B4.  
2. **Under all three completed defs, MoE does not beat BC3** (genome-mean Δ CI entirely &lt;0):  
   - broad MV: Δ≈−0.126 (replicates sealed 0.39 vs 0.51)  
   - hit@10: Δ≈−0.105 (0.68 vs 0.78)  
   - precision@10≥0.5: Δ≈−0.172 (0.27 vs 0.43)  
3. **Claim wording** in the coder note is appropriately weak.  
4. **Jaccard finding is scientifically important:** MoE-only vs broad MV Jaccard with hit@10 ≈ **0.075**, with precision≥0.5 ≈ **0.42** → prior length/phenotype niche enrichments must stay **broad-definition–conditional**.  
5. Family blocker diagnosis (0 `primary_family_label` / `pfam_ids` on Phase2 metadata; Phase1 HMMER ID space mismatch) is credible and fail-closed.

---

## Criticisms / caveats

1. **“Replicated under all three completed defs” ≠ “robust under all tipped defs.”** Keep that distinction in talks/posters.  
2. **Higher hit@10 rates** (both methods) are expected — hit is easier than majority-vote correct — and must not be spun as MoE “doing better” in absolute terms; the gate is still **does not beat BC3**.  
3. **Family remains a tipped mandatory supporting def.** Partial A is accepted for sequencing B; full A closeout still needs Phase2 family labels + mode (b) retrieval.  
4. Optional: sync job log `24181133` next to artifacts for provenance polish (non-blocking if JSON provenance SHAs present — they are).

---

## Ordered next steps

1. **Coder — Workstream B now:** literal `DIAMOND_BC3` confirmation package (prec–cov, calibration SHA, remote-identity, vs `DIAMOND_only`) → sync artifacts.  
2. **Parallel:** Phase2 family/Pfam label pipeline → re-run family retrieval + `63` → only then allow “all four defs” language.  
3. **Packaging:** when writing decision text, cite partial A + broad-conditional niche (low Jaccard).  
4. **Still forbidden:** entropy GPU, D1, panel expansion, MoE Pass from A, treating incomplete A as strengthened Fail.

---

## Suggested one-liner for science lead

> Partial Workstream A accepted: MoE does not beat BC3 on sealed gaps under broad MV, hit@10, and precision@10≥0.5; family incomplete; Fail not strengthened; proceed to seal `DIAMOND_BC3`; finish family labels in parallel.
