# Phase 1 Closeout — Critical Review

**Date:** 2026-07-14  
**Reviewer:** Independent read-only scientific review (Cursor Ask → file for coder)  
**Scope:** Phase 0 + Phase 1 closeout on the 20-genome panel; team report tip `b7d89e2`  
**Branch:** `retrieval-based-pipeline-awang`  
**LRC path:** `/global/scratch/users/awang5/genomeocean-moe-j`  
**Related prior reviews:** `team_reviews/2026-07-09_phase0_closeout_critical_review.md`, `team_reviews/2026-07-09_moe_phase0_scientific_review.md`

**Evidence sources:**

| Artifact | Role |
|----------|------|
| `phase0/reports/team_status_report.md` / `.html` / `.pptx` | Phase 1 closeout narrative (2026-07-13) |
| `phase0/reports/figures/fig3`–`fig9` | MoE vs BC3, pooling, family/multidomain |
| `phase0/reports/phase1_preregistration.md` | Locked Phase 1 hypotheses / win rules |
| `phase0/p0a/08_retrieval.py` | Binary hit@10, first_hit_rank |
| `phase0/p0a/12_annotate_queries.py` | Majority vote, purity, abstain |
| Feature glossary / PRIMARY_VIEW F7 | Routing fingerprint construction |

---

## Executive summary

Phase 1 asked whether MoE routing could beat **BC3_aa** after (i) localization-aware pooling, (ii) HMMER Pfam family labels, and (iii) multidomain Pfam-component recovery. On every primary paired endpoint, MoE still loses.

| Endpoint | Setting | MoE vs BC3_aa (paired) |
|----------|---------|------------------------|
| Broad (best pooling = `F7_tertile`) | leave_genus · hard | **−8.41 pp** |
| Family (HMMER Pfam) | leave_genus · hard | **−21.37 pp** (95% CI [−22.25, −20.47]) |
| Multidomain (full Pfam-component hit@10) | leave_genus · hard | **−20.37 pp** (95% CI [−21.88, −18.88]) |

**Verdict:** Supported **negative result** for frozen GenomeOcean MoE as a replacement for composition on functional retrieval under preregistered controls. **Do not expand to P0-B.** Next work should change the scientific bet or honestly reframe the product—not more pooling on the same labels.

This review is for the **coder**: what to keep, what to tighten in reports/code, and what metrics or controls to add if/when follow-up work is funded.

---

## What’s good

1. **Clear scientific question and honest answer.** MoE routing does not beat BC3_aa after pooling, family, and multidomain. **No-go on scaling** matches the prereg.
2. **Strong hard controls for leakage:** `leave_genus` + `hard` (cluster_70) + paired CIs. That is why the negative is trustworthy.
3. **Product vs control discipline:** BC3_aa is treated as control, not the MoE product story.
4. **Pipeline completeness:** extract → merge → eval → annotator → HMMER labels → diagnostics. Failures look scientific, not “job never ran.”
5. **Phase 1 tested the right residual hypotheses** (aggregation, finer labels, multi-domain) and falsified them cleanly.
6. **Multidomain already uses a recall-style metric** (`component_recall@10`) — good step beyond binary hit.

---

## Weaknesses

| Area | Problem |
|------|---------|
| **Task vs representation** | Routing fingerprints are a weak match for composition-correlated function/Pfam. Pooling can’t fix that (~1 pp vs mean F7). |
| **Labels** | Rule-based broad buckets favor composition; exact Pfam under leave_genus is extremely hard (absolute rates ~4% MoE / ~26% BC3 on family). |
| **Primary metric** | Binary hit@10 ignores neighborhood density (10/10 vs 1/10 both score 1). |
| **Best-of-N pooling in report** | Exec highlights `F7_tertile` as best; broad −8.41 pp looks like aggregate Δ, while family/MD show full paired CIs. |
| **F7 construction** | F7_* views still share mean F5; “localized F7” is only half-localized. |
| **Annotator track incomplete in the report** | v2 “produced,” but L2/L3 precision@coverage not reported as Phase 1C success/fail. |
| **Scope** | 20 genomes, one MoE checkpoint; negatives are solid *here*, not a universal law. |
| **Unused MoE capacity** | F6/F8 (hidden states) never tested; F10 is a proxy, not real NLL. |

---

## Controls: positive / negative (and related)

| Kind | What we have | Verdict |
|------|----------------|---------|
| **Negative / hard controls** | `leave_genus`, hard/very_hard identity, NON_EVAL ambiguous labels | **Good and applicable** — reduces taxonomy / near-duplicate leakage |
| **Competitive baseline (main)** | **BC3_aa** | **Essential and well used** |
| **Secondary composition** | BC2_codon (and BC4 available) | Useful; less featured in the Jul 13 story |
| **MoE-internal baseline** | Mean F7 vs pooling / F9 | Good ablation controls |
| **Traditional positive controls** | HMMER labels as **ground truth**, but little head-to-head “HMMER-as-annotator vs MoE” in the closeout | Gap if product claim is “compete with traditional tools” |
| **Random / shuffle control** | Not a standard reported bar in the team closeout | Would strengthen “signal above chance” for low absolute Pfam rates |
| **Dense embedding control** | Exists in Junho eval paths; not in Phase 1 MoE-vs-BC3 story | Missing if asking “routing vs hidden state” |

**Summary:** Leakage controls and BC3_aa are strong. Traditional/random **positive** controls are thinner in the Phase 1 team narrative.

---

## Are MoE features used correctly and meaningfully?

**Correctly (engineering / method):** Yes. Per-CDS router aggregates → standardize → cosine kNN → same protocol as BC3_aa. That is a fair fingerprint comparison.

**Meaningfully (for functional annotation):** Only partly.

- F1–F7 are **how the LM routes**, not AA chemistry or domain IDs. Using them as homology proxies is a strong inductive assumption that Phase 0/1 largely **falsify** for this endpoint.
- Focusing on **F7** as PRIMARY_VIEW is coherent with the plan.
- Skipping F6/F8 means the representation closest to usual “embedding retrieval” was never tested under Phase 1 lock.
- Using F10 only for abstain (and as a proxy) is reasonable product thinking, but **unproven** in the closeout numbers.

**Bottom line:** Features are implemented and compared fairly; the **scientific bet** that routing ≈ function is what failed, not random misuse of tensors.

---

## Are the metrics good?

| Metric | Role | Assessment |
|--------|------|------------|
| **retrieval@10 (binary hit)** | Primary | Fine as a **minimum** bar (“any usable neighbor?”). **Coarse** for ranking methods and for annotator confidence. |
| **Paired Δ + bootstrap CI + sign test** | Confirm MoE vs BC3 | **Excellent** — keep as the win rule. |
| **component_recall@10 / full_component_hit@10** | Multidomain | **Good** — closer to product (recover domains). |
| **Majority-vote / purity / abstain** | Annotator | Right for product; **under-reported** vs retrieval. |
| **Length-bin–weighted family@10** | Family table | Unclear headline metric; prefer plain family@10 + show paired CI. |

### Precision / recall and other metrics not used as primary

Code tracks neighbor correctness via `retrieval_at_k` and has `first_hit_rank` in `08_retrieval.py`; it does **not** put **precision@k** on the scoreboard. Annotator validation mentions precision on non-abstain calls (`16_validate_results.py`) but that is not front-and-center in the Jul 13 team report.

| Metric | What it adds |
|--------|----------------|
| **Precision@10** | Fraction of top-10 with correct label — rewards dense correct neighborhoods |
| **Recall@10** (multi-label / multi-Pfam) | Already partly done as `component_recall@10` |
| **MRR / first-hit rank** | How early is the first correct neighbor? (`first_hit_rank` exists) |
| **nDCG / MAP** | Standard IR when many relevant atlas members exist per query |
| **Annotator precision @ coverage** | Phase 1C target; should appear in closeout if v2 is a deliverable |
| **Per-class / macro metrics** | Avoid domination by frequent broad classes |

**Recommendation:** Keep binary hit@10 + paired CI as the **locked** MoE-vs-BC3 gate. Add **precision@10** and **annotator precision@coverage** as **secondary** — they match product use and close an evidence gap. They are unlikely to flip the BC3_aa win.

---

## Action items for the coder (improve without overclaiming)

### Report / narrative (high priority)

1. **Report annotator v2 scientifically** — precision@coverage / abstain rates vs targets (even if negative). Do not leave “Produced” as the only status.
2. **Clarify metrics in the team report** — for best pooling, show paired CI (or state that −8.41 is aggregate-only); define or drop “length-bin–weighted family@10.”
3. **Best-of-N caveat** — if more than one pooling view was scanned, note multiplicity / exploratory selection when highlighting `F7_tertile`.
4. **Do not** launch P0-B expansion or further pooling-primary campaigns on the same endpoints.

### Eval / metrics (medium priority, if follow-up funded)

5. Add **precision@10** (and optionally MRR via `first_hit_rank`) as secondary columns next to binary hit@10 — same queries, paired vs BC3_aa.
6. Optional: **random / shuffled-label baseline** on family@10 for absolute-rate context.
7. Optional: traditional-tool head-to-head if product narrative claims competition with HMMER/composition beyond “BC3_aa is the control.”

### Feature / pipeline hygiene (if still claiming localization)

8. If claiming localized F7, either re-extract with pooled F5 per tertile/window or state clearly that F5 remains whole-CDS mean.
9. Lock **one** pooling hypothesis up front for any future ablation (avoid post-hoc “best of N” as confirmatory).

### Product path (science lead decides; coder implements)

10. Prefer **A (product reframing)** — MoE as coding / OOD / abstain channel; composition or traditional tools for labels — *or* tightly pre-registered **B** (composition-weak regimes). **C (F6/F8)** only with leakage audit + locked win rule.

---

## Bottom line

| Question | Answer |
|----------|--------|
| Project quality | Strong engineering + strong negative science |
| MoE features | Fairly used; weakly matched to the functional-retrieval task |
| Controls | Hard negatives + BC3_aa excellent; traditional/random positives thinner |
| Metrics | Paired hit@10 is good for the locked claim; incomplete for product (precision, abstain) |
| Jul 13 report | Largely right; tighten paired wording, annotator results, and metric definitions |

The report’s core message is sound: **routing fingerprints are not a composition replacement on this benchmark.** Improvement now is less “another pooling” and more **metrics that match the annotator**, plus a **reframed product bet** that can still be defended.
`)
