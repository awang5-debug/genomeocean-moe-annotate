# Composition-weak LRC results — Critical Review

**Date:** 2026-07-14  
**Reviewer:** Independent scientific review (for coder + science lead)  
**LRC path:** `/global/scratch/users/awang5/genomeocean-moe-j`  
**code_commit (results):** `8028b6e957d4ab08fb7e5e641ca843b7dccba003`  
**Design source:** `team_reviews/2026-07-14_composition_weak_bc3_stress_tests.md`  
**Prereg:** `phase0/reports/phase1b_composition_weak_preregistration.md`  
**Related:** `team_reviews/2026-07-14_phase1_closeout_critical_review.md`

**Evidence (user-pasted LRC artifacts):**

| Artifact | Role |
|----------|------|
| `phase0/reports/composition_weak_decision.md` | Pass/fail gate |
| `phase0/reports/remote_family_eval_summary.md` | Regime A |
| `phase0/reports/hypothetical_evidenced_eval_summary.md` | Regime C |
| `phase0/reports/secondary_retrieval_metrics_broad.md` | Precision@10 / MRR on Phase 0/1 broad pool |
| `phase0/reports/secondary_retrieval_metrics_family.md` | Precision@10 / MRR + shuffle note |
| `phase0/reports/annotator_phase1c_report.md` | L2/L3 precision@coverage |
| `phase0/reports/shuffle_label_baseline_family.md` | Chance floor |
| Code checked | `30_build_remote_family_slice.py`, `31_build_hypo_evidenced_slice.py`, `13_calibrate_annotator.py`, `12_annotate_queries.py`, `28_annotator_phase1c_report.py`, `submit/p0a/run_composition_weak_b_prep.sh` |

---

## Executive summary

Completed composition-weak arms (**A** `remote_family`, **C** `hypothetical_but_evidenced`) are a **clean Fail** for MoE `F7` vs **BC3_aa**. Secondary metrics (precision@10, MRR) and Phase 1C annotator numbers **strengthen** that negative. Regime **B** (short fragments) is **missing / incomplete** — path B is not finished, but Regime A already closes the confirmatory gate under prereg multiplicity.

**Coder takeaway:** Do **not** treat this Fail as a retrieval wire-bug until QC below is done; do **not** scale to P0-B; finish or explicitly abandon B; fix calibration/L3 reporting hygiene.

---

## 1. Results interpretation

| Arm | Result | Read |
|-----|--------|------|
| **A remote_family** (n=3417) | F7 hit@10 **0.0498** vs BC3 **0.2025**; Δ=**−0.1528**, 95% CI [−0.1668, −0.1390] | Even after remote filtering, BC3 stays far ahead |
| A precision@10 / MRR | F7 **0.0064 / 0.0248** vs BC3 **0.0352 / 0.0974** | Density and first-hit rank also favor BC3 |
| **C hypo+HMMER** (n=695) | hit@10 Δ≈**−0.2101**, CI excludes 0 | MoE worse than on A; product-text-weak ≠ MoE win |
| **Secondary broad** (n=5063) | prec@10 **0.28 vs 0.45**; MRR **0.45 vs 0.61**; hit Δ still **−9.2 pp** | Binary hit@10 was *not* hiding a MoE density win |
| **Secondary family** (n=9891) | prec@10 **0.0055 vs 0.0532**; hit **0.0433 vs 0.2570** | Same story at Pfam resolution |
| **Shuffle floor** | family hit@10 ≈ **0.0160** | F7 **0.043** > chance, still **≪** BC3 — weak MoE signal, not noise-only |
| **Annotator 1C** | L2 ≈ **0.58** prec @ **~29%** cov (need ≥0.85 @ ≥0.20); L3 **n_called=0** | Selective prediction does **not** hit prereg targets |

Decision artifact verdict **Fail (no regime met hit@10 win rule)** is appropriate for finished arms. Phase 1 full-pool negatives remain standing. **Do not scale to P0-B** from these results.

---

## 2. Did the codebase screw the data?

**Unlikely for A/C MoE-vs-BC3.** Patterns match Phase 1 (family gap ~20 pp) with tighter CIs and consistent secondary metrics. A swapped-label or inverted-view bug would not usually preserve BC3 ≫ F7 on hit, precision, and MRR together, or place F7 slightly above the shuffle floor.

### Real code / ops issues (fix; do not flip A/C to a MoE win)

#### 2.1 Regime B missing by run design

`submit/p0a/run_composition_weak_b_prep.sh` builds middle windows + `BC3_aa_frag*`; MoE fragment extract + fragment retrieval are still “NEXT (manual / GPU).” Decision correctly marks `short_fragment_600/900` as **missing**. Path B is **incomplete**, not failed on fragment data.

**Coder action:** Either schedule GPU F7_frag extract + fragment retrieval and produce `short_fragment_eval_summary.md`, or science lead dated-abandons B in the decision/prereg addendum.

#### 2.2 Remote slice: missing MMseqs pair → `%id = 0` → looks “remote”

In `30_build_remote_family_slice.py`, `pident.get((qid, tid), 0.0)` treats absent easy-search hits as 0% id. With `--max-seqs` default **300**, a same-family atlas mate may be omitted from the m8; the query can still enter the ≤40% slice while kNN retains that mate.

**Risk:** Slice pollution with poorly searched queries; can **inflate** BC3 if those mates are not truly remote.

**Coder QC (required before arguing pipeline error):**

1. Inspect `phase0/reports/remote_family_id_histogram.tsv` — is the 0–10 bin a large pile of zeros?
2. Optionally re-build slice requiring ≥1 observed same-family m8 hit, or search **same-family subset only**, or raise `max-seqs`.
3. Log fraction of slice rows with `max_same_family_aa_id == 0`.

If the histogram is mostly 20–40% (not zeros), this bias is unlikely to explain a −15 pp MoE loss.

#### 2.3 Calibration JSON is a failed fit, not a calibrated OP

`13_calibrate_annotator.py` / `choose_threshold`: when no purity threshold hits target precision ≥0.85, it leaves `chosen_threshold=0.5` with `achieved_precision_on_calibration = 0.0` and coverage `0.0`. That matches the pasted `calibration.json`.

**Coder action:** Write explicit `fit_status: failed_target` (or `null` threshold) when target unmet; do not imply a working calibrated operating point. Trust the Phase 1C **threshold sweep** in `28_annotator_phase1c_report.py` for product conclusions.

#### 2.4 L3 family `n_called = 0`

In `12_annotate_queries.py` v2, abstain clears `predicted_family_label`; L3 eval also needs a non-empty family vote. Report shows **no** family calls at the deployed OP.

**Coder action:** Diagnose: (a) all abstain on family-eligible rows, (b) empty `vote_family_label` / atlas family coverage, (c) reporting bug in `28_annotator_phase1c_report.py`. Until fixed, treat L3 as **not successfully evaluated**, not as a fair MoE-family-annotator Fail. **L2 numbers remain interpretable.**

---

## 3. Was the experiment design flawed?

| Design choice | Assessment |
|---------------|------------|
| Same 20 genomes | Fine for a **controlled first** niche test; limits how remote homology can get |
| Remote = max same-family AA id ≤ **40%** | **Mild** stress. Composition can still work at 25–40% id. Not a regime where BC3 is *expected* to fall to chance |
| Slice by query remoteness; retrieval still full atlas under `hard` | Correct for “hard queries,” not “only remote neighbors in top-10” |
| Regime C as BC3-stress | **Weak as composition stress.** It is “GFF product uninformative.” BC3 can still use AA geometry — and it did (largest MoE loss). Good *supporting* product niche; bad as primary hope for MoE > BC3 |
| Secondary precision/MRR | Good; they **hurt** MoE further on this panel |
| Shuffle baseline | Good floor; MoE ≠ pure chance on family |
| Incomplete B | Largest open hole: fragments were the regime most likely to actually weaken **BC3** |

**Summary:** Setup is honest and reusable, not cooked for a MoE win. A/C Fail is scientifically credible. Main limitation: A/C barely disable composition; they mostly retarget harder family retrieval where BC3 already dominated in Phase 1.

---

## 4. Action items for the coder

1. **Do not** reopen full-pool F7 vs BC3 or P0-B from these results.  
2. **QC** remote `max_same_family_aa_id` histogram / zero-id fraction; document in `remote_family_eval_summary.md` or a short QC note.  
3. **Finish or abandon Regime B** (GPU F7_frag → retrieval → summary → re-run `34_composition_weak_decision.py`).  
4. **Fix calibration artifact** when target unmet (`fit_status` / null threshold).  
5. **Diagnose L3 n_called=0**; keep L2 1C table as the closed “Produced → measured” annotator record.  
6. Optional sensitivity (exploratory, not confirmatory without addendum): remote threshold **30%** — only if science lead wants a harsher composition stress on the same panel.  
7. Keep secondary precision@10 / MRR as **reported** metrics; do not promote to confirmatory without a new prereg.

---

## 5. Bottom line

| Question | Answer |
|----------|--------|
| MoE niche on A/C? | **No** — Fail under locked win rule |
| Binary hit@10 misleading? | **No** — precision/MRR make the MoE gap worse or consistent |
| Pipeline inverted the comparison? | **Unlikely**; run remote-id QC anyway |
| Experiment design? | Credible Fail; A mild / C not true BC3-stress; **B unfinished** |
| Next science bet | Close or finish B → product reframing (path A) or locked F6/F8 / retrain — not more pooling on the same endpoints |

Frozen **F7 routing does not outperform BC3_aa** on remote-family or hypo+HMMER slices on this panel. Closing the scoreboard (secondary metrics + annotator 1C) confirms that finding rather than softening it.
