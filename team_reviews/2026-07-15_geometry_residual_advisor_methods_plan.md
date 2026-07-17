# Phase 1C / advisor methods — Dimensionality, ablation, residual value

**Date:** 2026-07-15
**Audience:** Coder (implement + run); science lead (lock prereg before confirmatory claims)
**Branch:** `retrieval-based-pipeline-awang`
**Status:** Design / pre-registration draft — **not** a Phase 1 win reopen
**Related:**
- `team_reviews/2026-07-14_phase1_closeout_critical_review.md`
- `team_reviews/2026-07-14_composition_weak_bc3_stress_tests.md`
- `team_reviews/2026-07-14_composition_weak_lrc_results_critical_review.md`
- Junho materials: `team_reviews/junho/` (`ISMB2026_deck.pdf`, `Junho's slides - GenomeOcean_MoE_ppt.pdf`, meeting notes)

---

## 1. Why this document exists

Phase 0–1 and finished composition-weak arms (**A**, **C**) show frozen MoE routing (**F7**) loses to **BC3_aa** on functional retrieval under `leave_genus` · `hard`. That Fail stands.

Advisors / mentors then asked a **different** question: was the readout unfair (high-d cosine, anisotropy, redundant expert dims), and does MoE have **any residual value beyond composition**? Junho already showed routing helps **coarse** structure (ncRNA vs CDS, some islands) with CLR + UMAP + expert ablation + classifiers — not your exact-Pfam kNN annotator claim.

This review locks a **defensible next program**: diagnostics + controlled ablations + dim-matched / residual tests, with the **same metrics language** as Phase 1 (hit@10, precision@10, MRR; recall where multi-label). It does **not** authorize P0-B or more pooling campaigns.

---

## 2. Scientific claims (pre-register before confirmatory jobs)

Write `phase0/reports/phase1c_geometry_residual_preregistration.md` by copying §§2–7 of this file. Science lead initials / date on that file before LRC eval.

### Claim G1 — Geometry / dim (diagnostic → optional confirmatory)

**Claim:** After pre-registered dimensionality handling (PCA and/or block ablation), MoE routing still fails to beat BC3_aa on the locked retrieval endpoint — **or** clears the win rule (unexpected rescue).

**Null:** Dim-matched / ablated MoE ≤ BC3_aa on paired mean Δ (CI_lo ≤ 0 or p(sign) ≥ 0.05).

### Claim G2 — Residual value beyond BC3

**Claim:** MoE features improve label or retrieval prediction **after** accounting for BC3_aa (concat residual probe or residualized features), under the same splits/controls.

**Null:** No pre-registered residual lift (probe ACC/MCC/macro-F1 or retrieval Δ) with locked CV and win rule.

### Non-claims (do not market)

- Unsupervised UMAP/Leiden “looking functional” ≠ annotator Pass.
- Best PCA rank or best ablated block chosen after seeing BC3 gap ≠ confirmatory.
- MoE replacement of composition on full-pool Phase 1 endpoints (already failed).

---

## 3. Evaluation of advisor strategies (what to do / skip)

| Strategy | Verdict | Role in *this* project |
|----------|---------|------------------------|
| **Unsupervised DR (PCA)** | **Do** — primary geometry control | Project F7 (and F2) to **20-d** (match BC3), also 50 / 96 exploratory; re-run retrieval vs BC3 |
| **UMAP / Leiden clustering** | **Do** — **diagnostic only** | Align with Junho; color by Pfam / broad / genus / GC; report AMI / silhouette / median Pfam enrich F1. **Not** a win metric for the annotator |
| **Noise / zero a dimension** | **Do** — as **block** ablation | Prefer layer / expert / F2-vs-F5 blocks over single anonymous coords (interpretable + Junho-causal style) |
| **Drop correlated dims** | **Do lightly** | Within-layer expert softmax is simplex-correlated; prefer **CLR (F2)** + optional correlation prune; don’t invent ad hoc drops post hoc |
| **Sensitivity (which deletion hurts most)** | **Do** — structured ablation table | Rank blocks by Δ retrieval when removed; compare to BC3 |
| **Classification head** | **Do** — small locked probe | Linear / logistic (and optional XGBoost) on BC3, F7, PCA-F7, concat; same leave_genus or leave-one-genome style as Junho, but **CDS labels** (broad / primary Pfam) |
| **Blind UMAP retune until Pfams look good** | **Don’t** | Confounds multiplicity; Junho already showed median Pfam F1 is low on CDS bulk |
| **More mean/tertile pooling as primary** | **Don’t** | Phase 1 already falsified (<1 pp) |
| **P0-B expansion** | **Don’t** from this program | Needs a new prereg after a locked win |

**Named MoE dims do not make DR “unnecessary.”** Softmax blocks sum to 1; layers correlate; mean pooling already collapses tokens. Dimensions are interpretable **and** often redundant or composition-adjacent for fine CDS function (Junho: bulk CDS ↔ lineage/GC).

---

## 4. Dataset and controls (unchanged panel)

| Item | Spec |
|------|------|
| Genomes / CDS | Same **20-genome** P0-A panel (~70k CDS metadata; eligible subset) |
| Features | Existing `F2`, `F7`, `BC3_aa` (and F1/F5 pieces if needed for blocks). **No new GPU extract** unless science lead adds F6/F8 arm |
| Split | Primary `leave_genus`; log `leave_genome` |
| Identity | Primary `hard` (`cluster_70`); also report `very_hard` |
| Labels | `broad` (YAML); `family` = HMMER `family_labels_hmmer.tsv` |
| BC3 | Always scored with **identical** standardize + cosine protocol |

**Log** git commit, N in / N out, and feature dim in every metric sidecar.

---

## 5. Metrics — what to use and why

Keep the Phase 1 **locked language**. Do not invent a new primary without an addendum.

### 5.1 Retrieval (views that change geometry: PCA-F7, ablated F7, etc.)

| Metric | Definition | Why |
|--------|------------|-----|
| **Binary hit@10** | 1 iff ≥1 of top-10 atlas neighbors shares query label | Locked primary comparability to Phase 0/1; “any usable neighbor?” |
| **Precision@10** | (# same-label in top-10) / (≤10) | Density; Phase 1 secondary showed MoE worse than hit@10 alone suggested |
| **MRR / first-hit rank** | Mean reciprocal rank of first correct neighbor | Early vs late hits; code already has `first_hit_rank` |
| **Paired Δ + bootstrap 95% CI + sign test** | Per-query MoE_variant − BC3; CI on **mean Δ** | Fair same-query comparison; win if Δ>0 and CI_lo>0 and p(sign)<0.05 |

**Recall@10 (single-label family/broad):** For one true label, recall@10 ≡ hit@10. Do **not** report a separate “recall@10” that duplicates hit@10 on single-label tasks — it confuses the team.

**Component recall@10:** Only for multidomain / multi-Pfam queries (already defined). Optional reuse if ablation re-uses that query set; not required for G1/G2 primary.

### 5.2 Probes / residual (Claim G2)

| Metric | Why |
|--------|-----|
| **Macro-F1** (primary for multi-class Pfam/broad) | Class imbalance (rare Pfams) |
| **MCC** or accuracy (secondary) | Match Junho / GUE-style reporting where useful |
| **Δ macro-F1: concat(BC3∥MoE) − BC3-only** | Direct “beyond baseline” |
| Coverage / abstain | Only if reusing annotator path; not required for probe |

Use **nested or leave-one-genome / leave_genus-consistent** CV so taxonomy doesn’t leak into the probe. Document the CV scheme in the prereg.

### 5.3 Clustering (diagnostic only)

| Metric | Why |
|--------|-----|
| AMI vs genus / genome | Taxonomy leakage (Junho: routing low AMI, hidden high) |
| AMI or enrichment vs broad / primary Pfam | Crude function |
| Median best-Pfam F1 per cluster + shuffle null | Junho honesty bar (median ~0.022 before) |
| Silhouette in UMAP-k space | Geometry quality, not function |

**No Pass/Fail** of the annotator from clustering alone.

---

## 6. Work packages (scripts to write / extend)

Suggest new numbers under `phase0/p0a/` (next free IDs after ~35). Keep CLI + `--help`; fail fast; record commit.

### WP0 — Hygiene still open (short; do first if not done)

| Task | Script / job |
|------|----------------|
| Confirmatory remote A rebuild | `sbatch submit/p0a/run_composition_weak_rebuild_a.sh` |
| QC paste | `remote_family_slice_qc.md` with `id_source` present |
| Finish or dated-abandon Regime B | GPU F7_frag + retrieval **or** science-lead abandon note in `composition_weak_decision.md` |

These do **not** block WP1 start but should close the Phase 1B book.

### WP1 — Feature geometry transforms (new)

**`36_build_reduced_views.py`** (name flexible)

- Input: F7.npy / F2.npy aligned to metadata
- Fit PCA on **atlas** rows only (or calibration split) — **never** fit PCA on query labels / full pooled data if that leaks
- Write: `F7_pca20.npy`, `F7_pca50.npy`, `F7_pca96.npy`, `F2_pca20.npy`, plus `*.provenance.json` (explained variance, n_fit, commit)
- Optional: within-layer correlation prune → `F2_pruned.npy` (document threshold; exploratory)

### WP2 — Structured MoE ablation (new)

**`37_build_ablated_views.py`**

Pre-register **blocks** (not post-hoc cherry-picks):

| Block ID | Definition |
|----------|------------|
| `F7_no_F5` | F2-only part of F7 (or F2 view) |
| `F7_no_F2` | F5-only part |
| `F7_drop_L0toL3` | Zero early-layer expert dims in F1/F2 recipe then rebuild F7 if applicable |
| `F7_drop_L8toL11` | Zero late layers |
| `F7_noise_layerL` | Add Gaussian noise to one layer’s 8-d block (σ pre-registered, e.g. 0.1 on CLR space) |

Output views consumable by `08_retrieval.py` (`--views …`).

Junho link: analogous to **causal expert mask**, but scored with **retrieval** metrics, not CE.

### WP3 — Retrieval eval on new views (extend existing)

Reuse **`08_retrieval.py`** + **`27_secondary_retrieval_summary.py`** / **`33_composition_weak_eval_summary.py`** patterns:

- Views: `F7`, `F7_pca20`, `F7_pca96`, key ablations, `BC3_aa`
- Labels: `broad` and `family`
- Setting: `leave_genus` · `hard`
- Emit hit@10, precision@10, MRR; paired vs BC3

**`38_geometry_retrieval_summary.md`** — one table: view × label × metrics × paired Δ vs BC3.

### WP4 — Residual / probe beyond BC3 (new)

**`39_probe_beyond_bc3.py`**

- Tasks: predict `broad` and/or `primary_family` (top-N frequent families + “other” if needed for tractable F1)
- Features: BC3 only; F7; F7_pca20; concat(BC3, F7_pca20)
- Model: sklearn `LogisticRegression` (L2); optional XGBoost secondary
- CV: leave-one-genome or stratified by genus matching split policy
- Report macro-F1 ± CI (bootstrap over folds or genomes)
- **Win (G2):** concat macro-F1 − BC3_only > 0 with pre-registered CI rule

Do **not** use query labels to select PCA rank after the fact.

### WP5 — Unsupervised maps (diagnostic; new or thin wrapper)

**`40_routing_umap_leiden_report.py`**

- Junho-like: CLR(F2) or F7 → UMAP → Leiden (fix params in CLI)
- Side-by-side BC3 UMAP
- Color: genus, GC bin, broad, primary Pfam
- Metrics: AMI(genus), AMI(broad), median cluster–Pfam F1 + shuffle null
- Output: `phase0/reports/geometry_umap_leiden.md` + figures under `phase0/reports/figures/geometry/`

**Explicit banner:** diagnostic; not annotator Pass.

### WP6 — Decision memo (new)

**`41_geometry_residual_decision.py`** → `phase0/reports/geometry_residual_decision.md`

| Outcome | Rule |
|---------|------|
| G1 Pass (unexpected) | Pre-declared MoE view (e.g. `F7_pca20`) beats BC3 on leave_genus·hard broad **or** family hit@10 by paired win rule, n≥500 |
| G1 Fail (expected) | No such view; document “geometry did not rescue kNN” |
| G2 Pass | Locked concat probe lifts macro-F1 vs BC3-only under CI rule |
| G2 Fail | No residual lift |
| Product implication | Fail+Fail → prefer reframing (path A) or F6/F8/retrain with new prereg; Pass G2 only → MoE as **sidecar features**, not composition replacement |

---

## 7. Locked primary order (multiplicity)

Confirmatory scan order (do not reorder after seeing results):

1. **G1 primary:** `F7_pca20` vs `BC3_aa`, leave_genus · hard · **broad** hit@10 (paired).
2. Same view · **family** hit@10 (supporting).
3. **G2 primary:** concat(BC3 ∥ F7_pca20) vs BC3-only macro-F1 on broad (or family if broad saturates).
4. Ablation ranking and UMAP = **supporting / diagnostic**.
5. Other PCA ranks (50, 96), noise σ sweeps = exploratory unless addendum locks them **before** run.

---

## 8. Cautions (read before coding)

1. **Do not** claim Phase 1 reversal from UMAP plots or a single ablated view chosen after the fact.
2. **PCA fit leakage:** fit on atlas / calibration only; transform queries; document.
3. **Simplex:** prefer CLR/F2 before PCA on routing probs; don’t PCA raw softmax without noting distortion.
4. **Dim-matched ≠ fair biology:** PCA-20 can remove signal *or* noise; interpret with ablations.
5. **Junho median Pfam F1 ~0.022:** expect clustering diagnostics to look modest on CDS; that is information, not a bug.
6. **Single-label recall = hit@10** — don’t double-count. Use component recall only for multi-Pfam.
7. **Always report precision@10 + MRR** with hit@10 on retrieval WPs (same as secondary closeout).
8. **No P0-B**; no new pooling-primary campaign.
9. **F6/F8 / retrain** out of scope unless science lead adds a dated arm with leakage audit.
10. Composition-weak **B** incomplete ≠ Fail of fragments; don’t casually mix into G1 narrative.
11. Remote A still needs confirmatory rebuild if zero-id QC unresolved — separate from G1.
12. Record **paired CI definition** in report footnotes: CI on mean of per-query Δ; bootstrap resamples queries.

---

## 9. Tests

Extend `phase0/tests/`:

- PCA fit/transform shapes; atlas-only fit doesn’t use query rows.
- Ablation zeros the intended index ranges.
- Retrieval summary refuses views with wrong nrow.
- Probe CV splits don’t put same genome’s CDS in train and test when leave-one-genome.
- Metric: precision@10 unit test on toy neighbors (already desirable from prior review).

Run existing `test_moe_pipeline_integration.py` if feature merge I/O changes.

---

## 10. Suggested LRC order

```text
1. Prereg markdown committed
2. WP1 reduced views (CPU)
3. WP2 ablations (CPU)
4. WP3 retrieval F7_pca* + ablations vs BC3 (CPU; reuse features)
5. WP4 probe beyond BC3 (CPU)
6. WP5 UMAP/Leiden report (CPU; optional parallel with 5)
7. WP6 decision.md
8. (Parallel / anytime) rebuild_a + B decide
```

Preflight: `bash submit/p0a/check_moe_overnight.sh` if overnight queue.

---

## 11. One-page checklist for the coder

- [ ] Prereg file locked with G1/G2 win rules and PCA ranks
- [ ] `36_*` PCA views + provenance
- [ ] `37_*` pre-registered ablation blocks
- [ ] Retrieval: hit@10 + precision@10 + MRR; paired vs BC3; broad + family
- [ ] `39_*` BC3 vs concat probe; macro-F1; no post-hoc rank pick
- [ ] `40_*` UMAP diagnostic banner; AMI + median Pfam F1
- [ ] `41_*` decision memo; no P0-B
- [ ] Cite Junho folder for narrative continuity

---

## 12. Bottom line for the coder

Phase 1 said: **routing kNN does not beat composition** on this annotator task.
This program asks: **was that partly geometry, and is there residual MoE value beside BC3?**

Advisor tools (PCA, ablation/sensitivity, unsupervised maps, small heads) are **in scope as locked diagnostics / residual tests**, aligned with Junho — not as an excuse to soft-pedal the Fail. Metrics stay **hit@10 + precision@10 + MRR** for retrieval and **macro-F1** for probes; don’t invent recall that duplicates hit@10 on single-label problems.

*Science tip for narrative: Junho = coarse functional channel; this repo = product annotator under hard controls. Keep both honest in the team story.*
