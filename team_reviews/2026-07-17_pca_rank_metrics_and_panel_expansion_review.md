# PCA rank, retrieval metrics, and panel expansion — Reviewer recommendations

**Date:** 2026-07-17
**Audience:** Coder and science lead
**Code reviewed through:** `94d917f` (with hotfix commit `b540951`)
**Scope:** Phase 1C G1/G2/RQ-D/G3 implementation, PCA rank strategy, alternative 20-dimensional representations, retrieval metrics, and whether to expand beyond the 20-genome panel  
**Status:** Recommendations before successful Phase 1C result inspection

## Executive summary

The latest Phase 1C hotfix is substantially stronger:

- historical F7 and leave-genus PCA contracts are now separated correctly;
- artifacts are tied to commits/input hashes;
- G2 supports compatible fold checkpoints/resume;
- scientific preflight is stronger;
- G1 runs hard + very_hard;
- G3 and decision reject stale/incompatible inputs;
- focused tests pass (**23/23** in this review environment).

The current PCA rank design already includes **20, 50, and 96**, not only PCA-20. This is a reasonable initial set:

- **20** is the locked dimension-matched control against BC3_aa;
- **50** is an intermediate sensitivity;
- **96** matches the dimensionality of the original 12×8 router occupancy fingerprint (F2).

Adding PCA-100 beside PCA-96 has little scientific value. If a larger rank is desired, add one meaningfully different exploratory point (e.g. PCA-200) or, preferably, an atlas-only variance rule (e.g. smallest k explaining 90% variance).

For a fixed input matrix, scaling convention, atlas, and exact PCA solver, there is effectively **one PCA-20 subspace** (up to sign or rotations among tied components, which do not materially change distances). Multiple PCA-20 runs are not independent biological alternatives. Meaningful 20-dimensional variants arise only from **different input feature blocks or preprocessing**, such as:

- F2→PCA20 (already present);
- F5→PCA20 (not present);
- F7→PCA20 (present);
- block-balanced F7→PCA20 (not present);
- residualized/confounder-audited F7→PCA20 (diagnostic, not current confirmatory endpoint).

The 20-genome panel is suitable for **method development and paired internal testing**, but is too small and model-organism-heavy for a final claim of general annotation utility or remote homology. Expand only as a separately preregistered, untouched external validation panel after methods are frozen.

---

## 1. Claim being tested

### G1 scientific claim

Does a leakage-safe lower-dimensional representation of frozen MoE routing improve functional retrieval enough to beat BC3_aa under:

```text
leave_genus · hard · broad hit@10
```

### Null

For the locked primary `F7_pca20`, paired MoE−BC3 Δ(hit@10) does not clear:

```text
Δ > 0
CI lower bound > 0
sign-test p < 0.05
n ≥ 500
```

### Alternative explanations that must be checked

- PCA retains GC/taxonomy/length variance rather than functional variance.
- PCA rank 20 discards useful routing signal.
- F5’s 716 dimensions dominate F2’s 96 dimensions despite coordinate standardization.
- post-PCA whitening, not dimension reduction itself, changes retrieval.
- apparent gains are concentrated in a genome, broad class, or identity stratum.
- close homologs or panel composition inflate performance.

---

## 2. Latest code assessment

## What is now good

1. `36_build_reduced_views.py` reconstructs G1 F7 from F2/F5 using leave-genus-atlas scaling.
2. One maximum-rank PCA fit supplies nested ranks, guaranteeing PCA-20/50/96 use the same ordered components.
3. PCA model files save mean, components, EVR, feature order, fit IDs/hashes, and F2/F5 scaler parameters.
4. `37_build_ablated_views.py` validates historical F7 using its real random-atlas build contract.
5. Derived views are checked against code commit, metadata hash, source hashes, dimensions, and fit-row hashes.
6. G2 checkpoints are tied to deterministic manifests and can resume only compatible folds.
7. G3 enforces compatible G1 inputs and reports MRR@10 consistently.
8. Decision synthesis rejects incompatible code revisions/panels.
9. Stage-specific preflight checks the critical APIs and split/data contracts.
10. Current focused test suite passes: **23 tests**.

## Remaining code/method issues

### A. Current PCA retrieval is effectively PCA + whitening

`08_retrieval.py` standardizes every feature coordinate on the endpoint's label-filtered atlas before cosine retrieval. PCA scores have component-specific variances; standardizing them again makes retained PCs unit variance on that retrieval atlas. This is diagonal PC rescaling and is whitening-like, but is not necessarily exact whitening on the original PCA-fit population because the retrieval atlas can be a filtered subset.

Therefore the actual G1 treatment is:

```text
standardize F2/F5
→ PCA-k
→ standardize each retained PC (whitening-like)
→ L2 normalize
→ cosine kNN
```

This may be useful for anisotropy, but it is not merely “retain the top k variance directions.” It gives lower-variance retained PCs equal scale to PC1.

**Required documentation:** Rename/describe the current method as `PCA-k + atlas PC standardization` (or whitening-like PCA retrieval).

**Recommended secondary comparison:** variance-preserving PCA scores followed by L2/cosine **without** post-PCA coordinate standardization. This requires an explicit preprocessing option in `08_retrieval.py`; per-coordinate rescaling in the saved matrix will be canceled by the existing standardization.

Do not replace the locked primary after results. Add this only as a preregistered secondary before successful G1 inspection.

### B. `very_hard` is run but not summarized

The submit job runs both hard and very_hard. `38_geometry_retrieval_summary.py` defaults to `identity=hard` and produces only the hard table.

**Required fix:** Either:

- extend `38` to emit a supporting very_hard section, or
- run `38` twice with separate outputs (`geometry_retrieval_summary.md` primary hard; `geometry_retrieval_very_hard.md` supporting).

Do not claim “hard and very_hard evaluated” when the decision report only surfaces hard.

For both hard and very_hard, also report n queries before/after identity filtering, zero-neighbor exclusions, and counts with 1–9 versus ≥10 post-mask neighbors. Otherwise “hit@10/precision@10” can hide differential neighbor attrition.

### C. G1 uncertainty is CDS-level only

Thousands of CDS from the same genome are correlated. The current CDS bootstrap/sign test is valid for the locked panel’s per-query endpoint but can overstate generalization to new genomes.

**Recommended secondary uncertainty:**

- compute per-genome mean Δ;
- bootstrap genomes (cluster bootstrap);
- report genome-level wins/losses and CI.

Keep the preregistered CDS-paired gate unchanged; add genome-clustered uncertainty as a robustness measure.

### D. G2 is not hard-identity controlled

G2 is strict leave-one-genome supervised CV, but close homologs from other genomes can remain in training. A G2 Pass supports cross-genome supervised residual value, not remote-homology or leave_genus·hard retrieval.

**Recommended sensitivity:** For each held-out genome, directly compute maximum test-to-training amino-acid identity under a stated alignment-coverage rule and exclude training pairs above the threshold. A greedy `cluster_70` ID is only a screening aid; it does not guarantee a strict pairwise identity ceiling. A connected-component split on thresholded pairwise matches is another defensible implementation. This is secondary unless added to the prereg before results.

### E. Expanded rank/view names are duplicated across code

PCA view names are repeated in:

- `36_build_reduced_views.py`;
- submit cleanup;
- geometry-view validation;
- G1 `VIEWS`;
- `38 --focus-views`;
- prereg artifacts;
- tests.

Adding a rank in only one place will create missing/stale-object defects.

**Recommended refactor:** One locked configuration (Python or JSON/YAML) defining:

```text
primary rank
secondary ranks
view IDs
dimensions
preprocessing mode
confirmatory/exploratory role
```

All builders, submit scripts, summaries, and validators should consume it.

---

## 3. Why PCA-20, and should more ranks be tested?

## Why 20 remains useful

PCA-20 is not assumed optimal. It is useful because BC3_aa has 20 dimensions, so it controls one obvious objection:

> Is BC3 winning merely because it is compact while F7 is ~812-dimensional?

PCA-20 creates a dimension-matched MoE comparison.

## Current rank set

| View | Role | Rationale |
|------|------|-----------|
| `F7_pca20` | **Confirmatory primary** | Dimension-matched to BC3 |
| `F7_pca50` | Supporting | Intermediate retention |
| `F7_pca96` | Supporting | Matches original F2 router-fingerprint dimension |
| Full F7 | Existing reference | No PCA |

This already tests whether 20 is too aggressive.

## Should PCA-100 be added?

Not alongside PCA-96: 96 and 100 are nearly the same experiment. Prefer:

1. keep 20, 50, 96; and
2. add one of:
   - PCA-200 (exploratory), or
   - atlas-only `k90` / `k95` (smallest rank explaining 90% / 95% variance).

The variance-threshold rule is unsupervised and does not inspect labels, making it defensible. It must be calculated only from the atlas.

## Decision rule for multiple ranks

Do not choose the best rank after looking and call it confirmatory.

- PCA-20 remains the locked Pass/Fail gate.
- Other ranks characterize sensitivity.
- Report the entire rank-performance curve.
- If a secondary rank looks promising, validate it on a new external panel rather than promoting it post hoc on the same 20 genomes.

---

## 4. Is there more than one PCA-20?

## Same fixed input: essentially no

For fixed:

- rows;
- feature matrix;
- scaling;
- centering;
- exact PCA solver;

the top-20 PCA subspace is determined. Component signs may flip, but cosine/Euclidean relationships are unchanged. If eigenvalues are tied within the retained set, bases may rotate within the same subspace and orthogonal distances are preserved. If a tie crosses the rank-20 boundary, the retained subspace itself can be non-unique; inspect the eigenvalue gap at PC20/21.

Therefore, repeating exact PCA-20 is not useful.

## Different inputs/preprocessing: yes

A 20-dimensional reduction of F2 is not the same as a 20-dimensional reduction of F7:

| Candidate | Question |
|-----------|----------|
| `F2_pca20` (already present) | Can routing occupancy alone compress to 20 useful axes? |
| `F5_pca20` (add secondary) | Can transitions/entropy alone compress to 20 useful axes? |
| `F7_pca20` (present) | Can combined occupancy + transitions compress to 20? |
| `F7_blockbalanced_pca20` (add exploratory) | Does F5 dominate because it has 716 dims vs F2’s 96? |
| `F7_pca20_whitened` vs variance-preserving | Is improvement from dimension reduction or anisotropy correction? |

## Recommended additional PCA-20 variants

Add only two:

1. **`F5_pca20`** — complements existing F2_pca20 and F7_pca20.
2. **`F7_blockbalanced_pca20`** — before PCA, scale the F2 and F5 blocks so each block contributes comparable total squared variance (e.g. divide each standardized block by √block_dimension).

Both are supporting/exploratory. The locked primary remains F7_pca20.

Do not run many seeds of exact PCA. For randomized G2 PCA, keep the fixed seed for confirmatory analysis; seed sensitivity can be exploratory.

---

## 5. PC interpretation / confounder audit

PCA preserves variance, not functional relevance. An advisor’s concern that components represent GC or taxonomy is plausible and should be tested directly.

## New script recommended

`phase0/p0a/43_pca_confounder_diagnostics.py`

### Inputs

- PCA model/scores;
- metadata;
- BC3_aa;
- GC, length, genome/genus;
- broad/Pfam labels.

### Outputs

1. Scree plot and cumulative EVR.
2. k for 80/90/95% EVR.
3. Per-PC correlation with:
   - GC;
   - CDS length;
   - BC3 amino-acid dimensions;
   - codon usage (BC2);
   - optional BC4.
4. Per-PC association with genome/genus:
   - ANOVA/η² or cross-validated prediction;
   - clearly labeled diagnostic.
5. Loadings summarized by:
   - F2 vs F5 total squared loading;
   - F2 layer;
   - F5 transition/entropy group.
6. Association with broad/Pfam only as exploratory diagnostics.

### Interpretation

- Top PCs strongly associated with GC/genome → PCA is retaining composition/taxonomy-associated variance, but this alone does not prove confounding because taxonomy, composition, and function are correlated. Use grouped/conditional analyses where possible.
- Functional association after weak GC/taxonomy association → supports useful routing geometry.
- Weak marginal per-PC broad/Pfam association is negative context, not a falsification: labels may be encoded jointly, nonlinearly, or in distances.

Do not delete PCs based on test-label association and then evaluate on the same queries; that is supervised feature selection/leakage.

---

## 6. Other reducers worth considering

Do not add a large reducer sweep to Phase 1C. If PCA fails, preregister a small follow-up:

| Reducer | Role |
|---------|------|
| Fixed Gaussian random projection (20/96) | Dimension-only control; tests whether PCA directions matter |
| Correlation pruning | Interpretable redundancy removal |
| Sparse PCA | Interpretable combinations of routing dimensions |
| UMAP | Diagnostic clustering/visualization; not primary kNN evidence |
| t-SNE | Visualization only; not retrieval/out-of-sample validation |
| Autoencoder | Separate learned-representation project requiring train/validation controls |

Best minimal follow-up: PCA + random projection + correlation pruning. Avoid choosing the best of many reducers on the same test panel.

---

## 7. Scoring metrics

## Present and appropriate

G1 already reports:

- binary hit@10 (primary);
- precision@10;
- MRR;
- paired Δ;
- bootstrap CI;
- sign test.

G2 reports:

- macro-F1;
- accuracy;
- balanced accuracy;
- MCC;
- per-class precision/recall/F1;
- per-CDS out-of-fold predictions.

G3 reports:

- hit@10;
- precision@10;
- MRR@10;
- post-mask neighbor shortfalls.

## Clarifications

- For one true broad/family label, recall@10 duplicates hit@10; do not add it under a second name.
- Current G1 `rr_first_hit` is global first-hit MRR, not necessarily truncated MRR@10. Label it **MRR**. Optionally add MRR@10 for alignment with G3.

## Additional secondary metrics recommended

1. **nDCG@10** for retrieval: rewards multiple correct neighbors near the top. Define binary relevance explicitly and compute query-specific IDCG from the number of relevant post-exclusion atlas members available.
2. **Macro-by-label hit@10 / precision@10**: prevents frequent broad classes dominating pooled performance. Freeze the label universe/minimum query support and report uncertainty; do not let tiny families dominate an unstable unweighted macro average.
3. **Per-genome metrics** and genome-clustered CI.
4. **Performance by GC / length / family-support bins**.
5. **PCA rank curve** for hit@10, precision@10, MRR, and EVR.

Do not promote secondary metrics to the confirmatory gate after viewing results.

---

## 8. Is the 20-genome panel adequate?

## Good for development

The fixed panel provides:

- a reproducible internal benchmark;
- 18 bacteria + 2 archaea;
- multiple phyla and broad GC range;
- existing HMMER labels, identity clusters, features, and paired outputs;
- direct comparison to all prior Phase 0/1 results.

It is appropriate for method development and debugging.

## Weak for final generalization

Limitations:

- only 20 genomes;
- mostly canonical model organisms;
- few genomes per genus/lineage;
- limited remote-family depth after exclusions;
- labels derived largely from PGAP/HMMER rather than independent experimental function;
- per-CDS confidence intervals do not substitute for many independent genomes;
- possible GenomeOcean pretraining contamination is not fully audited.

An expanded complete/reference-genome panel will still be biased toward cultivated, high-quality bacterial/archaeal assemblies. Claims must remain scoped to that population.

Therefore it is not enough to establish a general annotation product or a remote-homology niche.

## Important correction

Adding diverse genomes does **not** inherently create a setting where BC3 should fail. A larger atlas may improve BC3 and DIAMOND as much as MoE.

Remote homology must be defined by explicit sequence/family constraints, not by selecting taxa where MoE happens to win.

Modern remote-homology evaluations emphasize homology-aware splits and identity below approximately 30–35%, because random/species-only splits can retain close homologs and inflate performance. CAFA-style temporal holdouts are also valuable for function prediction.

---

## 9. Recommended external validation panel

Create a **separate Phase 2 external validation panel** only after Phase 1C methods are frozen.

## Suggested scale

Start with **100–200 complete, high-quality bacterial/archaeal genomes**, rather than immediately scaling to thousands. Predeclare a disjoint reference-atlas/query construction; “external” is otherwise ambiguous.

## Selection rules (pre-register before download)

1. RefSeq representative/reference or similarly high-quality complete assemblies.
2. Cap lineage representation and make primary query genera absent from the reference atlas. If leave-one-genome and leave-genus are both desired as distinct endpoints, include multiple genomes in at least some atlas genera and define both splits explicitly.
3. Stratify across:
   - bacterial/archaeal phyla;
   - GC deciles;
   - genome-size bins;
   - major ecological/lifestyle categories where metadata are reliable.
4. Select genomes independently of target-label support. After selection, apply the preregistered ≥5-atlas-member eligibility rule and report family-support attrition; do not choose genomes because they rescue selected Pfam families.
5. Freeze taxa/accessions before feature extraction.
6. Deduplicate/cluster all CDS for split construction, then compute explicit maximum query-to-atlas pairwise identity with stated alignment coverage. Greedy MMseqs cluster IDs alone do not establish ≤90/70/50/30–35% ceilings.
7. Audit whether assemblies or close homologs may have appeared in GenomeOcean pretraining.

## Labels

Use:

- HMMER Pfam / clan for controlled family/domain endpoints;
- domain architecture for multidomain;
- curated Swiss-Prot EC/GO where natural CDS mappings exist;
- broad PGAP rules only as a secondary coarse endpoint.

HMMER/Pfam may define family truth, or HMMER may be presented as a direct-annotation oracle/reference, but it cannot be both truth generator and an independent baseline for the same endpoint. Comparisons to direct HMMER require independent curated labels.

For a stronger long-term benchmark, consider a CAFA-style temporal validation set using experimentally added GO annotations. Because GenomeOcean consumes DNA, protein targets must be mapped back to natural CDS; do not reverse-translate proteins.

## Frozen preprocessing and atlas/query roles

Primary external validation should:

1. freeze feature definitions, PCA rank, distance, and metrics from Phase 1C;
2. freeze a genus-disjoint external reference-atlas and query accession list before extraction;
3. prevent query rows/labels from influencing scaling, PCA, thresholds, or method choice;
4. use the external reference atlas as the common neighbor database for MoE, BC3, and DIAMOND;
5. preferably apply PCA/scalers frozen from the development panel for the primary transfer test;
6. report atlas-only unsupervised PCA/scaler refitting, if desired, as a separately labeled secondary deployment adaptation.

## Splits

Report separate endpoints:

1. genus-disjoint reference/query;
2. homology-cluster exclusion while retaining same-label reference support;
3. max same-family identity bins:
   - ≤30%;
   - 30–40%;
   - 40–50%;
4. optional held-out phylum, if adequately powered.

Holding out the evaluated Pfam family itself makes same-family hit@10 impossible. If the intended task is family novelty, evaluate a higher-level label such as Pfam clan instead.

## Controls

Mandatory:

- BC3_aa;
- BC2_codon;
- DIAMOND;
- HMMER/Pfam label source or direct-annotation oracle (not an independent comparator when it supplies truth);
- random/shuffled floor;
- F7/PCA variants frozen from Phase 1C.

Do not tune PCA rank/reducer on this external panel.

---

## 10. Scripts to update/write

## Update `36_build_reduced_views.py`

- Keep ranks 20/50/96.
- Optionally add one predeclared `k90`/`k95` or PCA-200 exploratory output.
- Add `F5_pca20`.
- Add block-balanced F7 PCA20 (exploratory).
- Record explicit `post_pca_preprocessing` role in provenance.

## Update `08_retrieval.py`

- Support explicit per-view preprocessing:
  - standardize/whiten PCs (current);
  - variance-preserving PCA scores (secondary).
- Add nDCG@10 if implemented.
- Preserve existing metric names/contracts.

## Update `38_geometry_retrieval_summary.py`

- Include a supporting very_hard table.
- Include EVR for every PCA view.
- Add per-genome and macro-by-label secondary tables.
- Add genome-clustered CI.
- Clearly label MRR vs MRR@10.
- Report post-mask neighbor-count/attrition diagnostics for hard and very_hard.

## Write `43_pca_confounder_diagnostics.py`

As specified in §5.

## Write `44_external_panel_manifest.py` (Phase 2 only)

- consume a frozen accession list;
- record taxonomy/GTDB lineage, GC, assembly quality, annotation source;
- enforce the preregistered lineage caps and genus-disjoint query/reference rule, while allowing repeated atlas genera if a distinct leave-one-genome endpoint is planned;
- write provenance and checksums.

## Write `45_external_remote_split.py` (Phase 2 only)

- build disjoint, genus-aware reference-atlas/query splits;
- enforce family support;
- assign max-identity bins from direct query-to-atlas identity plus explicit coverage, not greedy cluster IDs alone;
- check duplicate IDs/taxa/leakage;
- emit N in/N out and split manifest.

---

## 11. Defensible sequence of work

### Phase 1C — current panel

1. Keep PCA-20 primary.
2. Keep PCA-50/96 supporting.
3. Document whitening-like post-PCA standardization.
4. Add very_hard summary and PCA/confounder diagnostics.
5. Optional before results: add F5_pca20 and block-balanced PCA20 as exploratory.
6. Run `views,g1`; inspect provenance and metrics.
7. Run G2 smoke/full only with compatible environment.
8. Run RQ-D/G3 and state-safe decision.

### Phase 2 — frozen external validation

Only after Phase 1C:

1. freeze methods/ranks;
2. construct 100–200 genome panel;
3. freeze split/identity/family-support rules;
4. extract features once;
5. run all methods head-to-head;
6. report paired CDS metrics plus genome-clustered uncertainty;
7. do not tune on external outcomes.

---

## Final recommendations

| Question | Reviewer answer |
|----------|-----------------|
| Is PCA-20 alone enough? | No, but current code already includes PCA-50/96 as supporting ranks |
| Add PCA-100? | No need beside PCA-96; use PCA-200 or an unsupervised EVR threshold if adding one |
| Multiple PCA-20 runs? | Not for the same exact input; add meaningful F2/F5/block-balanced variants instead |
| Are secondary metrics present? | hit@10, precision@10, MRR are present; add macro-by-label, per-genome, clustered CI, optional nDCG@10 |
| Is the latest code stronger? | Yes; 23 focused tests pass and artifact contracts are much improved |
| Is 20 genomes enough? | Good development set; insufficient final external validation |
| Should more genomes be chosen to make BC3 fail? | No—choose by annotation quality/diversity, then define remote homology objectively |
| Best next dataset | Frozen 100–200 high-quality, one-per-genus RefSeq/GTDB-stratified panel with Pfam and ≤30–35% identity remote bins |

The scientifically defensible story is not “find a reducer or taxa where MoE wins.” It is:

> Lock a small set of justified geometry treatments, diagnose what PCs encode, evaluate all methods under homology-aware controls, and then validate the chosen method once on a broader untouched panel.
