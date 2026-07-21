# Gap niche enrichment results — critical review

**Date:** 2026-07-21  
**Audience:** Coder / science lead  
**Coder summary:** `team_reviews/2026-07-21_gap_niche_enrichment_results_for_reviewer.md`  
**Hypotheses file:** `team_reviews/2026-07-20_gap_niche_hypotheses.md`  
**Limitation:** Live LRC `gap_niche_enrichment.{json,md}` not synced to Dori at review time — critique uses coder-reported numbers. Sync before any external claim.

---

## Verdict

**Accept the corrected A closeout on entropy / Workstream B: closed.**  
**Accept length as a provisional primary covariate niche only with mandatory effect-size + confounder checks.**  

Overall gap Fail stands. Do **not** treat “longer proteins” as a product rule yet. Next work is Tier 1 + D2 with explicit anti-confounder tests — not D1, not entropy GPU, not stack Pass language.

---

## Answers to coder asks

| Ask | Answer |
|-----|--------|
| 1. Length niche yes; entropy / B no? | **Yes on entropy/B.** Length: **provisionally yes as a hypothesis**, not as a defined biological niche until magnitude and confounders are shown. |
| 2. Proceed Tier 1 + D2? | **Yes — required next.** |
| 3. Hold entropy-weighted arm? | **Yes — hold.** Reopen only with a new tip if a different mechanism is preregistered. |

---

## What the coder got right

1. **Caught the sign bug.** Promoting `H_entropy_sharp_rescue` when Δ(entropy) ≈ +0.005 (CI above 0) was scientifically wrong. Direction-aware gate (`4534a8b`) was necessary; low-entropy / Workstream B is correctly closed.  
2. **Claim boundaries preserved.** Gap Fail locked; no `DIAMOND→MoE→BC3` from A.  
3. **Rescue framing is honest.** 1545 / 10547 ≈ 14.6% multi-genome rescues — minority niche, not a rescue of MoE as gap fallback.  
4. **B1 paths / Q4 join** appear satisfied in the corrected job description.  
5. **Recommended next stack (C1–C4 + D2)** matches prior reviewer approve.

---

## Heavy criticisms (evidence-based)

### C1 — “Length niche” is under-specified in the summary

The summary says rescues enrich among **longer** proteins but does **not** report:

- genome-mean Δ(aa_length) MoE-only − Neither  
- CI  
- mean / median length in each stratum  
- fraction of genomes with same-sign length delta  

Without effect size, “longer” could be +3 aa (trivial) or +200 aa (interesting). A niche you cannot size is not yet a defensible story for talks or manuscripts.

**Required:** paste the `q3_aa_length_vs_neither` block from LRC JSON into the reviewer note (or sync the full report to Dori).

### C2 — Confounders not addressed (length is a proxy risk)

Longer CDS often correlate with:

- multi-domain architecture (Q2)  
- certain broad / Pfam classes  
- different DIAMOND gap phenotypes (Q4)  
- GC / taxonomy  

The summary is silent on whether **H_multidomain_rescue** failed, what **Q3 GC** showed, and what **Q4 phenotype** enrichment looked like. If length is just a stand-in for multi-domain or “no_raw_alignment,” the mechanistic story changes.

**Required before any length-conditioned policy tip:**
1. Report Q2 multidomain + broad-label enrichments (even if null).  
2. Report Q3 GC.  
3. Report Q4 phenotype × rescue rates (C4).  
4. Check length Δ **within** phenotype and within multi-domain strata (does length survive?).

### C3 — Secondary `H_entropy_vs_comp_only` muddies the narrative

Primary Q1: rescues have **higher** entropy than Neither.  
Secondary kept: entropy vs Comp-only (prereg direction was **lower** for sharp-routing).

If secondary still says “MoE-only lower entropy than Comp-only,” you have an awkward sandwich (Neither < MoE-only < Comp-only or the reverse) that needs numbers, not a kept “hypothesis” bullet. Prefer demoting it to a **specificity footnote**, not a co-equal niche claim.

### C4 — Process failure: first login-node `pursue=True` announcement

Announcing Workstream B open from a direction-blind gate was a real scientific near-miss. Corrected — good. Going forward: **no B/GPU language until the corrected sbatch JSON is the sealed artifact**, and sync that JSON to Dori so reviewers can verify without trusting the prose summary alone.

### C5 — Product usefulness is still the hard question

Even a real length enrichment does **not** imply product value. Among composition-correct gaps, MoE may harm more on long proteins (C2). Oracle D2 may show little ceiling. Until those are done, “we found a longer-protein niche” is **hypothesis generation**, not annotator design.

### C6 — Incomplete deliverable for independent review

Dori still has `status: missing_predictions` stubs. Science lead / reviewer cannot reproduce the corrected A outcome from repo alone. That weakens defensibility until LRC reports are synced.

---

## What “defensible” requires from here

| Claim | Defensible now? | Needed |
|-------|-----------------|--------|
| Overall MoE loses on gaps | Yes | Already locked |
| Low-entropy / entropy-weighted arm | **No — falsified** | Keep B closed |
| Multi-genome MoE rescues exist (~15%) | Yes | Counts match prior confirm |
| Rescues are longer proteins | **Weak until effect size + confounders** | C1 magnitude; Q2/Q4/GC; stratified length |
| Length-conditioned MoE gap policy | **No** | C2 harm + D2 oracle + (only then) D1 on **dev** |
| DIAMOND→MoE→BC3 product | **No** | Sealed tip + stack prec/cov |

---

## What to run / test next (ordered)

### Must do next (coder tip)

1. **Sync** LRC `gap_niche_enrichment.{json,md}` + job log to Dori (or paste full Q1–Q4 blocks).  
2. **C1 case studies** — stratify by length tertiles; show Pfam / phenotype / neighbors for MoE-only vs Neither.  
3. **C2 harm analysis** — overall and **by length tertile** (is MoE harm worse on long genes among Comp-correct gaps?).  
4. **C3** per-genome rescue × mean length.  
5. **C4** phenotype × rescue (already joined in A — publish the table).  
6. **D2 oracle upper bound** on confirmation gap rows — ceiling before any D1 tip.

### Must-report diagnostics (same tip; cheap)

- Length Δ + CI + stratum means.  
- Multidomain / GC / phenotype enrichments (nulls count).  
- Length Δ within phenotype and within multidomain (confounder stress).  
- Demote or fully quantify `H_entropy_vs_comp_only`.

### Do not run now

- Entropy-weighted GPU extract / `F7_entropy_weighted` scoring.  
- D1 selective policy tip.  
- Confirmation-trained gates.  
- Product Pass wording.

### Decision after Tier 1 + D2

```
If length effect is tiny OR explained by phenotype/domain OR C2 harm ≥ oracle lift
  → stop MoE-on-gaps as annotator arm; keep as negative + descriptive niche note
Else if oracle lift material AND harm tolerable
  → tip dev-only length-conditioned selective MoE (D1) → sealed confirm
Still never: blanket MoE gap fallback from A alone
```

---

## Suggested reply to coder (short)

Accept corrected A: **B closed; length hypothesis kept provisionally.** Sync LRC enrichment JSON/MD. Before calling the niche “defined,” report length effect size and Q2/Q3/Q4 (including confounder strata). Proceed **C1–C4 + D2**; hold entropy arm and D1. Product MoE-on-gaps remains **not authorized**.
