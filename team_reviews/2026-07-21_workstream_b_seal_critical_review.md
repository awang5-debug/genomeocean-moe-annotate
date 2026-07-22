# Workstream B seal — critical review

**Date:** 2026-07-21  
**Responds to:** `team_reviews/2026-07-21_workstream_b_seal_for_reviewer.md`  
**Artifacts checked:** `team_reviews/artifacts/phase2_diamond_bc3_confirm.{json,md}`  
**Science-lead goal (applied harshly):** MoE fails overall as a stack filler, but may still have **complementary value** where DIAMOND and composition both fail — find and characterize those niches without inventing a product Pass.

---

## Verdict

| Layer | Judgment |
|-------|----------|
| **`DIAMOND_BC3` confirmation Pass (broad prec–cov + calibration)** | **Accept** — numbers verify; gate met |
| **Seal as “MoE research closed / Phase 2 done”** | **Reject** — overstates scope |
| **Coder next-step order** | **Reject as written** — buries MoE complementarity under packaging |

**Overall: accept-with-fixes.** Ship the product stack Pass. Do **not** treat B as the end of the MoE niche program.

---

## Number verification (spot-check)

| Claim | JSON | Match |
|-------|------|:-----:|
| DIAMOND_only prec / cov | 0.9843 / 0.8498 | ✓ |
| DIAMOND_BC3 prec / cov | 0.9125 / **0.99997** (seal says 1.000) | ✓ (prefer ≈1.00) |
| Δcov / Δprec | +0.150 / −0.072 | ✓ |
| Targets 0.85 / 0.20 | met | ✓ |
| stitch diamond / bc3_fill / abstain | 107661 / 19023 / 4 | ✓ |
| calibration_sha256 `365aa510…` | present | ✓ |
| `moe_arm_authorized` | false | ✓ |
| remote / family | empty (`n_eligible=0`) | ✓ |

**Implied BC3-fill precision** (not in seal; should be):  
\((115595 - 105973) / 19023 ≈ **0.506** — composition on gaps is ~coin-flip relative to DIAMOND’s ~0.98. Overall stack prec 0.912 is **DIAMOND-carried**.

---

## What to accept (product)

1. Confirmatory **Pass** for literal `DIAMOND_BC3` under preregistered broad precision–coverage with development calibration bound.  
2. `DIAMOND_only` also Passes — stack is a **coverage** product, not a rescue of failing DIAMOND. Keep selective-only as the high-precision option.  
3. MoE correctly **out of the default stack**; no reopen from partial A or niche enrichments; no D1 / entropy GPU / panel chase.

B successfully answers: *Is the MoE-closeout product slogan an artifact?* **Yes.**

---

## Heavy criticisms (relative to MoE niche goal)

### C1 — Next steps bury the residual science question (main failure)

Coder priority: accept B → **E packaging** → family → optional hidden / protein-LM.

That is correct for **shipping DIAMOND_BC3**. It is **wrong** if the overarching goal is still: *show where MoE helps when DIAMOND and composition fail.*

Sealed niche facts already on the table:

| Fact | Product reading | Niche reading |
|------|-----------------|---------------|
| MoE-only **1545** vs Comp-only **4081** (~2.6:1) | No MoE-before-BC3 | Help exists but is outnumbered |
| Rescue rate among composition-fail gaps ~**14.6%** | Minority | Non-zero complementarity |
| Oracle lift ~**+7 pp** | Ceiling too small for default policy | Upper bound on perfect MoE insertion |
| Length / phenotype / broad-label enrichments | No shipping rule | Descriptive, **broad-MV–conditional** |
| MoE-only Jaccard vs hit@10 ≈ **0.075** | — | Prior niche story is metric-fragile |

**Closing MoE as default gap filler was right. Declaring the complementarity program finished was not.** The seal’s next-step table has **zero** MoE-rescue / niche workstream.

### C2 — “MoE stays closed” conflates product and science

Acceptable: *MoE closed as default gap filler / `DIAMOND_MoE_BC3` not authorized.*  
Overclaim: *MoE stays closed* (reads as research done).

Hidden (RQ3), protein-LM ceiling, family-complete A, and a **concordant-rescue** niche dossier remain open under fail-closed rules.

### C3 — Remote-identity empty: Pass OK, “complete seal” not OK

Parent prereg: remote-identity strata **reported for all arms**. Seal waives emptiness as supporting. Fine for **broad-gate Pass**; **not** fine for external methods packaging without a join or an explicit tip amending “may be null.”

### C4 — Missing gap-fill stratum soft-pedals the trade

Reporting only pooled 0.912 hides that ~19k BC3 fills are ~**51%** precise. Required in the seal MD/JSON for honesty.

### C5 — Niche goal needs a new tipped definition of “value”

“MoE is valuable” cannot mean “beats BC3 on all gaps” (falsified) or “D1 length tip” (stopped). It must mean something like:

- Among **DIAMOND fail ∩ BC3 fail**, MoE is correct on a **reproducible, multi-def** subset (broad ∩ hit@10 and/or family when ready), **and**  
- That subset has identifiable structure **and**  
- Any policy would need precision/harm gates that absolute 1545 vs 4081 currently fail.

Until that tip exists, “find niches” work risks recycling broad-only enrichments the Jaccard result already undermined.

---

## Answers to coder asks

| Ask | Answer |
|-----|--------|
| Accept B Pass / `DIAMOND_BC3`? | **Yes**, with C3–C4 fixes in packaging. |
| Require remote-identity / family before Pass? | **No** for Pass. **Yes** before calling the seal “complete” for E/external share. |
| Next = E packaging? | **Only after** (or in parallel with) a tipped MoE complementarity track if the lead goal still holds. |

---

## Revised next steps (MoE niche goal; Fail intact)

| Pri | Action | Allowed claim |
|-----|--------|----------------|
| **1** | Accept B Pass; add BC3-fill stratum prec (~0.51); scope “MoE closed” = **default filler** | Product |
| **2** | Tip **MoE complementarity dossier** (not product): MoE-only vs Neither; help/harm; **concordant** rescues (broad ∩ hit@10 ± precision@10); Q2 multidomain join; remote slice of rescues; explicit non-Pass | Shows / suggests niche |
| **3** | Phase2 family labels → finish A (all four defs) | Strengthen Fail language only if complete |
| **4** | Remote-identity join on DIAMOND/stack preds | Supporting; packaging hygiene |
| **5** | Workstream C — GO hidden vs BC3 on gaps | Mechanism / RQ3 |
| **6** | Workstream D — protein-LM reference | External ceiling |
| **7** | Workstream E — single decision package | Pass + negatives + complementarity |

### Still forbidden

Entropy GPU · length D1 · panel expansion · MoE product Pass from niches · metric cherry-pick · putting MoE inside `DIAMOND_BC3` · treating incomplete A as all-def Fail strengthened.

---

## Lockable product language (accept)

> On Phase 2 confirmation, **`DIAMOND_BC3`** meets the preregistered broad precision–coverage gate (prec ≈ 0.912, cov ≈ 1.00; targets 0.85 / 0.20) with bound development calibration. Selective DIAMOND alone is higher precision / lower coverage (≈0.984 / 0.85). MoE is **not** authorized as the default gap filler.

## Required science language (add)

> MoE trails composition on formal gaps under completed Workstream A definitions. Absolute Comp-only harm exceeds MoE-only help (~4081 vs ~1545). A minority of composition-fail gaps are MoE rescues (~15%); their covariate story is **broad-definition–conditional** (low overlap with hit@10 MoE-only). **Complementary niche characterization remains an open, non-product research question** under a new tip — not a reopen of `DIAMOND_MoE_BC3`.

---

## One-line for science lead

> **Accept `DIAMOND_BC3` Pass**; reject “MoE done.” Next science tip should be a **concordant MoE-rescue complementarity dossier**, not only packaging.
