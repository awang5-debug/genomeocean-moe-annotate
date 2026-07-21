# Reviewer summary: MoE niche when DIAMOND and composition fail

**Date:** 2026-07-20  
**Branch:** `retrieval-based-pipeline-awang`  
**Audience:** science reviewer / project lead  
**Status:** analysis scaffold locked; live enrichment pending LRC predictions

---

## 1. One-sentence goal for this phase

We already know MoE loses **on average** to amino-acid composition on DIAMOND gaps. This phase asks a sharper question: **where (if anywhere) does MoE still help when both DIAMOND and composition fail?**

That niche is the only scientifically honest place left for routing-based MoE in a coverage-aware annotator story.

---

## 2. Locked science arc (do not reopen)

| Result | Status | Implication |
|--------|--------|-------------|
| Routing vs composition (G1) | Fail | MoE does not replace BC3_aa |
| Residual MoE (G2) | Not established | No sidecar claim |
| DIAMOND selective Pass | Strong (~0.98 prec @ ~0.85 cov) | Homology-first product spine |
| Gap confirmation: MoE vs BC3 | Fail (`beats_bc3=False`; ~0.39 vs ~0.51) | MoE is not the default gap fallback |
| Gap disagreement strata (n=21,420) | Both 6792; MoE-only 1545; Comp-only 4081; Neither 9002 | Among composition-fail gaps (1545+9002=10,547), MoE rescues ~14.6% |

**Claim boundary:** niche work is **hypothesis generation + optional sealed confirmation**. It does **not** authorize shipping `DIAMOND→MoE→BC3` or reopening frozen PCA/view sweeps.

---

## 3. Research questions (aligned to the goal)

### Primary RQ
Among formal DIAMOND gap genes where composition is **incorrect**, what distinguishes genes where MoE is **correct** (**MoE-only**) from genes where both remain wrong (**Neither**)?

\[
\text{composition-fail gaps} = \text{MoE-only} \cup \text{Neither},\qquad
\text{MoE rescue rate} = \frac{|\text{MoE-only}|}{|\text{composition-fail gaps}|}
\]

### Secondary RQ
Are MoE rescues also distinct from **Comp-only** wins (specificity vs composition-unique successes)?

### Non-goal (explicit)
MoE-only vs Comp-only as the *primary* contrast is **misaligned**: it compares two single-method wins and does not answer “help when both homology and composition fail.”

---

## 4. What we built (and how it maps to the RQs)

### Workstream A — Niche quantification (cheap; uses existing gap predictions)

| Artifact | Role |
|----------|------|
| `team_reviews/2026-07-20_gap_niche_quantification_prereg.md` | Locked covariates Q1–Q5 + primary/secondary contrasts |
| `phase0/p0a/56_gap_niche_enrichment.py` | Genome-aware enrichment + hypothesis/stop decision |
| `phase0/reports/gap_niche_enrichment.{json,md}` | Live report (currently `data_unavailable` on Dori) |
| `team_reviews/2026-07-20_gap_niche_hypotheses.md` | Slot for ≤3 hypotheses or no-niche stop |
| `phase0/tests/test_gap_niche_enrichment.py` | Synthetic two-genome fixture; **2/2 tests pass** |

**Locked covariates (no fishing):**
1. **Q1** Routing entropy (sharpness) — gates entropy-weighted arm if low-entropy enriches rescues  
2. **Q2** Label / multi-domain structure  
3. **Q3** Sequence difficulty (length, GC, cluster size)  
4. **Q4** DIAMOND gap phenotype  
5. **Q5** Genome replication (≥2 genomes)

**Decision rule:** ≤3 hypotheses with genome replication, **or** explicit stop: *no multi-genome MoE rescue niche under locked covariates*.

### Workstream B — Entropy-weighted pooling (gated; optional representation arm)

| Artifact | Role |
|----------|------|
| `entropy_weighted` in `phase0/lib/moe_feature_views.py` → `F7_entropy_weighted` | Soft attention by per-token router entropy |
| `team_reviews/2026-07-20_entropy_weighted_representation_arm_tip.md` | Execution tip; **do not run** unless A sets `pursue_entropy_weighted_arm: true` |

Rationale: if MoE rescues concentrate at **decisive** routing, re-pooling toward low-entropy tokens is a principled next representation — not a post-hoc rescue of frozen `F7_pca20`.

### Alignment fix (important)

The first scaffold used **MoE-only vs Comp-only** as primary. That was corrected so:

- **Primary** = MoE-only vs Neither (rescue vs remaining double-failures)  
- **Secondary** = MoE-only vs Comp-only (specificity)  
- Entropy arm gate requires primary Q1 support (+ Q5), not Comp-only alone  

---

## 5. Current blocker

Confirmation predictions TSV is on **LRC**, not Dori:

`phase0/retrieval_phase2/gap_confirm/gap_moe_vs_bc3_predictions.tsv`

Until that file is analyzed on LRC (with **Phase 2** metadata ± F5 + DIAMOND phenotype join), the report correctly stays:

- `decision: data_unavailable`  
- `pursue_entropy_weighted_arm: false`  

**LRC one-liner** (Phase 2 paths only — do **not** use `phase0/cds/` or `phase0/features/`):

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j && git pull
python phase0/p0a/56_gap_niche_enrichment.py \
  --predictions phase0/retrieval_phase2/gap_confirm/gap_moe_vs_bc3_predictions.tsv \
  --metadata phase0/cds_phase2/cds_metadata.tsv \
  --f5 phase0/features_phase2/F5.npy \
  --cds-ids phase0/cds_phase2/cds_metadata.tsv \
  --diamond-per-query phase0/diamond_phase2/confirm/diamond_per_query.tsv \
  --panel phase0/data/phase2_panel_genomes.tsv
```

Reviewer pre-LRC fixes (2026-07-21): paths corrected; entropy arm gated on primary Q1 only; Q4 phenotypes derived from DIAMOND per-query (see `2026-07-21_gap_phenotype_derivation_addendum.md`).
---

## 6. Fuller story: proposed next-phase task map

The two workstreams above answer *whether a multi-genome MoE-rescue niche exists* and *whether entropy justifies a new view*. Below is a fuller program that turns that into a reviewer-ready narrative (still fail-closed; no product lock without sealed tips).

```mermaid
flowchart TD
  A[A_Niche_quant_MoE_only_vs_Neither]
  B[B_Entropy_weighted_if_gated]
  C[C_Case_studies_and_harm]
  D[D_Calibrated_MoE_on_gaps_policy]
  E[E_Phase1C_vs_Phase2_niche_compare]
  F[F_Product_decision_tree]

  A --> C
  A --> D
  A -.->|if Q1 Pass| B
  C --> F
  D --> F
  B --> F
  E --> A
```

### Tier 0 — Immediate (already scaffolded)
1. **Run Workstream A on LRC** → emit ≤3 hypotheses or stop.  
2. **Only if gated:** tip + GPU re-extract for `F7_entropy_weighted` vs BC3 under leave-genus · hard.

### Tier 1 — Make the niche legible (recommended next; cheap–medium)
These deepen *where MoE helps when both fail* without reopening G1.

| ID | Task | Why it strengthens the story | Approx effort |
|----|------|------------------------------|---------------|
| **C1** | **MoE-rescue case studies** (≤20 MoE-only + ≤20 Neither + ≤20 Comp-only) with top-k neighbors, AA identity, Pfam, gap phenotype | Turns enrichment tables into biological examples reviewers can inspect; mirrors Phase 1C win/harm case-study spirit | 1–2 d |
| **C2** | **Harm analysis on gaps** — among composition-*correct* gaps, how often MoE is wrong (Comp-only); cost of inserting MoE before BC3 | Answers “even if niche exists, is a MoE-first gap arm net harmful?” | 0.5–1 d |
| **C3** | **Per-genome rescue map** — rescue rate + Q1–Q4 drivers by confirmation genome | Shows whether niche is multi-genome or one-genome dominated (Q5 made visual) | <0.5 d (mostly plotting) |
| **C4** | **Gap-phenotype × rescue crosstab** (Q4 as primary storytelling figure) | Links MoE help to *why* DIAMOND failed (no-hit vs bitscore vs mask shortfall) | <0.5 d |

### Tier 2 — Policy without claiming Pass (medium)
| ID | Task | Why | Gate |
|----|------|-----|------|
| **D1** | **Calibrated MoE-on-gaps policy (dev only)** — train a simple gate (e.g. low entropy ∧ multi-domain ∧ phenotype) to decide when to trust MoE vs abstain/BC3 on composition-fail candidates | Converts “niche exists” into a measurable selective policy: precision of MoE calls among triggered genes × coverage of composition-fail gaps | Dev genomes only; sealed confirm tip required before any Pass language |
| **D2** | **Oracle upper bound** — accuracy if an oracle always picked MoE when MoE-only and BC3 when Comp-only | Shows ceiling of *any* routing-vs-composition selector; frames how much D1 can hope to recover | Cheap from existing TSV |
| **D3** | **Stack simulation** — DIAMOND Pass genes + (BC3 vs selective MoE) on gaps; report precision–coverage vs DIAMOND→BC3 | Puts niche in product units without locking the stack | Confirm only after tip |

### Tier 3 — Cross-phase consistency (cheap; high reviewer value)
| ID | Task | Why |
|----|------|-----|
| **E1** | **Phase 1C win/harm niches vs Phase 2 gap rescues** — do the same covariates (entropy, multi-domain, length) that marked MoE wins in Phase 1C also mark MoE-only on confirmation gaps? | Tests whether the niche is a stable biological signal or panel/gap-rule artifact |
| **E2** | **Remote-identity stratum slice** — rescue rate among hard-remote gaps only | Aligns niche claim with the project’s remote-identity honesty standard |

### Tier 4 — Only if A finds a multi-genome niche (optional science forks)
| ID | Task | Why | Do not do if |
|----|------|-----|--------------|
| **B** | Entropy-weighted re-extract (already tipped) | Representation matches Q1 mechanism | A says no entropy signal |
| **F1** | Sealed niche confirmation tip (new MoE view or same `F7_pca20` under covariate filter) | Required before any “MoE helps here” product claim | A stop decision |
| **F2** | Protein-LM / GO-hidden on the *same* composition-fail gap subset as external reference | Separates “routing niche” from “any better embedding helps here” | Resource-limited; keep labeled as external reference |

### Explicitly out of scope for this phase
- Reopening G1/G2 or new PCA rank sweeps  
- Declaring DIAMOND→MoE→BC3 Pass from exploratory enrichment  
- Fishing beyond Q1–Q5 covariates  
- Substituting `F7_entropy_weighted` into the failed confirmation gap gate without a new tip  

---

## 7. Decision tree for the reviewer

```
Run A on LRC
  ├─ no multi-genome rescue niche
  │    → STOP MoE-on-gaps as annotator arm
  │    → Product story: DIAMOND selective + BC3 (optional GO-hidden later)
  │    → MoE contribution: negative result + routing geometry science (already reported)
  │
  └─ ≤3 multi-genome hypotheses
       ├─ Q1 entropy supports low-entropy rescues?
       │    yes → open B (entropy-weighted arm) + C1/C2 case studies + harm
       │    no  → skip B; still do C1/C2/D2; hypothesize domain/length/phenotype niches
       │
       └─ After case studies + oracle (D2)
            ├─ oracle lift small / harm large → niche is real but not product-useful
            └─ oracle lift material → tip D1 selective policy → sealed confirm → then F
```

---

## 8. Suggested narrative for talks / manuscripts

1. **Homology first:** DIAMOND covers most genes at high precision.  
2. **Composition is the strong gap baseline:** MoE trails on gaps overall.  
3. **Honest residual question:** among gaps where composition *also* fails, does routing MoE ever rescue function?  
4. **This phase:** preregistered enrichment of MoE-only vs Neither (+ specificity vs Comp-only).  
5. **If yes:** quantify, case-study, and test a *selective* MoE gate — never a blanket MoE gap fallback.  
6. **If no:** close the MoE-annotator chapter cleanly; keep MoE as a representation-science result (organism/GC-dominated routing, not function).

---

## 9. Ask of the reviewer

1. Confirm **primary contrast = MoE-only vs Neither** as the correct operationalization of “MoE helps when DIAMOND and composition fail.”  
2. Approve **Tier 1 (C1–C4)** as the immediate follow-on after LRC enrichment, with **D2 oracle** before any policy tip.  
3. Keep **Workstream B gated** on Q1 (primary) as currently written.  
4. Optional: prioritize **E1 Phase1C↔Phase2 niche compare** if you want cross-phase consistency in the same review cycle.

---

## 10. File index (send with this note)

| File | Purpose |
|------|---------|
| `team_reviews/2026-07-20_gap_niche_quantification_prereg.md` | Locked RQ + covariates |
| `team_reviews/2026-07-20_gap_niche_hypotheses.md` | Hypothesis slots / LRC run commands |
| `team_reviews/2026-07-20_entropy_weighted_representation_arm_tip.md` | Gated representation arm |
| `phase0/p0a/56_gap_niche_enrichment.py` | Analyzer |
| `phase0/tests/test_gap_niche_enrichment.py` | Synthetic tests (passing) |
| `phase0/reports/gap_niche_enrichment.md` | Current live status (`data_unavailable`) |
| **This file** | Reviewer-facing summary + fuller task story |
