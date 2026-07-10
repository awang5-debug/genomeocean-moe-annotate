# Phase 0 Closeout — Critical Review

**Date:** 2026-07-09  
**Reviewer:** Independent read-only review (Cursor `/reviewer` workflow)  
**Scope:** LRC Phase 0 closeout chain (jobs `23810041`–`23810044`), commit `9c28d1870cc00a717e585764f9d13926505e107b`  
**LRC path:** `/global/scratch/users/awang5/genomeocean-moe-j`  
**Supersedes (partially):** `team_reviews/2026-07-09_moe_phase0_scientific_review.md` — that review predates hybrid closeout; this document incorporates closeout results.

**Evidence sources (verified against codebase + user-supplied LRC output):**

| Artifact | Role |
|----------|------|
| `phase0/reports/phase0_milestone_signoff.md` | Auto-generated product decision |
| `phase0/reports/hybrid_f7_bc3_reviewer_diagnostics.md` | Paired hybrid vs BC3_aa |
| `phase0/reports/stratified_broad_retrieval.md` | Per-label F7 vs BC3_aa |
| `phase0/p0a/24_phase0_milestone_signoff.py` | Sign-off decision logic |
| `phase0/p0a/08_retrieval.py` | Hybrid fusion implementation |
| `phase0/p0a/22_stratified_broad_retrieval.py` | Stratified analysis |
| `submit/p0a/run_phase0_closeout.sh` | Closeout job chain |

---

## Executive summary

All four closeout SLURM jobs **completed successfully** (hybrid sweeps, post-rigorous reporting, validation, backup). The engineering work is a clear improvement: automated diagnostics, hybrid eval with per-query output, stratified label analysis, and a milestone sign-off artifact.

**Scientifically, the closeout confirms prior negative results and does not establish a fusion win:**

| Comparison | leave_genus \| hard broad@10 | Paired test (primary endpoint) |
|------------|------------------------------|--------------------------------|
| F7 vs BC3_aa | 0.7612 vs 0.8532 (−9.2 pp) | Decisive loss (from prior diagnostics) |
| F9 vs F7 | 0.7452 vs 0.7612 (−1.6 pp) | Decisive loss (from prior diagnostics) |
| **F7+BC3_aa hybrid vs BC3_aa** | **0.8558 vs 0.8532 (+0.3 pp aggregate)** | **Not significant:** Δ=+0.0026, 95% CI [−0.0061, +0.0109], p=0.557 |

**Critical finding:** `phase0_milestone_signoff.md` declares **“Fusion path — prototype hybrid annotator”** based solely on aggregate hybrid > BC3_aa. That contradicts the sign-off’s own stated primary endpoint (paired bootstrap CI / sign test) and the hybrid diagnostics file produced in the same closeout chain.

**Reviewer verdict:**

- **Closeout pipeline:** successful and should be kept.
- **Pooled MoE routing (F7, F9):** valid negative result — unchanged.
- **Hybrid fusion:** **exploratory / inconclusive** — not defensible as a product win.
- **Stratified F7 vs BC3_aa:** 3 wins / 23 losses among evaluable strata — weak, uncorrected for multiplicity; does not rescue pooled or hybrid claims.
- **Milestone sign-off logic:** **must be patched** before external share.

---

## LRC job verification

User-reported `sacct` output (2026-07-09):

| Job ID | Name | State | Elapsed |
|--------|------|-------|---------|
| 23810041 | p0a_hybrid_sw | COMPLETED | 7:18 |
| 23810042 | p0a_post_rig | COMPLETED | 1:16 |
| 23810043 | p0a_validate_p0 | COMPLETED | 0:06 |
| 23810044 | p0a_closeout_bak | COMPLETED | 0:53 |

Chain matches `submit/p0a/run_phase0_closeout.sh`: hybrid → post-rigorous → validation → backup.

---

## Recorded metrics (cross-checked)

Numbers below are from user-supplied LRC `cat` output and are internally consistent.

### Milestone sign-off table (`leave_genus | broad | hard`, n = 5,063)

| Comparison | Values | Reported Δ | Arithmetic check |
|------------|--------|------------|------------------|
| F7 vs BC3_aa | 0.7612 vs 0.8532 | −9.2 pp | (0.7612−0.8532)×100 = −9.20 pp ✓ |
| F9 vs F7 | 0.7452 vs 0.7612 | −1.6 pp | −1.60 pp ✓ |
| Hybrid vs BC3_aa | 0.8558 vs 0.8532 | +0.3 pp | +0.26 pp → rounds to 0.3 pp in sign-off ✓ |

Note: sign-off rounds to one decimal place (`:.1f` in `24_phase0_milestone_signoff.py`).

### Paired hybrid vs BC3_aa (`hybrid_f7_bc3_reviewer_diagnostics.md`)

| split | identity | n | Δ | 95% CI | wins/losses/ties | p(sign) |
|-------|----------|--:|--:|--------|------------------:|--------:|
| leave_genus | hard | 5063 | +0.0026 | [−0.0061, +0.0109] | 252/239/4572 | 0.5574 |
| leave_genus | very_hard | 5063 | +0.0057 | [−0.0036, +0.0144] | 273/244/4546 | 0.2022 |
| random | hard | 6392 | −0.0023 | [−0.0095, +0.0053] | 287/302/5803 | 0.5365 |
| random | very_hard | 6392 | −0.0013 | [−0.0088, +0.0064] | 301/309/5782 | 0.746 |

**Interpretation:** On the pre-registered primary setting (`leave_genus | hard`), the hybrid gain is **0.26 pp with CI spanning zero**. Wins and losses among non-tied queries are nearly balanced (252 vs 239). **This is not a statistically supported improvement.**

At `very_hard`, the point estimate is slightly larger (+0.57 pp) but CI still includes zero (p = 0.20).

On `random` split, hybrid is **at or below** BC3_aa — no general retrieval gain.

### Stratified F7 vs BC3_aa (`stratified_broad_retrieval.md` tail)

- **F7 > BC3_aa:** 3 strata  
- **BC3_aa > F7:** 23 strata  
- **Total evaluable strata:** 26 (consistent with ~13 broad labels × 2 identity settings, min_queries = 50)

F7-winning strata (user-reported):

- `very_hard | defense-system-associated`
- `hard | dna-replication-repair-recombination-related`
- `very_hard | dna-replication-repair-recombination-related`

BC3_aa wins the complementary `hard | defense-system-associated` stratum (listed under BC3_aa wins). So defense-system is **not** a stable F7 win across identity settings.

Report decision text: **“Partial support”** — reviewer assessment: **too strong** given 3/26 win rate and no multiplicity correction.

---

## Blocking issue: milestone sign-off overclaims fusion

### What the code does

`phase0/p0a/24_phase0_milestone_signoff.py` sets:

```python
hybrid_support = (
    hyb_lg is not None and bc3_lg is not None and hyb_lg > bc3_lg
)
```

If `hybrid_support` is true, the product decision is **always** “Fusion path” — even when F7 and F9 are negative:

```python
if hybrid_support:
    lines.append("- **Fusion path:** F7+BC3_aa beats BC3_aa on primary endpoint → ...")
elif routing_negative and (f9_negative or f9_lg is None):
    lines.append("- **Pooled routing negative:** ...")
```

### What the code does **not** do

1. **Does not read** `hybrid_f7_bc3_reviewer_diagnostics.md` (or any paired CI / p-value).
2. **Does not read** `--f1f7-diag`, `--f9-diag`, or `--stratified-md` for decisions — those paths appear only under “Linked artifacts”.
3. **Does not require** CI lower bound > 0 or p < 0.05 despite listing paired tests as the primary endpoint in the markdown header.

### Contradiction in the same closeout run

| Document | Fusion conclusion |
|----------|-------------------|
| `phase0_milestone_signoff.md` | **supports fusion** (+0.3 pp aggregate) |
| `hybrid_f7_bc3_reviewer_diagnostics.md` | **inconclusive** (CI includes zero, p = 0.56) |

This is a **logic bug / design flaw**, not a data disagreement. The diagnostics are correct; the sign-off script applies a weaker criterion.

### Recommended fix (coder)

In `24_phase0_milestone_signoff.py`:

1. Parse paired hybrid row for `leave_genus | hard` from diagnostics TSV or markdown, **or** call shared logic from `20_f9_reviewer_diagnostics.py`.
2. Set `hybrid_support = (ci_lo > 0)` or `(p_sign < 0.05 and delta > 0)` — pre-register which.
3. If aggregate hybrid > BC3_aa but paired test inconclusive, emit a third state: **“exploratory fusion signal — not confirmatory.”**
4. When stratified shows BC3_aa > F7 in 23/26 strata, **do not** emit “Fusion path” without hybrid stratum-level evidence.

Add a unit test with fixture metrics where aggregate delta > 0 but CI crosses zero → sign-off must **not** say “supports fusion”.

---

## Hybrid fusion: design weaknesses

### Implementation (`08_retrieval.py`)

Fusion is **unweighted mean of per-view cosine similarity matrices**, each view standardized separately:

```python
def fused_similarity_matrix(...):
    """Mean standardized cosine similarity across views."""
    ...
    fused = np.mean(sims, axis=0)
```

| Weakness | Implication |
|----------|-------------|
| Equal weight (50/50) | No tuning; F7 noise averaged with strong BC3_aa signal |
| No validation-set weight search | Cannot claim optimal fusion |
| Not category-conditional | Stratified F7 wins do not trigger different fusion weights |
| Same kNN pipeline otherwise | Fair comparison, but fusion method is a minimal baseline |

This is acceptable for **Phase 0 exploratory** work, but **not sufficient** to justify a product pivot on +0.26 pp.

### Length-bin pattern (hybrid diagnostics, user data)

Hybrid vs BC3_aa on `leave_genus | hard`:

| bp_bin | n | Δ (hybrid − BC3_aa) |
|--------|--:|--------------------:|
| 0–300 | 277 | +0.0108 |
| 301–900 | 2324 | +0.0034 |
| 901–100000 | 2462 | negative in full table |

Aggregate +0.26 pp is **not uniform**. The largest relative gaps are in the **smallest bin** (short CDS), where both methods perform worst. Do not interpret as robust biological signal without replication and paired stratum tests.

### Cross-run control pairing

Post-rigorous script correctly passes `--control-per-query` from `moe_hard_identity_per_query.tsv` when comparing hybrid per-query to BC3_aa (`run_moe_post_rigorous.sh` lines 127–145). This is good practice.

**Residual risk:** hybrid and hard-identity eval are separate runs; pairing assumes identical query sets and exclusion logic. Provenance is partially tracked; sign-off should note cross-run pairing when reporting deltas.

---

## Stratified analysis: strengths and weaknesses

### Strengths (code-verified)

`22_stratified_broad_retrieval.py`:

- Documents claim, H0, and decision rules in module docstring.
- Always excludes `NON_EVAL_LABELS` = `{mixed-ambiguous, hypothetical-uncharacterized}` via `exclude = set(args.exclude_label) | set(NON_EVAL_LABELS)`.
- Filter audit table (rows removed by split, identity, view, label).
- Provenance: `computed_utc`, `code_commit`, `input_sha256`.
- Second pass in closeout excludes both ambiguous buckets explicitly → `stratified_broad_defined.md`.

### Weaknesses

| Issue | Detail |
|-------|--------|
| **Multiple comparisons** | ~26 strata without Bonferroni/FDR; 3 F7 wins expected by chance at α≈0.05 |
| **No paired test within stratum** | Compares aggregate rates only; small deltas unvalidated query-level |
| **Hybrid not stratified** | Closeout stratified script uses `F7,F2,BC3_aa` only — no `HYBRID_F7_BC3_aa` |
| **Label quality** | Rule-based `broad_label` from GFF/product heuristics; sparse Pfam/InterPro on this corpus |
| **“Partial support” wording** | Code emits partial support if **any** F7 win (`if f7_wins:`); 3/26 should be framed as **exploratory** |
| **Milestone ignores stratified outcome** | `--stratified-md` not parsed; fusion decision unaffected by 23 BC3_aa wins |

### Null hypothesis status

Stratified H0: *“MoE does not beat BC3_aa in any evaluable stratum with adequate n.”*

**F7 beats BC3_aa in 3/26 strata** → H0 rejected narrowly in a frequentist sense, but **without multiplicity control and with pooled hybrid inconclusive**, this does **not** support a category-conditional product claim.

---

## What remains robust (unchanged by closeout)

These conclusions were already well-supported and are **not overturned**:

1. **BC3_aa beats F7** by ~9 pp on `leave_genus | hard` with paired CI entirely below zero (prior `f1f7_reviewer_diagnostics.md`).
2. **F9 does not beat F7** (−1.6 pp on primary endpoint; prior F9 hard diagnostics).
3. **F7 is best among F1–F7** on easy `random|medium`, but margin over F2 is +0.0005 — negligible.
4. **End-to-end pipeline works** — extract, merge, eval, annotator, closeout chain.

---

## Data and benchmark weaknesses (structural)

These limit generalizability regardless of code quality:

| Limitation | Impact |
|------------|--------|
| **20 genomes** (18 bacteria + 2 archaea) | Cross-genus within panel ≠ broad bacterial generalization |
| **Coarse rule-based broad labels** | Composition-correlated categories; ambiguous buckets large even after exclusion |
| **Single MoE checkpoint** | Routing features not ablated across checkpoints |
| **retrieval@10 metric** | Any-of-top-10 hit; hybrid vs BC3_aa has **~90% ties** (4572/5063) — small discordant set drives deltas |
| **Strong composition baseline** | BC3_aa may be near ceiling for this label set; MoE routing has less headroom |
| **No traditional/family labels yet** | Broad buckets weak proxy for annotator product quality |
| **No abstain / confidence** | Ambiguous classes dominate; annotator may over-commit |

---

## Documentation gaps (post-closeout)

| Document | Status |
|----------|--------|
| `phase0/reports/phase0_milestone_signoff.md` | Generated — **fusion overclaimed** |
| `phase0/reports/hybrid_f7_bc3_reviewer_diagnostics.md` | Correct — shows inconclusive fusion |
| `phase0/reports/team_status_report.md` | Partially updated (F9 negative) but still lists hybrid as **“remaining decisive check”** — **stale after closeout** |
| `team_reviews/2026-07-09_moe_phase0_scientific_review.md` | Pre-closeout; hybrid/stratified marked “must run” — now run |

Coder should update team report with closeout results and **corrected fusion language**.

---

## What the coder did well

- Implemented closeout chain (`run_phase0_closeout.sh`) with job ID logging.
- Hybrid sweeps with per-query output for paired tests.
- `--control-per-query` for hybrid vs BC3_aa pairing across eval runs.
- `--secondary-view F2` for F7 vs F2 paired block in F1–F7 diagnostics.
- `--fail-on-empty` on diagnostics and stratified scripts.
- Stratified analysis with filter audit and provenance.
- Integration test in `phase0/tests/test_stratified_retrieval.py`.
- Removed silent diagnostic failure (`|| true`) in prior pass (per sign-off triage notes).

---

## Required improvements (prioritized)

### P0 — Before any external share

| # | Task | File(s) |
|---|------|---------|
| 1 | Fix sign-off to use **paired hybrid CI**, not aggregate-only | `phase0/p0a/24_phase0_milestone_signoff.py` |
| 2 | Regenerate sign-off on LRC after patch | `bash submit/p0a/run_moe_post_rigorous.sh` |
| 3 | Update team status report: closeout complete, fusion **inconclusive** | `phase0/reports/team_status_report.md` |
| 4 | Add unit test: aggregate + / paired CI − → no “supports fusion” | `phase0/tests/` |

### P1 — Scientific completeness

| # | Task | Rationale |
|---|------|-----------|
| 5 | Extend stratified script to include `HYBRID_F7_BC3_aa` | Fusion claims need stratum-level support, not only pooled |
| 6 | Per-stratum paired tests or bootstrap CIs for F7 vs BC3_aa in top strata | Validate 3 F7 wins are not noise |
| 7 | Weighted fusion sweep (α·F7 + (1−α)·BC3_aa); select α on random only, test once on leave_genus | Pre-registered fusion exploration |
| 8 | Paste F7 vs F2 paired section into team report | Closeout generates §2b in `f1f7_reviewer_diagnostics.md` — confirm significance |

### P2 — Product / Phase 1

| # | Task | Rationale |
|---|------|-----------|
| 9 | BC3_aa annotator v2 with abstain on ambiguous labels | Accuracy path when MoE routing loses |
| 10 | Traditional / family labels when LRC tools ready | Finer ground truth |
| 11 | Scale genomes only after pre-specified signal | Avoid scaling negative results |
| 12 | Sync reports to Dori; keep `.npy` on scratch | Git review without large binaries |

---

## Corrected product decision (reviewer recommendation)

Replace current milestone “Fusion path” with:

> **Phase 0 closeout complete (commit `9c28d187`).**  
> - **Pooled MoE routing (F7, F9):** negative vs BC3_aa on `leave_genus | hard/very_hard`.  
> - **F7+BC3_aa hybrid:** +0.26 pp aggregate on `leave_genus | hard`, **not statistically significant** (95% CI [−0.61, +1.09] pp, p = 0.56). **Do not ship hybrid as validated win.**  
> - **Stratified F7 vs BC3_aa:** 3/26 strata favor F7 — exploratory only; inspect defense-system and DNA-repair labels with paired tests before any conditional product.  
> - **Ship:** (1) F7 MoE pipeline as **method demo** with documented limitations; (2) **BC3_aa-forward annotator** for accuracy; (3) **defer hybrid annotator** until confirmatory paired test or pre-specified stratum wins.

---

## Commands for coder verification on LRC

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j

# Milestone (currently overclaims)
cat phase0/reports/phase0_milestone_signoff.md

# Paired hybrid (authoritative for fusion claim)
cat phase0/reports/hybrid_f7_bc3_reviewer_diagnostics.md

# F7 vs F2 paired (closeout adds §2b)
grep -A 10 "2b) Paired F7 vs F2" phase0/reports/f1f7_reviewer_diagnostics.md

# Stratified (both ambiguous buckets excluded in defined pass)
cat phase0/reports/stratified_broad_defined.md

# Validation audit (job 23810043)
cat phase0/reports/validation_report.md

# After patching sign-off logic
bash submit/p0a/run_moe_post_rigorous.sh
```

---

## Share recommendation

| Audience | Recommendation |
|----------|----------------|
| Internal team | **Share with this review attached**; downgrade fusion language immediately |
| External / publication | **Hold** until sign-off patch merged and regenerated |
| “MoE beats composition” | **Do not claim** |
| “Hybrid validated” | **Do not claim** — paired CI includes zero |
| “Phase 0 pipeline + negative routing result” | **Safe to claim** |

---

## Relation to prior review

`team_reviews/2026-07-09_moe_phase0_scientific_review.md` recommended hybrid and stratified analyses as **Phase B** before closing. Those experiments **have now been run**. This document records that:

- Phase B **completed successfully** as engineering.
- Phase B **did not** produce a confirmatory fusion win.
- The automated sign-off **overstates** the hybrid result relative to paired diagnostics.

---

*Review based on LRC closeout output (jobs 23810041–23810044, 2026-07-09T22:45Z) and codebase at commit `9c28d187`. Re-run review after sign-off patch and team report update.*
