# MoE Phase 0 — Scientific & Engineering Review

**Date:** 2026-07-09  
**Reviewer:** Independent read-only review (Cursor `/reviewer` workflow)  
**Branch:** `retrieval-based-pipeline-awang`  
**LRC path:** `/global/scratch/users/awang5/genomeocean-moe-j`  
**Evidence reviewed:** `f1f7_rigorous_summary.md`, `f1f7_reviewer_diagnostics.md`, `f9_hard_reviewer_diagnostics.md`, `team_status_report.md` (Jul 6), pipeline scripts and eval design

---

## Executive summary

Phase 0 delivered a **working end-to-end MoE retrieval pipeline** (GPU extract → merge/verify → kNN eval → F7 annotator) on 20 model-organism genomes. The experimental design is **better than average** for an internal ML project: pre-registered endpoints, composition controls, hard-identity masking, `leave_genus` splits, paired bootstrap CIs, and length-bin sensitivity.

The **primary scientific hypothesis is not supported:**

- **F7** (whole-CDS MoE routing) loses to **BC3_aa** by ~8–11 percentage points on `leave_genus` + hard/very_hard broad retrieval@10.
- **F9** (window-level routing) does **not** improve on F7; it is slightly worse.

This is a **valid negative result**, not an engineering failure. The main problems are **not** bad code — they are **gaps in analysis completeness**, **stale documentation**, **manual report generation**, and **lack of a recorded product decision** now that F9 has also failed.

**Verdict:** Safe to share internally as a negative result. **Do not** claim MoE beats composition. **Do not** treat F7’s +0.0005 margin over F2 as a product win. **Must** run hybrid and stratified analyses before closing Phase 0 or scaling up.

---

## What is working

| Area | Assessment |
|------|------------|
| Pipeline modularity | CLI-rerunnable scripts (`08_retrieval.py`, `20_*`, `21_*`, submit chains) |
| Controls | BC3_aa (required), BC2_codon (secondary), hard/very_hard identity, `leave_genus` split |
| Statistical rigor (when run) | Bootstrap CIs, sign tests, length bins, explicit negative decision rule |
| Honest framing (Jul 6 team report) | “Valid negative result” vs BC3_aa stated plainly |
| F7 vs F9 separation | Window hypothesis tested independently of whole-CDS F7 |
| Reproducibility hooks | Job IDs recorded, provenance in eval code, SLURM wrappers |
| Prototype deliverable | `query_broad_moe_F7.tsv` exists on LRC |

---

## What is lacking (critical gaps)

### 1. Documentation is out of date

- `team_status_report.md` (Jul 6) still says **“F9 not yet built”** and lists F9 as a future experiment. F9 has been run; result is **negative**.
- Rigorous summaries (`f1f7_rigorous_summary.md`, `f1f7_reviewer_diagnostics.md`) were **not** produced by the overnight chain — they required a **manual LRC step** after the fact.
- No single **milestone sign-off** document records: hypothesis tested → endpoints → outcome → product decision.

### 2. Incomplete statistical coverage for secondary claims

- **F7 vs BC3_aa:** paired diagnostics exist and are decisive (negative).
- **F7 vs F2:** only aggregate deltas (+0.0005 random/medium; +1.3 pp `leave_genus|hard`). **No paired F7–F2 CIs or sign tests.** The “F7 best MoE view” claim rests partly on noise.
- **F1–F6 on primary endpoint:** rigorous summary shows F1–F7 ranking only on easy `random|broad|medium`; hard `leave_genus` table omits F3–F6.

### 3. Pooled metrics mask class structure

Query class coverage (random split):

| broad_label | n_queries |
|-------------|----------:|
| mixed-ambiguous | 4,462 |
| hypothetical-uncharacterized | 2,871 |
| central-metabolism-enzyme-like | 2,615 |

**~65% of query rows** are `mixed-ambiguous` or `hypothetical-uncharacterized`. Pooled retrieval@10 may not reflect performance on well-defined functional classes. **No stratified-by-label metrics** have been reported.

### 4. Hybrid / upcycling arm not evaluated for F7

Jul 3 head-to-head showed **F2+BC3_aa** hybrid improved over F2 alone but **still below BC3_aa alone**. The project is named around **MoE upcycling** — fusion is the most plausible remaining path for MoE to add value. **F7+BC3_aa on hard/leave_genus has not been run** in the rigorous eval chain.

### 5. Gold artifacts not systematically archived

- Large outputs (`.npy`, per-query TSVs, reports) live on LRC scratch only.
- `backup_p0a_bundle.sh` exists but is **not** documented as a mandatory post-milestone step.
- Dori workspace lacks synced reports — `/reviewer` and git cannot audit results without manual `scp`.

### 6. Annotator quality not reconciled with retrieval metrics

- Retrieval@10 (any-of-top-10 hit) and annotator majority-vote accuracy measure different things.
- `16_validate_results.py` exists and recommends next steps when BC3_aa wins, but a **fresh validation run** against Jul 6/F9 artifacts is not reflected in updated reports.
- No abstain / confidence threshold on the shipped F7 annotator despite ambiguous-class dominance.

### 7. Scope limitations acknowledged but not quantified in outputs

| Limitation | Stated in prose? | Quantified in metrics? |
|------------|------------------|------------------------|
| 20 genomes | Yes | No external validation |
| Single checkpoint | Implied | No checkpoint ablation |
| Coarse broad labels | Yes | No per-label tables |
| GC / codon confounding | Mentioned | BC2_codon in table only; no GC control |
| Benchmark favors composition | Not emphasized | No label–composition correlation analysis |

### 8. Engineering fragility

- `run_moe_eval_f9_hard_identity.sh` uses `|| true` on diagnostic script — **silent failure** possible.
- Rigorous F1–F7 path (`run_moe_eval_rigorous_f1f7.sh`) **not wired** into `run_moe_overnight.sh`.
- `f9_experiment_report.md` on Dori is still an empty template.

---

## What is wrong or overstated (fix the messaging)

### Claims that are **incorrect** or must be retracted

1. **“MoE routing beats composition for broad retrieval.”**  
   Contradicted by F7 and F9 paired tests (CIs entirely below zero, p ≪ 0.001).

2. **“F9 window routing is promising.”**  
   F9@10 = 0.7452 vs F7 0.7612 vs BC3_aa 0.8532 on `leave_genus|broad|hard`. All window sizes (300/600/900) underperform F7.

3. **“Extended routing views (F3–F5) materially help.”**  
   F7 ≈ F2 (+0.0005 on easy setting). Concatenating F3–F5 adds 812 dimensions without meaningful gain.

### Claims that are **technically true but misleading** if presented as wins

1. **“F7 is the best MoE view.”**  
   True among F1–F7, but margin over F2 is trivial on primary easy setting; present as **prototype view selection**, not performance breakthrough.

2. **“F7 improves on leave_genus over F2 (+1.3 pp).”**  
   Descriptively true in aggregates; **not confirmatory** without paired F7–F2 test.

3. **“Pipeline validates MoE-upcycled annotation.”**  
   Pipeline validates **infrastructure**; it does **not** validate that routing features outperform composition on this benchmark.

### Interpretation errors to avoid in meetings and papers

- Do **not** conflate F9 window results with F7 whole-CDS conclusions.
- Do **not** use `random` split alone to claim genus generalization — use `leave_genus` + hard identity.
- Do **not** ignore tie-heavy paired tables (expected); focus on wins vs losses (BC3_aa wins decisively).
- Do **not** say “generalizes across bacteria” — say “cross-genus within a 20-genome panel.”

---

## Results snapshot (primary endpoints)

### F7 — whole-CDS MoE (`leave_genus | broad | hard`, n = 5,063)

| View | retrieval@10 | vs BC3_aa |
|------|-------------:|----------:|
| BC3_aa | 0.8532 | — |
| F7 | 0.7612 | −9.2 pp |
| F2 | 0.7482 | −10.5 pp |

**Paired F7 vs BC3_aa:** delta −0.0920, 95% CI [−0.1045, −0.0800], p ≈ 5.6×10⁻⁴⁷.

### F9 — window MoE (`leave_genus | broad | hard`, n = 5,063)

| View | retrieval@10 | vs BC3_aa | vs F7 |
|------|-------------:|----------:|------:|
| BC3_aa | 0.8532 | — | +9.2 pp |
| F7 | 0.7612 | −9.2 pp | — |
| F9 | 0.7452 | −10.8 pp | −1.6 pp |

**Paired F9 vs BC3_aa:** delta −0.1080, 95% CI [−0.1203, −0.0958], p ≈ 1.2×10⁻⁶³.

### Decision rubric (pre-registered in reports)

> If F7/F9 does not beat BC3_aa on `leave_genus` hard/very_hard → **negative for routing hypothesis.**

**Triggered for both F7 and F9.**

---

## Controls assessment

**Overall: controls are appropriate and sufficient to trust the negative conclusion.**

| Control | Verdict |
|---------|---------|
| BC3_aa | Essential; correctly used as primary composition baseline |
| BC2_codon | Good secondary; also beats MoE (~0.84 vs ~0.76) |
| hard / very_hard identity | Correct paralog masking |
| leave_genus | Correct for cross-genus generalization claims |
| Length-bin analysis | MoE loses in **all** bins — length confounding does not explain losses |

**Remaining control gaps (not fatal, but should be addressed):**

- No stratified analysis excluding `mixed-ambiguous` queries.
- No F7+BC3_aa hybrid in rigorous eval (upcycling hypothesis untested for best MoE view).
- No family-level / traditional labels yet (`16_validate_results.py` mentions this).
- Single checkpoint — routing features may be checkpoint-specific.

---

## Comprehensive next-step plan

### Phase A — Close the milestone (Week 1)

**Goal:** Frozen, auditable Phase 0 record; no new science required.

| # | Task | Owner | LRC / Dori |
|---|------|-------|------------|
| A1 | Update `team_status_report.md` with F9 negative + rigorous F7 diagnostics | Coder | Dori edit → LRC regen |
| A2 | Regenerate HTML/PPTX: `python phase0/reports/build_team_report.py` | Coder | LRC |
| A3 | Archive gold bundle: `bash submit/p0a/backup_p0a_bundle.sh` | Coder | LRC |
| A4 | Sync reports to Dori (`f1f7_*.md`, `f9_hard_*.md`, summary TSV headers) | Coder | scp |
| A5 | Wire `run_moe_eval_rigorous_f1f7.sh` as final step of `run_moe_overnight.sh` | Coder | Dori |
| A6 | Remove `|| true` from diagnostic calls in F9 hard eval script | Coder | Dori |
| A7 | One-page milestone sign-off (hypothesis → endpoints → outcome → decision) | Team lead | Dori |

**Exit criteria:** Team report matches LRC reality; tarball archived; rigorous reports auto-generated on rerun.

---

### Phase B — Decisive remaining science (Week 1–2)

**Goal:** Test whether **any** pre-registered path remains for MoE value before scaling or pivoting.

| # | Experiment | Pre-registered success criterion | Priority |
|---|------------|----------------------------------|----------|
| B1 | **F7 + BC3_aa hybrid** on `leave_genus` + hard/very_hard | Hybrid beats BC3_aa on broad@10 | **P0** |
| B2 | **Stratified retrieval** by `broad_label`; report with/without `mixed-ambiguous` | MoE wins in ≥1 well-defined class with CI | **P0** |
| B3 | **F7 vs F2 paired diagnostics** (reuse `20_f9_reviewer_diagnostics.py`) | CI excludes zero on leave_genus hard | P1 |
| B4 | **Annotator audit** (`run_validation.sh` / `16_validate_results.py`) on F7 + BC3_aa outputs | Reconcile hit@10 vs vote accuracy | P1 |
| B5 | **BC3_aa annotator v2** with abstain on low-confidence / ambiguous class | Improved precision on non-ambiguous subset | P2 |

**Decision tree after Phase B:**

```
F7+BC3_aa beats BC3_aa on leave_genus hard?
├── YES → Ship hybrid annotator; MoE-upcycling validated (fusion story)
├── NO, but wins in specific broad classes → Category-conditional fusion
└── NO everywhere → Close pooled upcycling hypothesis
         ├── Ship F7 MoE prototype (method demo, documented limitations)
         └── Ship BC3_aa annotator v2 (accuracy path for users)
```

**Deprioritize:** additional F9 window sizes, more F3–F5 variants, scaling to more genomes before B1–B2 complete.

---

### Phase C — Engineering hardening (parallel with Phase B)

| # | Task | Rationale |
|---|------|-----------|
| C1 | Add hybrid arm to `run_moe_eval_hard_identity.sh` by default | Fusion should be routine, not ad hoc |
| C2 | New script: stratified broad@10 by label + exclusion flags | Address class imbalance |
| C3 | Integration test: `21_f1f7_rigorous_summary.py` on fixture TSVs | Prevent report regressions |
| C4 | Record `git_head_sha` + job ID in all metrics TSV outputs | Provenance |
| C5 | `check_moe_overnight.sh` verifies rigorous report files exist | Fail preflight if reports missing |

---

### Phase D — Phase 1 scope (only after Phase B decision)

**Do not scale until B1–B2 are complete.** If all paths negative:

| Option | Description | When |
|--------|-------------|------|
| D1 — More genomes (P0-B) | Expand taxonomic breadth | If stratified analysis shows signal in subset |
| D2 — Traditional / family labels | Finer ground truth than broad buckets | When LRC tools ready |
| D3 — F10 likelihood / OOD features | Different MoE signal than routing | If fusion also fails |
| D4 — Product split | F7 demo pipeline + BC3_aa production annotator | If no MoE retrieval win |

---

## Recommended messaging for stakeholders

### What we can say

- Built end-to-end MoE-derived retrieval annotator on 70k CDS / 20 genomes.
- Pre-registered eval with strong controls shows **BC3_aa beats all MoE views** by ~9–11 pp on cross-genus hard retrieval.
- F9 window experiment completed — **negative**; windows do not beat whole-CDS F7.
- F7 selected as prototype MoE view; pipeline and code are reusable for Phase 1.

### What we cannot say

- MoE routing outperforms composition on this benchmark.
- Window-level routing fixes whole-CDS aggregation limitations.
- Results generalize beyond this 20-genome panel or coarse broad labels.

---

## Feedback for the coder (prioritized)

### Must fix

1. Automate rigorous report generation in overnight chain.
2. Update team status report and regenerate deliverables.
3. Run and archive gold bundle on LRC.
4. Remove silent-failure patterns (`|| true`) on diagnostics.

### Should add

5. F7+BC3_aa hybrid eval on hard/leave_genus.
6. Stratified-by-label metrics (exclude `mixed-ambiguous`).
7. F7 vs F2 paired diagnostics.
8. Fresh `16_validate_results.py` run documented in `validation_report.md`.

### Nice to have

9. Full F1–F7 table on `leave_genus|hard` in rigorous summary.
10. Sign-test note in diagnostics (normal approx fine at n≈5k).
11. Snakemake/Makefile or declarative DAG for overnight chain (reduce manual resubmit risk).

---

## Commit / share recommendation

| Audience | Recommendation |
|----------|----------------|
| Internal team | **Share now** with this review attached; update stale docs first |
| External / publication | **Hold** until Phase A complete and Phase B1–B2 run |
| MoE-over-composition claims | **Do not share** — not supported |
| Negative-result framing | **Safe to share** — well-supported by diagnostics |

---

## Appendix — key file paths

| Artifact | Path |
|----------|------|
| F7 rigorous summary | `phase0/reports/f1f7_rigorous_summary.md` |
| F7 reviewer diagnostics | `phase0/reports/f1f7_reviewer_diagnostics.md` |
| F9 hard diagnostics | `phase0/reports/f9_hard_reviewer_diagnostics.md` |
| Team status (stale) | `phase0/reports/team_status_report.md` |
| Rigorous F1–F7 generator | `submit/p0a/run_moe_eval_rigorous_f1f7.sh` |
| Validation audit | `phase0/p0a/16_validate_results.py` |
| Gold backup | `submit/p0a/backup_p0a_bundle.sh` |
| F7 annotator output | `phase0/annotations/query_broad_moe_F7.tsv` |

---

*Review based on LRC metrics generated 2026-07-08/09. Re-run `/reviewer` after Phase A/B artifacts are synced to Dori.*
