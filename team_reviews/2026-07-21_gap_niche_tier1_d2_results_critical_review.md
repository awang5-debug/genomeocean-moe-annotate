# Gap niche Tier 1 + D2 results — critical review + next steps

**Date:** 2026-07-21  
**Responds to:** `team_reviews/2026-07-21_gap_niche_tier1_d2_results_for_reviewer.md`  
**Coder tip (code):** `02371b2`  
**Claimed LRC job:** `24176061`  
**Scope:** Science decision + evidence quality of the Tier 1/D2 closeout

---

## Executive verdict

| Layer | Verdict |
|-------|---------|
| **Product / science decision** (stop MoE-on-gaps; no D1; B closed; length not a shipping niche) | **Accept** — justified even under hard skepticism |
| **Coder summary as sealed Tier 1+D2 record** | **Reject until sync** — artifacts absent on Dori; effect sizes unverifiable |
| **Stop-rule presentation** (“harm 0.36 ≫ oracle lift 0.07”) | **Reject as primary math** — incommensurate quantities; use absolute help/harm |

**One-line for the team:** Close the MoE gap-annotator arm; do **not** treat the markdown summary alone as sealed evidence; reframe the stop on **1545 help vs 4081 harm**, then sync JSON/MD/log.

---

## What the coder got right (keep)

1. **Correct product call.** No D1, no Workstream B, no product Pass, no length-conditioned MoE gap policy.
2. **Overall Fail stays locked.** MoE ≈0.39 vs composition ≈0.51 on confirmation DIAMOND gaps.
3. **B stays closed.** Primary entropy Δ MoE-only − Neither ≈ +0.005 (wrong sign for sharp-routing).
4. **Rescue framing.** 1545 / 10547 ≈ 14.6% — minority niche, not a MoE rescue of gaps.
5. **Direction matches pre-agreed tree.** After Tier 1+D2, stop if length is tiny/explained **or** harm intolerable vs oracle ceiling — they chose stop.

---

## Heavy criticisms (evidence-based)

### C1 — Process breach: “sealed artifacts” are not on Dori (blocking)

Coder points reviewers to:

`team_reviews/artifacts/gap_niche_enrichment.{json,md}`, `gap_niche_tier1_d2.{json,md}`

**Independent check (2026-07-21, Dori repo):**

| Path | State |
|------|--------|
| `team_reviews/artifacts/` | **README only** — no JSON/MD |
| `phase0/reports/gap_niche_enrichment.{json,md}` | Still **`status: missing_predictions`** stubs |
| `phase0/reports/gap_niche_tier1_d2.*` | **Absent** |
| `phase0/logs/p0a_gap_tier1_d2_24176061.out` | **Absent** |

Same failure mode as the A enrichment review: claims cite LRC numbers; Dori cannot verify. Listing sync under “optional follow-ups” is wrong — sync is **blocking for provenance**, optional only for *changing* the science decision.

**Until sync:** accept the **decision under contingency counts**; do **not** seal +35 aa / tertile harms / postmask-within-Δ as project truth from this file alone.

---

### C2 — Stop math compares incommensurate quantities (analytic)

Coder’s decision block:

```text
long-gene harm (0.36) ≥ oracle_lift_vs_bc3 (0.07) → STOP
```

**Definitions (from `62_gap_niche_tier1_d2.py` and locked disagreement counts):**

| Quantity | Definition | Value |
|----------|------------|------:|
| `oracle_lift_vs_bc3` | MoE-only / **all gap genes** | 1545 / 21420 ≈ **0.072** |
| C2 `moe_harm_rate` | Comp-only / (**Both ∪ Comp-only**) | 4081 / 10873 ≈ **0.375** |
| Long tertile harm | Same conditional rate within length tertile | **~0.360** (claimed) |

Different denominators, different meanings. “0.36 ≫ 0.07” **inflates rhetoric**. The pre-agreed rule used this comparison; that does not make it scientifically clean.

**Commensurate absolute framing (checkable from sealed contingency table alone):**

| Frame | n | Rate of all gaps |
|-------|--:|-----------------:|
| Oracle help vs always-BC3 | **1545** | **0.072** |
| Replace-BC3-with-MoE harm | **4081** | **0.191** |
| Net always-MoE − always-BC3 | **−2536** | **−0.118** |
| Harm:help ratio | 4081:1545 | **≈ 2.6:1** |

This justifies **STOP** more cleanly than the 0.36-vs-0.07 slide. Prefer always-BC3 (or DIAMOND-selective + composition) over any MoE gap insertion that is not a perfect oracle — and a perfect oracle only buys ~7 pp.

---

### C3 — Contingency arithmetic (what *is* verifiable)

From coder counts (also consistent with prior gap-confirm disagreement):

| Check | Result |
|-------|--------|
| 6792 + 1545 + 4081 + 9002 | = **21420** ✓ |
| Composition-fail 1545 + 9002 | = **10547** ✓ |
| Rescue 1545 / 10547 | ≈ **0.146** ✓ |
| Always-BC3 (6792+4081)/21420 | ≈ **0.508** ✓ |
| Always-MoE (6792+1545)/21420 | ≈ **0.389** ✓ |
| Oracle lift ≡ MoE-only/n | ≈ **0.072** ✓ |
| Overall C2 harm 4081/(6792+4081) | ≈ **0.375** ✓ |

Core stop decision does **not** depend on unverified +35 aa.

---

### C4 — Length story: “descriptive only” is right for product, soft for mechanism

Coder: Δ ≈ **+35.3 aa**, CI ≈ [14.9, 55.8], means ≈ 377 vs 288; survives mainly in **`postmask_shortfall`**; other phenotypes NS; Q2 multidomain empty; GC null.

**Criticisms:**

1. **+35 aa is not “tiny.”** Stop is driven by **harm/ceiling**, not by trivial length. Do not blur those in talks.
2. **Phenotype-localized association.** If Δ holds mainly in `postmask_shortfall`, this is not a general “longer proteins” niche — say so explicitly.
3. **Q2 empty ≠ Q2 null.** Multidomain untested is a **missing control**, not evidence against multidomain confounding. “Descriptive only” understates: **no general length niche established; confounder panel incomplete.**
4. **Talk risk.** Headline “+35 aa” without stratum *n* and without multidomain invites poster misuse.

**Product language:** descriptive association only — **accept**.  
**Science language:** prefer “phenotype-localized length association; multidomain untested; not a defined niche.”

---

### C5 — Short-tertile harm underplayed

Claimed C2 harm by length tertile:

| Slice | MoE harm rate |
|-------|--------------:|
| Overall | 0.375 |
| Long | 0.360 |
| Mid | 0.311 |
| Short | **0.497** |

Coder anchors the stop on **long** harm (most favorable slice for a length policy). That underplays:

- Short composition-correct gaps have the **worst** MoE harm (~50%).
- Mid is safest; long is not a clear safety band.
- Rescue enrichment toward longer proteins does **not** imply “route MoE to long genes.”

Even before absolute framing, length fails as a **routing safety** signal.

---

### C6 — B closed: accept; do not reopen via subsetting

Entropy Δ ≈ +0.005 vs Neither falsifies low-entropy / sharp-routing. Restricting future evals to “low-entropy CDS only” after this peek would be tip-shopping unless a **new** preregistered selective gate is defined on **dev** with confirmation one-shot metrics. Not authorized by this closeout.

---

## Answers to coder asks

| Ask | Answer |
|-----|--------|
| 1. Accept stop / no D1 under harm ≥ oracle-lift? | **Yes on decision.** Reframe primary justification as **absolute** help/harm (1545 vs 4081), not 0.36 vs 0.07. |
| 2. Accept length as descriptive only? | **Yes for product.** Sharpen science wording: phenotype-localized; Q2 incomplete. |
| 3. Confirm B remains closed? | **Yes.** |
| 4. Treat `team_reviews/artifacts/gap_niche_*` as sealed? | **Not yet** — directory empty on Dori. Seal **after** sync + absolute-help/harm amendment. |

---

## Claim boundaries after this review

| Claim | Defensible now? |
|-------|-----------------|
| Overall MoE loses on confirmation gaps | **Yes** |
| MoE-only rescues ~15% of composition-fail gaps | **Yes** |
| Workstream B / entropy-weighted arm | **Closed** |
| Length-conditioned MoE gap policy / D1 | **No** |
| `DIAMOND→MoE→BC3` product Pass | **No** |
| “MoE rescues are ~+35 aa longer” as sealed fact | **Not until artifact sync** |
| Product: DIAMOND-selective + composition on gaps | **Yes** (reading) |

---

## Ranked next steps

### Blocking (coder) — before any external / poster claim of Tier 1 numbers

1. **Sync from LRC to Dori** into `team_reviews/artifacts/`:
   - `gap_niche_enrichment.json` / `.md`
   - `gap_niche_tier1_d2.json` / `.md`
   - job log `p0a_gap_tier1_d2_24176061.out` (or current job id)
2. Confirm JSON keys: `pursue_entropy_weighted_arm: false`, `d2_oracle`, `c2_harm` (overall + tertiles with **n**), `length_within_phenotype`, `q3_aa_length` Δ/CI/means, `a_snapshot_source` / commit if present.
3. **Amend** `2026-07-21_gap_niche_tier1_d2_results_for_reviewer.md`:
   - Absolute help/harm table (1545 / 4081 / net −2536)
   - Drop “0.36 ≫ 0.07” as primary decision math (may keep as secondary note with explicit definitions)
   - State short > long harm; length not a safety band
   - State length mainly `postmask_shortfall`; Q2 untested

### Immediate (science lead)

4. **Formally close** MoE-as-gap-fallback / selective MoE-on-gaps arm for this Phase 2 panel.  
5. Lock product reading: **DIAMOND-first selective confirm; composition (BC3_aa) on gaps; MoE not in the gap stack.**  
6. Length: at most one cautious sentence in internal notes until artifacts sync; **no** shipping rule.

### Optional (not required to keep stop)

7. Fix Pfam / multidomain join so Q2 is informative (mechanism clarity only).  
8. Richer C1 case studies (neighbors / identity) for talks — narrative only.  
9. Commit synced `team_reviews/artifacts/` once verified.

### Explicitly do **not** do

- Tip D1 selective MoE-on-gaps  
- Entropy-weighted GPU / reopen B  
- Product Pass for any MoE gap stack  
- Expand panel to “get more rescues” as a fix for this stop  
- Subset primary eval to low-entropy CDS without a new prereg + dev/confirm protocol  

---

## Suggested internal closeout text (after sync)

> On Phase 2 confirmation DIAMOND gaps, MoE trails composition (~0.39 vs ~0.51). Among composition-fail gaps, MoE rescues ~15% of genes (1545/10547); these associations include a modest length shift (~+35 aa, mainly in postmask_shortfall phenotypes) but are not low-entropy. Absolute Comp-only harm (4081) exceeds MoE-only help (1545); oracle lift vs always-BC3 is only ~7 pp. **Stop:** no MoE gap fallback, no length tip, no entropy-weighted re-extract. Prefer DIAMOND-selective confirmation with composition on remaining gaps.

---

## File index for follow-up review

| File | Role after sync |
|------|-----------------|
| `team_reviews/artifacts/gap_niche_enrichment.{json,md}` | Workstream A (must exist) |
| `team_reviews/artifacts/gap_niche_tier1_d2.{json,md}` | Tier 1 + D2 (must exist) |
| `team_reviews/2026-07-21_gap_niche_tier1_d2_results_for_reviewer.md` | Coder summary (amend) |
| **This file** | Reviewer critical review + next steps |
