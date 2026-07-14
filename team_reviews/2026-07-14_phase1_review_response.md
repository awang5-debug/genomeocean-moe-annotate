# Response to Phase 1 closeout critical review (2026-07-14)

**Date:** 2026-07-14  
**Authors:** build agent (coder) after independent review  
**Review file:** `team_reviews/2026-07-14_phase1_closeout_critical_review.md`  
**Goal of project:** retrieval-based **functional annotator** from frozen GenomeOcean **MoE routing** features, with **BC3_aa** as composition control under `leave_genus` · hard identity.

This document **accepts or objects** each review recommendation, staying tied to Phase 0/1 data and the product goal. It then lists LRC jobs to run.

---

## Overall verdict on the review

The review is largely **correct and useful**. It does **not** overturn the Phase 1 negative (MoE routing loses to BC3_aa on broad / family / multidomain). We **reject** any interpretation that would reopen P0-B genome expansion or re-run pooling as a primary rescue. We **accept** tightening reports and adding **secondary** metrics that match the annotator product without changing the locked win gate.

---

## Point-by-point

### Keep / endorsed (accept)

| Review point | Stance | Why |
|--------------|--------|-----|
| Supported negative; no P0-B | **Accept** | All primary paired endpoints lose; prereg no-go stands. |
| Keep binary hit@10 + paired CI as locked gate | **Accept** | That was the confirmatory rule; changing it post-hoc would be p-hacking. |
| Hard controls + BC3_aa are strong | **Accept** | Leave_genus + cluster_70 + composition control are why the no is trustworthy. |
| Report annotator v2 precision@coverage | **Accept** | Phase 1C was in the prereg; “Produced” without pass/fail is incomplete. |
| Add precision@10 / MRR as **secondary** | **Accept** | Product care about neighborhood density; unlikely to flip BC3 win (review agrees). |
| Best-of-N pooling caveat | **Accept** | Highlighting `F7_tertile` after scanning variants is exploratory; multiplicity note required. |
| “Length-bin–weighted family@10” wording | **Accept (clarify)** | Headline family Δ is **query-paired**, not a length-weighted aggregate. Length bins in diagnostics are **sensitivity strata**. Report should say “family@10 (paired)” and optionally show bins — not “weighted.” |
| F5 remains whole-CDS mean on “localized” F7_* | **Accept (document)** | Half-localized is real. Do **not** re-extract pooled F5 unless we still claim localization as a live product bet (we should not). |
| Prefer A (reframe) or B (composition-weak) over more pooling | **Accept** | Matches goal + evidence. |

### Object / deprioritize

| Review point | Stance | Why |
|--------------|--------|-----|
| nDCG / MAP as important scoreboard adds | **Object (deprioritize)** | Under leave_genus · hard, relevance sets are sparse and class-imbalanced; nDCG needs graded relevance we did not define. Precision@10 + MRR already cover “dense / early hit” without inventing labels. |
| Traditional HMMER-as-annotator head-to-head **for Phase 1 closeout** | **Object as required**; **accept as optional future B** | Phase 1 locked BC3_aa as the composition control for routing fingerprints. Competing with HMMER is a different product claim and needs its own prereg (and composition-weak / tool-failure slices). |
| Random / shuffle control as a must-have for the Jul 13 claim | **Soft accept (optional)** | Absolute family rates (~4% MoE / ~26% BC3) already show BC3 ≫ MoE; shuffle only calibrates “above chance.” Useful context, not required to trust the MoE≪BC3 Δ. |
| Dense embedding / F6–F8 required to validate Phase 1 | **Object** | Explicitly out of Phase 1 lock (leakage). Fair as future **C** with audit + win rule; unfair as a criticism that Phase 1 “misused” routing by not testing hidden states. |
| Task vs representation “weakness” implying we coded wrong | **Object (reframed)** | Fairness: features compared fairly. Science: routing≉function for this endpoint — that is the finding, not an implementation fail. |

### Nuance on “primary metric is coarse”

**Accept the critique, reject the implication.** Binary hit@10 is coarse, **and** it is still the right locked minimum bar. Coarseness does not explain a −8…−21 pp paired loss: BC3 wins the coarse bar *and* (we now measure) should be checked on precision/MRR. If precision also favors BC3, the negative strengthens; if MoE somehow wins precision only, that is an abstain-story lead, **not** a silent reverse of Phase 1.

---

## What we implemented (for LRC)

| Artifact | Role |
|----------|------|
| `phase0/p0a/08_retrieval.py` | Emits `precision_at_k` + `rr_first_hit` (MRR) alongside hit@k |
| `phase0/p0a/27_secondary_retrieval_summary.py` | Paired precision@10 / MRR / hit@10 vs BC3_aa |
| `phase0/p0a/29_shuffle_label_baseline.py` | Shuffled atlas-label chance floor |
| `phase0/p0a/28_annotator_phase1c_report.py` | Precision@coverage vs L2/L3 targets |
| `phase0/p0a/12_annotate_queries.py` | Keeps `vote_broad_label` / `vote_family_label` for sweeps |
| `submit/p0a/run_secondary_metrics_closeout.sh` | One SLURM job for the above |
| `submit/p0a/run_pooling_ablation.sh` | Fix: BEST MoE view = argmax aggregate@10 (not first file on disk) |
| `phase0/p0a/25_pooling_ablation_summary.py` | Best-of-N / exploratory wording |

**Not implemented (intentionally):** P0-B expansion, F6/F8 probe, HMMER-as-annotator bake-off, nDCG, re-pooled F5, team report HTML regen (do after LRC numbers land).

---

## Jobs to run on LRC

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j
git pull   # after push from Dori

# Secondary metrics + shuffle + Phase 1C annotator report
# Set RUN_ANNOTATE=1 if query_moe_v2_F7.tsv is missing/outdated
RUN_ANNOTATE=1 sbatch submit/p0a/run_secondary_metrics_closeout.sh
```

Expected reports:

- `phase0/reports/secondary_retrieval_metrics_broad.md`
- `phase0/reports/secondary_retrieval_metrics_family.md`
- `phase0/reports/shuffle_label_baseline_family.md`
- `phase0/reports/annotator_phase1c_report.md`

Optional (only if re-running pooling narrative):

```bash
sbatch submit/p0a/run_pooling_ablation.sh
```

---

## Proposed scientific next steps (after these jobs)

1. **Close the annotator evidence gap** — attach Phase 1C pass/fail to the closeout (even if NO).
2. **Do not** reopen ranking of MoE vs BC3 on hit@10; treat secondary metrics as diagnostic.
3. **Science lead chooses one primary bet:**
   - **A.** Product reframing (coding / OOD / abstain; labels from composition or traditional tools).
   - **B.** Pre-registered composition-weak regime (e.g. remote homology slice) with MoE vs BC3 (± HMMER).
   - **C.** F6/F8 only with leakage audit + locked win rule.
4. **Still no P0-B** under the routing-annotator claim.

---

## Bottom line

| Claim | Response |
|-------|----------|
| Review quality | High; keep as coder checklist |
| Core science | Unchanged negative |
| Fair objections | nDCG mandatory; Phase 1 incomplete without F6/F8; HMMER required for closeout |
| Fair asks we ship | Annotator metrics, precision@10/MRR secondary, best-of-N honesty, wording fixes |
