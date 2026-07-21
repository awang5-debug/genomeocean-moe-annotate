# MoE gap niche — formal closeout (for reviewer)

**Date:** 2026-07-21 (amended after results critical review)  
**Branch:** `retrieval-based-pipeline-awang`  
**LRC job (claimed):** 24176061  
**Critical review:** `team_reviews/2026-07-21_gap_niche_tier1_d2_results_critical_review.md`  
**Provenance status:** **SEALED on Dori** — `team_reviews/artifacts/gap_niche_*` + `p0a_gap_tier1_d2_24176061.out` synced 2026-07-21 (verified: counts 6792/1545/4081/9002; length Δ≈+35.3; oracle_lift≈0.072; B pursue=false; `a_snapshot_source=in_memory`)

---

## Executive decision (accept)

| Decision | Status |
|----------|--------|
| MoE-on-gaps as annotator arm | **CLOSED** |
| D1 selective MoE-on-gaps tip | **No** |
| Workstream B / entropy-weighted GPU | **Closed** (wrong-sign entropy vs Neither) |
| Product Pass (`DIAMOND→MoE→BC3` etc.) | **No** |
| Shipping length-conditioned MoE rule | **No** |

**Product path going forward:** **DIAMOND selective (call/abstain) + composition (`BC3_aa`) on gaps.**  
Do not expand the panel to chase MoE rescues.

*Science decision stands on sealed contingency counts. Length/tertile/phenotype effect sizes below are verified against synced JSON.*

---

## Provenance blocker (must fix before sealing this note as evidence)

| Path on Dori | Current state |
|--------------|---------------|
| `team_reviews/artifacts/` | README only — **JSON/MD missing** |
| `phase0/reports/gap_niche_enrichment.*` | `missing_predictions` stubs |
| Job log `p0a_gap_tier1_d2_24176061.out` | Absent on Dori |

**Sync is blocking for provenance**, not optional. Until then: accept the **stop decision**; do **not** treat coder-reported +35 aa / tertile tables as sealed project truth.

### LRC → Dori sync (run on LRC)

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j
scp team_reviews/artifacts/gap_niche_enrichment.json \
    team_reviews/artifacts/gap_niche_enrichment.md \
    team_reviews/artifacts/gap_niche_tier1_d2.json \
    team_reviews/artifacts/gap_niche_tier1_d2.md \
    phase0/logs/p0a_gap_tier1_d2_24176061.out \
    awang5@jgi-interactive05.jgi.lbl.gov:/clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j/team_reviews/artifacts/
```

Dori interactive login: `ssh awang5@jgi-interactive05.jgi.lbl.gov`
After sync, commit `team_reviews/artifacts/` on Dori and this file becomes the sealed closeout record.

---

## Why stop — absolute help / harm (commensurate)

Disagreement on confirmation DIAMOND gaps (n = **21420**):

| Stratum | n | Share of gaps |
|---------|--:|-------------:|
| Both correct | 6792 | 0.317 |
| **MoE-only (help vs always-BC3)** | **1545** | **0.072** |
| **Comp-only (harm if MoE replaces BC3)** | **4081** | **0.191** |
| Neither | 9002 | 0.420 |

| Frame | Value |
|-------|------:|
| Harm : help | **4081 : 1545 ≈ 2.6 : 1** |
| Net (always-MoE − always-BC3) | **−2536** (−0.118 of gaps) |
| Oracle ceiling vs always-BC3 | **+1545** genes = **+0.072** |
| Always-BC3 correct rate | ≈ 0.508 |
| Always-MoE correct rate | ≈ 0.389 |
| MoE rescue rate among composition-fail gaps | 1545 / 10547 ≈ **0.146** |

**Reading:** Any non-oracle MoE insertion on gaps faces ~2.6× more composition-unique wins than MoE-unique wins. A perfect oracle only buys ~7 pp over always-BC3. That alone justifies **stop** — without comparing conditional harm rates to lift.

*(Prior slide “harm 0.36 ≫ lift 0.07” mixed denominators; withdrawn as primary math. Conditional C2 rates remain descriptive only.)*

---

## Workstream B (entropy) — closed

- MoE-only − Neither routing entropy Δ ≈ **+0.005** (CI above 0)  
- Sharp / low-entropy story **falsified**  
- `pursue_entropy_weighted_arm: false` — do not tip entropy-weighted GPU extract  

Secondary entropy vs Comp-only remains a footnote only.

---

## Length — not a general niche (descriptive / phenotype-localized)

**Do not** ship “prefer MoE on long proteins.”

If LRC numbers survive sync:

- Overall Δ(aa_length) MoE-only − Neither ≈ **+35 aa** (means ~377 vs ~288; CI claimed to exclude 0) — **not tiny**, but  
- Signal appears **concentrated in `postmask_shortfall`**, not a uniform length effect across phenotypes  
- **Q2 multidomain was empty / untested** on this metadata — cannot claim independence from domain architecture  
- Length is **not a routing safety signal**: claimed short-tertile MoE harm ~**0.50**, long ~**0.36**, mid ~**0.31** (safest band is mid, not long)

**Honest label:** phenotype-localized association (mainly postmask shortfall); multidomain untested; **not** a general length niche and **not** a policy covariate.

---

## Formal closeout statement

> On the Phase 2 confirmation panel, frozen MoE routing does not beat amino-acid composition on DIAMOND gap genes overall. MoE-only rescues exist (~15% of composition-fail gaps) but are outnumbered by Comp-only wins (~2.6:1). Workstream B (entropy-weighted representations) is closed. No selective MoE-on-gaps policy (D1) will be tipped. The coverage-aware product path is **DIAMOND selective annotation with composition fallback on gaps**.

---

## Explicitly out of scope going forward (this phase)

- D1 / length-gated MoE  
- Entropy GPU / reopen B  
- Panel expansion to chase MoE-only rescues  
- Product Pass language for MoE gap stacks  

---

## Asks of reviewer

1. Accept **stop / no D1 / B closed** under absolute help/harm (1545 vs 4081).  
2. Accept length as **phenotype-localized / descriptive only** (not a shipping niche).  
3. Confirm this file + `team_reviews/artifacts/gap_niche_*` + job log as the **sealed** Tier 1+D2 closeout.

---

## File index

| File | Role |
|------|------|
| **This file** | Decision + corrected stop math + sync blocker |
| `2026-07-21_gap_niche_tier1_d2_results_critical_review.md` | Reviewer critique |
| `team_reviews/artifacts/gap_niche_*` | **Must sync** — sealed numbers |
| `team_reviews/artifacts/p0a_gap_tier1_d2_24176061.out` | **Must sync** — job log |
