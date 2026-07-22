# Concordant rescue tip + scripts — critical review

**Date:** 2026-07-21  
**Responds to:** `team_reviews/2026-07-21_concordant_rescue_for_reviewer.md`  
**Also reviewed:** tip `2026-07-21_moe_complementarity_concordant_rescue_tip.md`; `67_moe_concordant_rescue_dossier.py`; submit script; tests; updated B seal artifacts  
**Parent critique:** `2026-07-21_workstream_b_seal_critical_review.md`

---

## Verdict

| Ask | Answer |
|-----|--------|
| 1. Accept B seal honesty (BC3-fill ~0.51) + “MoE = not default filler”? | **Yes** |
| 2. Accept `R_concordant` = MoE-only(broad) ∩ MoE-only(hit) vs Neither(broad)? | **Yes as primary**, with **mandatory control amendment** below |
| 3. Accept Q1–Q5 + floors + entropy-all-tertiles / unweighted? | **Yes**, with small wording/power fixes |
| 4. Tip / LRC authorize? | **Authorize LRC after A1–A3 patches** (or tip amendments in dossier README if code lands same cycle) |
| 5. Accept dossier as complementarity (non-Pass) after LRC? | **Deferred** until artifact sync |

**Overall: approve-with-fixes.** Direction matches the MoE niche goal without reopening product. Scripts/tests are largely fail-closed. Do **not** treat a powered niche as MoE Pass.

---

## 1. B seal honesty — accept

Verified in `team_reviews/artifacts/phase2_diamond_bc3_confirm.*`:

- BC3-fill stratum: **n=19023, correct=9622, prec≈0.506**  
- `external_packaging_complete=False` (remote empty)  
- Claim boundary: MoE **not** default filler; complementarity remains open non-product science  

C3–C4 from the B critical review are satisfied for packaging honesty. Pass still stands.

---

## 2. Tip / value definition — mostly right; one control hole

### What is strong

- Value = **concordant** rescue, not broad-MV–only after Jaccard ≈ 0.075.  
- Primary contrast vs **Neither** (composition-fail control), not vs Comp-only.  
- Multi-def reporting (broad / hit / precision); family incomplete explicit.  
- `R_triple` / `R_broad_only` split prevents selling fragile residuals.  
- Non-Pass / no entropy GPU / no D1 / unweighted primary / purity supporting-only.  
- Power floors (`n≥50`, level `n≥20`, ≥2 genomes) with `underpowered_*` allowed.

### A1 — Neither control is asymmetric (amend)

**Locked now:**  
`R_concordant` = MoE-only(broad) ∩ MoE-only(hit)  
vs **Neither(broad only)**.

So the positive set is multi-def; the control set is single-def. Genes that are Neither on broad but MoE-correct on hit@10 remain in the control pool. That dilutes / confuses “definitions that agree.”

**Required supporting contrast (report always; do not replace primary without tip):**

```text
Neither_concordant = Neither(broad_mv_k10) ∩ Neither(hit_at_10)
Secondary contrast: R_concordant vs Neither_concordant
```

If secondary nullifies Q1–Q5 signals that primary shows, label niches **control-fragile**.

### A2 — Concordant N estimate in reviewer note is wrong

Coder: “Jaccard ≈ 0.075 × 1545 ⇒ ~100.”  
Jaccard is |A∩B|/|A∪B|, not |A∩B|/|A|.

From sealed sensitivity counts (1545 broad MoE-only, 1422 hit MoE-only, J≈0.075):

\[
|A∩B| ≈ J(|A|+|B|)/(1+J) ≈ **~208**
\]

So floors (`≥50`) likely **bind as powered**, not underpowered — unless intersection is smaller than this approximation (exact IDs only on LRC). Fix the prose; do not plan as if n≈100.

### A3 — Help/harm must highlight concordant scale

Absolute broad help/harm (1545 vs 4081) stays. Also report:

- `n(R_concordant)` vs `n(Comp-only broad)` ≈ **~208 vs 4081** (~20:1 harm:help if ~208)  

That strengthens “non-product” and blocks any soft D1 temptation after a pretty niche plot.

---

## 3. Script review (`67` + submit + tests)

### Solid

- Reuses sealed preds + per-query hit/prec; path preflight; artifact sync.  
- Forces `product_pass_authorized=false`, `pursue_entropy_weighted_arm=false`.  
- Entropy tertiles on **all** levels; note blocks low-only filter.  
- Tests: BC3-fill stratum, seal completeness, concordant/power/non-Pass, underpowered, CLI (5 passed locally).  
- Submit banner and forbidden list match tip.

### Criticisms / must-fix before trusting LRC prose

| ID | Issue | Fix |
|----|-------|-----|
| **S1** | No `Neither_concordant` contrast | Implement A1; emit both enrichments |
| **S2** | Reuses `decide_hypotheses` from `56` (built for full composition-fail universe) | Gate: if `status != powered`, force `hypotheses=[]` / decision=`underpowered_stop`; never let hyp IDs read as product. Prefer dossier-local decision text. |
| **S3** | Q2 multidomain still empty on Phase2 metadata | Report `q2_multidomain.status=incomplete` explicitly in MD (not silent Δ=0) |
| **S4** | MD omits Q4 phenotype table / R_triple rates / Neither_concordant | Expand `render_md` for reviewer-facing completeness |
| **S5** | Tip file already `TIPPED` / `Tip: AW` before this review | Process smell only; content can still be amended; LRC OK after A1–A3 |

Non-blocking: genus from metadata may be sparse; Q5 genus = supporting only (already).

---

## 4. Answers to coder asks (tight)

1. **B honesty** — Accept.  
2. **`R_concordant` definition** — Accept primary; **add Neither_concordant secondary**.  
3. **Q1–Q5 / floors / entropy rules** — Accept; fix N estimate; force underpowered hyp silence (S2).  
4. **LRC** — Yes after S1–S3 (S4 can land with results).  
5. **Post-LRC accept** — Separate review; expect `product_pass_authorized=false` and no Pass language even if niches look pretty.

---

## 5. What this does / does not do for the MoE niche goal

**Does:** Moves niche science onto **multi-def rescues** (addresses Jaccard fragility); keeps product Fail; answers “where MoE helps when both fail” more honestly than broad-only Fig9.

**Does not:** Prove MoE is product-valuable; authorize stack insertion; replace family-complete A; replace hidden / protein-LM arms.

If LRC finds no multi-genome concordant niche (or underpowered), that is a **successful negative** for complementarity under the tipped definition — package it, do not widen ∩ post hoc.

---

## 6. Ordered next steps

1. Coder: patch `67` for **Neither_concordant** secondary + underpowered hyp gate + Q2 incomplete wording + richer MD.  
2. Fix reviewer-note N estimate (~208 not ~100).  
3. LRC: `sbatch submit/p0a/run_moe_concordant_rescue_dossier.sh` → sync artifacts.  
4. Reviewer: accept/reject niche claims from dossier only (non-Pass).  
5. Parallel (unchanged): Phase2 family labels; remote join for seal completeness; later C/D/E.

### Still forbidden

`DIAMOND_MoE_BC3` · MoE Pass from niches · D1 · entropy GPU · panel expansion · low-entropy-only primary · cherry-picking a single metric after peeking.

---

## Suggested tip amendment line

```text
Amend: also report R_concordant vs Neither(broad)∩Neither(hit);
concordant help/harm vs Comp-only; underpowered => no niche hyp IDs;
expected |R_concordant| ~200 (not Jaccard×1545).
LRC authorized after 67 patch.
```
