# MoE niche next phase — critical review (pre-LRC)

**Date:** 2026-07-21  
**Audience:** Coder / science lead  
**Coder summary reviewed:** `team_reviews/2026-07-20_reviewer_summary_moe_niche_next_phase.md`  
**Tests run:** `pytest phase0/tests/test_gap_niche_enrichment.py` → **2 passed**

---

## Verdict

**Accept science framing with required path/gate fixes before LRC.**  

Primary contrast **MoE-only vs Neither** is the right operationalization of “help when DIAMOND and composition both fail.” Claim boundaries are correctly fail-closed. Tier 1 + D2 oracle are the right immediate follow-ons. Workstream B must stay gated on **primary** Q1 only.

Do **not** run the LRC one-liner as written — metadata/feature paths point at the Phase 1C panel, not Phase 2.

---

## Answers to coder asks (§9)

| Ask | Answer |
|-----|--------|
| 1. Primary contrast = MoE-only vs Neither? | **Yes — approve.** This is the correct niche definition. |
| 2. Tier 1 (C1–C4) after LRC + D2 before policy tip? | **Yes — approve**, with Q4 join fix below. |
| 3. Keep B gated on primary Q1? | **Yes — but code currently violates this** (Blocker B2). |
| 4. Prioritize E1 same cycle? | **Optional / after A.** Nice consistency check; not blocking. Prefer C2 harm + D2 oracle first. |

---

## What is strong

1. **Honest residual question.** Overall gap Fail stands; niche work is hypothesis generation only.  
2. **Corrected contrast.** Dropping MoE-only vs Comp-only as primary was the right fix.  
3. **Rescue-rate framing** (1545 / 10547 ≈ 14.6%) is accurate and talk-ready.  
4. **Prereg covariates Q1–Q5** are locked; no fishing language.  
5. **F5 trailing 12 dims as entropy** matches `moe_feature_views.py` (F5 = transitions + per-layer top-1 entropy).  
6. **Decision tree** (stop vs selective policy vs product) is coherent.  
7. **Synthetic tests** cover primary contrast + entropy pooling shape.

---

## Blocking before LRC

### B1 — Wrong metadata / feature paths in LRC commands

**Files:** summary §5; `2026-07-20_gap_niche_hypotheses.md`

**As written:**
```bash
--metadata phase0/cds/cds_metadata.tsv
--f5 phase0/features/F5.npy
--cds-ids phase0/cds/cds_metadata.tsv
```

Those are **Phase 1C (20-genome)** paths. Phase 2 confirmation gaps need:

```bash
--predictions phase0/retrieval_phase2/gap_confirm/gap_moe_vs_bc3_predictions.tsv
--metadata phase0/cds_phase2/cds_metadata.tsv
--f5 phase0/features_phase2/F5.npy
--cds-ids phase0/cds_phase2/cds_metadata.tsv
```

**Failure mode:** silent join miss / wrong genomes / Q1–Q3 all `incomplete` or nonsense enrichment; false stop or false niche.

**Fix:** rewrite LRC one-liners; fail-closed if prediction `genome_id`s are not a subset of Phase 2 confirmation genomes.

### B2 — Entropy arm can open from secondary contrast alone

**File:** `56_gap_niche_enrichment.py` `decide_hypotheses`

`H_entropy_vs_comp_only` sets `supports_entropy_weighted_arm: True`, and:

```python
pursue = any(h.get("supports_entropy_weighted_arm") for h in hyps)
```

Prereg and tip say: secondary Comp-only support **must not alone** open Workstream B. Primary Q1 (MoE-only vs Neither) is required.

**Fix:**
```python
pursue = any(
    h.get("supports_entropy_weighted_arm") and h.get("contrast") == "moe_only_vs_neither"
    for h in hyps
)
```
Keep secondary hypothesis for specificity wording only.

### B3 — Q4 gap phenotype will be almost all `unknown`

**Evidence:** `61_gap_neighbors_to_predictions.py` writes `is_gap=1` but **no** `gap_phenotype` / `gap_reason`. DIAMOND per-query has the ingredients (`abstain`, `n_postmask_neighbors`, `bitscore`, `qcov`) but not a named phenotype column joined into MoE/BC3 gap preds.

**Failure mode:** Q4 and Tier 1 **C4** are empty storytelling; phenotype crosstab cannot run.

**Fix before or with LRC A:** join DIAMOND confirm `diamond_per_query.tsv` → derive phenotype (`no_raw_alignment` / `postmask_shortfall` / `low_bitscore` / `low_qcov` / `abstain`) onto gap prediction rows, then enrich. Do not invent phenotypes post-hoc after seeing winners — lock the derivation rule in the prereg addendum.

---

## Non-blocking (fix soon; do not block A)

1. **Q5 stop vs “rescues exist but no covariate”:** both map to `no_multi_genome_niche` in code — OK if rationale distinguishes “no multi-genome rescues” vs “rescues exist, covariates null.” Keep that distinction in the MD report (partially present).  
2. **H_length_rescue direction is data-driven** — allowed by prereg; still count as one of ≤3.  
3. **D1 selective policy:** approve only on **development** gaps; confirmation is sealed one-shot. Do not train the gate on confirmation genes.  
4. **D2 oracle:** do this **before** D1 tip — cheap ceiling check. If oracle lift is small relative to Comp-only harm (C2), stop product language even if A finds a covariate niche.  
5. **Tier 3 E1:** valuable; run after A emits hypotheses so covariates are locked.  
6. **F2 protein-LM / GO-hidden:** keep external reference only; same composition-fail subset.  
7. **Tests:** add a regression that secondary-only entropy hyp does **not** set `pursue_entropy_weighted_arm`.

---

## On the fuller task map

| Tier | Reviewer stance |
|------|-----------------|
| **0 (A on LRC)** | Do now — after B1–B3 fixes |
| **1 (C1–C4)** | Approve as immediate follow-on; C2 harm is especially important |
| **2 (D1–D3)** | D2 first; D1/D3 only if oracle lift is material and harm is tolerable |
| **3 (E1–E2)** | Approve; E2 remote-identity slice is high value for honesty |
| **4 (B / F1 / F2)** | Only if A multi-genome niche + (for B) primary Q1 |

**Do not** expand scope into new PCA ranks, bigger models, or VLMs in this phase.

---

## Claim boundaries (reaffirm)

- Overall confirmation gap gate remains **Fail**.  
- Niche enrichment ≠ product Pass.  
- `DIAMOND→MoE→BC3` still requires sealed tip + stack precision–coverage — never from A alone.  
- Entropy-weighted view is a **new representation arm**, not a silent swap of `F7_pca20`.

---

## What science lead should do on LRC (after coder fixes B1–B3)

1. Sync fixed script + prereg addendum for phenotype derivation.  
2. Run A with **Phase 2** paths.  
3. Hand back `gap_niche_enrichment.{json,md}` + decision (`niche_hypotheses` or stop).  
4. Do **not** launch entropy-weighted GPU extract unless `pursue_entropy_weighted_arm: true` **and** primary Q1 is the reason.

---

## Suggested reply to coder (short)

Approve framing and Tier 1 + D2. Fix before LRC: (1) Phase 2 metadata/F5 paths, (2) entropy arm gate = primary Q1 only, (3) join/derive gap phenotype for Q4. Then run A; hold B until gated.
