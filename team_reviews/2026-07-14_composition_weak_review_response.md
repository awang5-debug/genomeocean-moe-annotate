# Response — Composition-weak BC3 stress-test review (2026-07-14)

**Review:** `team_reviews/2026-07-14_composition_weak_bc3_stress_tests.md`  
**Coder stance:** Accept as **Phase 1B design** with light objections; implement A+C fully, scaffold B.

---

## Evaluation

| Element | Stance | Note |
|---------|--------|------|
| Motivation (Phase 1 does not answer niches) | **Accept** | Correct; this is path **B**, not a Phase 1 rematch |
| Stay on 20 genomes | **Accept** | Mandatory |
| Locked F7 mean (pooling exploratory) | **Accept** | Avoids best-of-N multiplicity |
| Regime A remote family via max same-family AA id | **Accept** | Distinct from full-pool `very_hard` broad (as review states) |
| ≤40% id default + 30/50 sensitivity | **Accept** | Win at 40 only |
| Regime B fragment MoE re-extract | **Accept with cost caveat** | Required for fairness; BC3-only on fragments without MoE extract is **invalid** as confirmatory — prep BC3 + windows first, GPU extract before B win call |
| Regime C hypo ∩ HMMER family | **Accept** | Cheap reuse of family retrieval |
| hit@10 primary + precision/MRR secondary | **Accept** | Matches prior review response |
| Pass on A primary for confirmatory | **Accept** | Multiplicity discipline |
| n_scored ≥ 500 | **Accept** | Soft power floor; waiver logged if underpowered |
| HMMER as ceiling on C | **Accept as non-win** | Do not score MoE “vs HMMER” as Pass |
| Silent P0-B on niche win | **Reject / forbid** | Review already forbids — we enforce in decision script |

**Objections / tightenings**

1. **Regime B before GPU extract:** Do not claim MoE fragment results until `F7_frag{L}` exists. Prep script builds windows + BC3 only.
2. **MMseqs %id ≠ true global alignment id:** Document that easy-search pident is the operational definition of `max_same_family_aa_id` (acceptable for this panel).
3. **Secondary metrics closeout already shipping** (`27_*`) — reuse patterns; do not fork a third precision definition.

---

## Implemented

| Path | Role |
|------|------|
| `phase0/reports/phase1b_composition_weak_preregistration.md` | Locked text |
| `08_retrieval.py --query-ids-file` | Restrict queries to a slice |
| `30_build_remote_family_slice.py` | Regime A slice + id histogram |
| `31_build_hypo_evidenced_slice.py` | Regime C slice |
| `32_build_short_fragments.py` | Regime B windows + BC3_frag vectors |
| `33_composition_weak_eval_summary.py` | Paired hit/precision/MRR report |
| `34_composition_weak_decision.py` | Pass/partial/fail vs §7 |
| `submit/p0a/run_composition_weak_ac.sh` | LRC A+C chain |
| `submit/p0a/run_composition_weak_b_prep.sh` | LRC B prep (no MoE GPU yet) |
| `phase0/tests/test_composition_weak_slices.py` | Unit tests |

---

## LRC order

1. Science-lead OK on prereg (or dated amend).  
2. `sbatch submit/p0a/run_composition_weak_ac.sh`  
3. Inspect n_scored; only then schedule fragment MoE extract + B eval.  
4. `34_composition_weak_decision.py` → decision md.  
5. **No P0-B** from a single niche without new lock.
