# Phase 1B — Composition-weak (BC3-stress) regimes — pre-registration

**Date:** 2026-07-14  
**Status:** Locked draft for implementation (science lead may amend with dated addendum)  
**Source design:** `team_reviews/2026-07-14_composition_weak_bc3_stress_tests.md`  
**Panel:** P0-A **20 genomes** only. **No P0-B** from a niche win without a new prereg.

---

## Claim

On at least one pre-registered composition-weak regime, **PRIMARY_VIEW = `F7` (mean)** beats **`BC3_aa`** on paired retrieval metrics under `leave_genus` · `hard`.

**Null:** MoE ≤ BC3_aa (CI does not clear the win rule) on every locked regime.

**Primary regime order (multiplicity):** **A** (`remote_family`) → **B@900** → **B@600** → **C** (`hypothetical_but_evidenced`).  
Confirmatory **Pass** requires the win rule on the **pre-declared primary** (Regime A) unless science lead re-locks; other regimes are supporting.

---

## Controls (mandatory)

| Control | Spec |
|---------|------|
| Split | `leave_genus` primary; also log `leave_genome` |
| Identity | `hard` (`cluster_70`) primary; also report `very_hard` |
| Composition | `BC3_aa` (fragment-matched for Regime B) |
| Views | `F7` vs `BC3_aa` only for confirmatory (pooling / other MoE = exploratory) |

---

## Regimes

### A — `remote_family` (primary)

- Label: HMMER `primary_family_label`
- Query slice: family-eligible ∩ `max_same_family_aa_id ≤ 40` after leave_genus · hard same-family atlas mask, with ≥5 same-family atlas neighbors remaining
- Secondary sensitivity (not win): thresholds 30 and 50
- Artifacts: `phase0/reports/remote_family_query_slice.tsv`, `remote_family_eval_summary.md`

### B — `short_fragment_{600,900}` (canonical; **no** `bp` suffix)

Schema docs may say `short_fragment_900bp`; Phase 1B decision / `08 --regime` /
`33` summary filenames **must** use `short_fragment_900` and `short_fragment_600`
(`34_composition_weak_decision.py` aliases `*_bp` → canonical if needed).

- Middle in-frame nt window; MoE features and BC3 recomputed **on the fragment only**; atlas stays full-length CDS
- Primary label: `broad`; secondary: parent HMMER family
- Sanity: full-length F7 vs BC3 on the same parent query set
- Artifacts: `phase0/reports/short_fragment_900_eval_summary.md`, `short_fragment_600_eval_summary.md`

### C — `hypothetical_but_evidenced`

- Query: `broad_label = hypothetical-uncharacterized` ∩ non-empty HMMER primary family (atlas support ≥5)
- Score: HMMER family@10 (not broad)
- Artifacts: `phase0/reports/hypothetical_evidenced_query_slice.tsv`, `hypothetical_evidenced_eval_summary.md`

---

## Metrics

| Role | Metric |
|------|--------|
| **Locked primary** | Binary hit@10; paired MoE−BC3; win if Δ>0 and CI_lo>0 and p(sign)<0.05 |
| **Locked secondary** | Precision@10 (paired), MRR / first-hit rank |
| Extras | A: stratify by id bins; B: 600 vs 900; C: optional HMMER ceiling note |

Do **not** use best-of-N pooling or easy near-id family mates inside Regime A as confirmatory.

---

## Decision (§7)

| Outcome | Rule |
|---------|------|
| Pass (niche) | ≥1 locked regime meets win rule with n_scored≥500 (or logged waiver) |
| Partial | Win only on B or only on A/C — claim that niche only |
| Fail | No win → close path B; path A reframing or F6/F8/retrain |
| Scale | Even on Pass, **no P0-B** without a new prereg |

Decision artifact: `phase0/reports/composition_weak_decision.md`

---

## Out of scope

- Pooling-primary rematch on full-length pool  
- F6/F8 without separate leakage-locked arm  
- Treating exploratory fragment positions or pooling as confirmatory  

---

## LRC entry points

```bash
# Regimes A + C (CPU; needs MMseqs for A)
sbatch submit/p0a/run_composition_weak_ac.sh

# Regime B prep + BC3 fragments (CPU); GPU MoE extract is a separate step
sbatch submit/p0a/run_composition_weak_b_prep.sh
```
