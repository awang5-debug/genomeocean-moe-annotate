# Post-closeout critical evaluation + coder work plan

**Date:** 2026-07-21  
**Audience:** Coder (implementation); science lead (LRC / tips)  
**Status:** MoE-on-gaps product arm **sealed closed**; project is **not** finished  
**Sealed closeout:** `team_reviews/2026-07-21_gap_niche_tier1_d2_results_for_reviewer.md`  
**Seal acceptance:** `team_reviews/2026-07-21_gap_niche_tier1_d2_seal_acceptance.md`  
**Artifacts:** `team_reviews/artifacts/gap_niche_*` + `p0a_gap_tier1_d2_24176061.out` (`8a2dbd7` / `5de2f54`)  
**Parent prereg:** `phase0/reports/phase2_coverage_aware_preregistration.md`

---

## 0. One-line charge

Do **not** reopen routing MoE as a gap product. Do **make the DIAMOND-first annotator and the MoE negative result fully defensible** by finishing preregistered Phase 2 arms and fixing the **evaluation-definition blind spot** (broad majority-vote only).

---

## 1. Critical evaluation of results so far

### 1.1 What is scientifically solid (keep locked)

| Result | Evidence | Claim strength |
|--------|----------|----------------|
| Phase 1C: frozen routing (`F7_pca20` etc.) loses to `BC3_aa` on leave_genus · hard · broad | G1 sealed Fail | **Strong** |
| Phase 2: DIAMOND-first selective annotator is the product spine | Prereg RQ1; confirmation Pass reported for DIAMOND selective | **Strong protocol claim** (keep calibration SHA / prec–cov sealed) |
| Phase 2 gaps: MoE trails composition (~0.39 vs ~0.51 broad-correct) | Gap gate + contingency 8337 vs 10873 / 21420 | **Strong under current metric** |
| Absolute help/harm: 1545 MoE-only vs 4081 Comp-only (~2.6:1) | Sealed disagreement strata | **Strong stop for MoE-before-BC3** |
| Workstream B (low-entropy / `F7_entropy_weighted`) | Entropy Δ MoE-only−Neither ≈ +0.005 (wrong sign) | **Falsified — closed** |
| Length-conditioned MoE policy | Δ≈+35 aa but phenotype-local (`postmask_shortfall`); short-tertile harm worst; oracle lift only ~7 pp | **No D1 — closed as product** |

**Product reading that stands:** `DIAMOND selective → BC3_aa on gaps`. Not `DIAMOND→MoE→BC3`.

### 1.2 What is weak, incomplete, or overstated (fix these)

#### W1 — Success metric is narrow (highest priority science debt)

**Current MoE “correct” / rescue definition:**

1. Retrieve top-**k=10** neighbors (`label-field=broad`).
2. Majority-vote neighbor `broad_label` → prediction.
3. Correct ⟺ `predicted_broad_label == true_broad_label` (non-abstain).

**Problems:**

- **hit@10 / precision@10** are computed in retrieval but **do not define** rescue strata or the sealed gap Fail.
- **Family / Pfam** are prereg *supporting* labels but were **not** used for gap success or rescue concordance.
- Majority-vote broad can disagree with hit@10 (purity, near-ties, multi-label biology).
- The “central-metabolism-enzyme-like” concentration among rescues may be a **broad-label artifact**, not a biological MoE niche.

**Falsification risk for the whole MoE-gap narrative:** If under family or hit@10 MoE *beats* BC3 on the same genes, the sealed Fail is metric-contingent and must be stated as such. If MoE still loses, the Fail becomes much stronger.

#### W2 — Product stack packaging incomplete

Closing MoE-on-gaps assumes **`DIAMOND_BC3`** is the default. That requires a sealed confirmation report with:

- broad precision–coverage for the **literal stack** (DIAMOND calls + BC3 on gaps),
- calibration SHA / threshold binding,
- remote-identity strata,
- explicit comparison to `DIAMOND_only`.

Gap disagreement tables are **not** a full-stack Pass package.

#### W3 — Hidden-state arm not executed (prereg RQ3)

Phase 2 still asks whether one locked **final-hidden** GenomeOcean representation beats BC3 on formal gaps. Routing Fail ≠ hidden Fail. Leaving this undone leaves an open flank: “you only tried routing geometry.”

#### W4 — Protein-LM reference missing

Without an external protein-LM ceiling on the same gap set, MoE/hidden Fails are hard to interpret (is the task impossible for embeddings, or only for GO routing?).

#### W5 — Confounder panel for rescues still incomplete

- Q2 multidomain join empty (`pos_mean=None`) — **untested**, not null.
- Organism story is multi-genome but not stratified by taxonomic_group / remote-identity in the sealed closeout.
- C3 length outliers (e.g. +200–400 aa in high-rescue genomes) not stress-tested with leave-genome sensitivity.

#### W6 — Negative-result packaging not publication-ready

Sealed artifacts exist, but there is no single **decision + methods appendix** that ties Phase 1C Fail + Phase 2 MoE-gap closeout + DIAMOND Pass into one fail-closed narrative with metric definitions.

### 1.3 What must not be done (still)

- Reopen entropy-weighted GPU / Workstream B without a **new** preregistered mechanism (current Q1 falsifies sharp-routing rescues).
- Tip D1 length- or entropy-gated MoE gap policy.
- Expand the 150-genome panel to chase more MoE-only genes.
- Cherry-pick the success metric where MoE looks best and call it Pass.
- Promote family metrics to the **primary** product Pass gate (prereg forbids).

---

## 2. Strategic rationale

The project’s remaining value is **not** “find a MoE win.” It is:

1. **Defensible DIAMOND-first annotator** (what works).
2. **Defensible MoE negative** under multiple evaluation definitions (what does not).
3. **One honest remaining GO representation test** (hidden-state), with protein-LM as context.

Running more tests is justified when each tip has a **pre-registered question, primary metric, and stop rule**. Busywork (more entropy subsets, panel growth) is not.

---

## 3. Work plan for coder (ordered)

### Workstream P0 — Tip + prereg addendum (before any LRC)

**Deliverable:** `team_reviews/YYYY-MM-DD_phase2_next_arms_prereg_addendum.md` (or dated tip) locking:

| Item | Spec |
|------|------|
| Primary product endpoint | Unchanged: **broad** precision–coverage |
| Gap-arm primary (historical) | Broad majority-vote @ k=10 (already sealed) |
| Gap-arm **sensitivity** (new) | Mandatory supporting: hit@10, precision@10, family majority-vote @ k=10 |
| Claim rule | Report **all** definitions; MoE product language only if *primary* broad still loses **and** stack Pass is separate |
| Hidden view | Exactly one locked final-hidden view (name + SHA before confirm) |
| Protein-LM | Named model + pooling; reference only |
| Dev vs confirm | Thresholds / view lock on **dev**; confirmation one-shot |

**Rationale:** Without this tip, metric sensitivity becomes tip-shopping.

**Coder ask:** Draft addendum + CLI sketch; do not run confirmation until science lead tips.

---

### Workstream A — Gap-arm metric & label sensitivity (highest science priority)

**Claim tested:** The MoE-vs-BC3 gap Fail (and rescue set) is robust to evaluation definition — or it is not.

**Null:** MoE still does not beat BC3 on genome-mean Δcorrect (or agreed retrieval metric) under family and under hit@10/precision@10 on the same confirmation gap IDs.

**Inputs:** Existing gap confirmation retrieval outputs + metadata + family labels; sealed gap ID list.

**Implement:**

1. Script e.g. `phase0/p0a/63_gap_metric_label_sensitivity.py` that, for MoE and BC3 on the **same** gap queries, emits:
   - broad majority-vote correct (replicate sealed),
   - family majority-vote correct (min atlas count per existing retrieval rules),
   - hit@10 / precision@10 from per-query retrieval rows,
   - disagreement strata under each binary success definition,
   - Jaccard / overlap of MoE-only sets across definitions,
   - genome-clustered Δ vs BC3 + CI per definition.
2. Extend `61` or add a sibling for **family** majority-vote predictions (do not silently overwrite broad).
3. Tests: synthetic strata; overlap math; fail-closed if family labels missing.
4. Submit: `submit/p0a/run_gap_metric_sensitivity.sh` → sync `team_reviews/artifacts/gap_metric_sensitivity.{json,md}`.

**Decision rules (pre-declare in addendum):**

| Outcome | Action |
|---------|--------|
| MoE loses under **all** locked definitions | Strengthen sealed Fail; proceed to Workstream B (stack) + C (hidden) |
| MoE beats BC3 only under family or only under hit@10 | **Do not** auto-Pass; emit sensitivity report; science lead tips whether to prereg a *new* primary (unlikely) or treat as supporting nuance |
| Rescue overlap with broad MoE-only is low | Relabel prior length/phenotype enrichment as **broad-definition–conditional**; optional re-run enrichment on concordant rescues only |

**Rationale:** This is the critique the science lead raised: hit@10 / precision / Pfam-family were never the rescue definition. Fixing that is more valuable than another covariate on the current rescue set.

**Out of scope for A:** New GPU extracts; entropy gates; panel expansion.

---

### Workstream B — Seal `DIAMOND_BC3` product stack (product priority)

**Claim tested:** On confirmation, DIAMOND selective + BC3 on formal gaps meets (or fails) the preregistered broad precision–coverage targets with calibration binding.

**Implement / wire:**

1. Confirmation predictions for literal method tag `DIAMOND_BC3` (DIAMOND calls where selective fires; BC3 on gaps; abstain elsewhere as locked).
2. `48_phase2_decision.py` inputs complete: prec, cov, `calibration_sha256`, remote-identity strata, family supporting table.
3. Report: `phase0/reports/phase2_diamond_bc3_confirm.{json,md}` + copy under `team_reviews/artifacts/`.
4. Compare side-by-side to `DIAMOND_only`.

**Stop / Pass:** Per existing Phase 2 targets (broad prec ≥ 0.85 at cov ≥ 0.20 unless tip amends). Family = supporting only.

**Rationale:** The MoE closeout *assumes* this stack; it must be an artifact, not a slogan.

---

### Workstream C — Hidden representation arm (prereg RQ3)

**Claim tested:** One locked GenomeOcean **final-hidden-state** view beats `BC3_aa` on formal confirmation gaps (genome-clustered Δcorrect on **broad**, same prediction recipe as gap arm).

**Implement:**

1. Finish/lock via `52_lock_hidden_representation_arm.py` (view name, dim, pooling, code commit, feature paths).
2. `hidden-dev` on development gaps only → lock view.
3. `hidden-confirm` one-shot on confirmation gaps vs BC3 (reuse gap retrieval + `61` + `54_attach_gap_gate`).
4. Apply **Workstream A definitions** as supporting (at least broad primary + family + hit@10).

**Decision:**

| Outcome | Action |
|---------|--------|
| Hidden loses to BC3 on broad (primary) | Close GO-on-gaps for this panel; document with A+C |
| Hidden beats BC3 on broad **and** harm/oracle acceptable | Tip full-stack `DIAMOND_GO_hidden` / `DIAMOND_BC3_GO_hidden` confirmation — **not** automatic product Pass from gap_gate alone |

**Rationale:** Distinct mechanism from routing PCA; answers “did we only try the wrong GO tensor?”

---

### Workstream D — Protein-LM external reference

**Claim tested (non-product):** On the same confirmation gaps, does `esm2_t33_650M_UR50D` (mean pool; prereg) beat or trail BC3 / hidden / MoE under broad correct and hit@10?

**Implement:** Extract → retrieve → same prediction/sensitivity schema as A; tag `ProteinLM_ref`; `claim_scope=external_reference_only`.

**Rationale:** Interprets all GO Fails; required for an honest manuscript ceiling.

---

### Workstream E — Negative-result + methods packaging

**Deliverable (after A–B at minimum):**

`team_reviews/artifacts/` or `phase0/reports/phase2_decision_package.md` including:

- Metric definitions (broad MV, family MV, hit@10, precision@10),
- Absolute MoE help/harm table,
- B closed / no D1,
- DIAMOND / DIAMOND_BC3 Pass or Fail with SHA,
- Hidden + protein-LM outcomes when ready,
- Explicit non-claims.

**Optional cheap fixes (parallel, non-blocking for A/B):**

- Repair Pfam/multidomain join (Q2) for mechanism storytelling.
- Remote-identity stratum slice of rescue rates (Tier E2 from earlier niche plan).
- Low-entropy **descriptive** table only if fenced in the addendum as exploratory (dev-locked threshold; not a gate).

---

## 4. Suggested execution order (calendar)

```text
Week 1  P0 tip/addendum + Workstream A code + tests (Dori)
        LRC: gap metric sensitivity → sync artifacts → reviewer
Week 1–2  Workstream B DIAMOND_BC3 confirmation package
Week 2–3  Workstream C hidden lock → hidden-dev → hidden-confirm
Week 3–4  Workstream D protein-LM reference
Ongoing   Workstream E packaging as arms complete
```

Science lead runs LRC; coder lands scripts/tests/summaries on Dori; reviewer gates before any Pass language.

---

## 5. Immediate coder checklist (this tip cycle)

1. **Draft** Phase 2 next-arms prereg addendum (P0) covering metric sensitivity + hidden lock + protein-LM reference scope.  
2. **Implement** `63_gap_metric_label_sensitivity.py` (+ family prediction path + tests + submit script).  
3. **Do not** tip entropy GPU, D1, or panel growth.  
4. **Prepare** DIAMOND_BC3 confirmation wiring checklist (inputs, method tags, decision JSON fields).  
5. Hand science lead: Dori PR/commit SHA + exact LRC commands after P0 tip.

---

## 6. Asks of coder (reply format)

Reply in `team_reviews/` with:

1. Accept / dispute of W1–W6 (especially W1 metric narrowness).  
2. Proposed addendum text (or PR) for P0.  
3. CLI + output schema for Workstream A.  
4. Estimate: can A reuse existing confirmation per-query neighbor TSVs without full re-extract?  
5. Blockers for B (`DIAMOND_BC3`) and C (hidden features on Phase 2 paths).

---

## 7. Success criteria for “project more substantial”

The phase is successful when **all** are true:

- [ ] MoE gap Fail stated as **robust or metric-contingent** with sealed sensitivity artifacts.  
- [ ] `DIAMOND_BC3` (or honest Fail) sealed with calibration + remote-identity.  
- [ ] Hidden arm confirmed or fail-closed under the same primary broad definition.  
- [ ] Protein-LM reference on the same gap set.  
- [ ] One decision package a reviewer can audit without trusting prose.

Until then, “MoE closed; DIAMOND first” is directionally right but **not yet fully defensible**.
