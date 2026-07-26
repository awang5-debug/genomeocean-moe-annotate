# MoE win/harm query audit — coder instructions

**Date:** 2026-07-17  
**Audience:** Coder  
**Status:** Exploratory Phase 1C closeout (parallel with Phase 2 setup; not a Pass gate)  
**Related:** `team_reviews/2026-07-17_phase1c_completed_results_critical_review.md`, Phase 2 coverage-aware plan

## Why this exists

Phase 1C showed MoE routing loses to BC3_aa overall on hit@10, precision@10, MRR, and nDCG. Aggregate negatives do not say whether MoE ever helps on specific queries, or whether those wins share a coherent biological niche.

This work package answers:

> On the locked Phase 1C panel, where (if anywhere) do MoE features outperform BC3_aa, and is that pattern strong enough to justify a **pre-registered niche hypothesis** on the Phase 2 confirmation panel?

It does **not** reopen frozen routing as a primary annotator, reverse G1 Fail, or authorize more PCA/ablation sweeps.

---

## Scientific framing

### Claim (exploratory)

There exist identifiable query strata where MoE retrieval recovers correct functional neighbors that BC3_aa misses under leave_genus · hard.

### Null / default expectation

MoE-only wins are sparse, genome-specific, or inconsistent across metrics, and enrichment patterns are no stronger than chance after multiplicity/genome clustering. In that case, close the audit with “no defensible MoE niche.”

### What would support a niche hypothesis

- Material MoE-only hit rate (not a handful of CDS);
- Consistency across ≥2 secondary metrics (precision@10, MRR, nDCG);
- Enrichment that replicates across ≥2 of the 4 G1 query genomes;
- Case studies where MoE neighbors are homologous/same-family and BC3 neighbors are composition matches of the wrong family.

### What would falsify / weaken

- MoE-only wins disappear under very_hard;
- Wins concentrated in one genome or one frequent broad class;
- “Wins” have high GC/length mismatch and no sequence support;
- Pattern fails when retested on Phase 2 confirmation (required before any claim).

### Controls and confounders

| Item | Requirement |
|------|-------------|
| Control | BC3_aa on the **exact same** scored query IDs |
| Split / identity | leave_genus · hard primary; very_hard supporting |
| Labels | broad (primary audit table); family supporting |
| Confounders | GC, length, genome/genus, family atlas support, identity cluster, routing entropy |
| Chance floor | Compare absolute family rates to shuffle baseline if available (~0.016 hit@10) |

---

## Scope and stopping rules

### In scope

1. Restore/archive Phase 1C per-query artifacts with hashes.
2. Build MoE-only / BC3-only / both / neither tables.
3. Secondary-metric win tables and multi-metric consistent wins.
4. Locked covariate enrichments + genome-clustered summaries.
5. ≤20 MoE-only and ≤20 BC3-only case studies with neighbor IDs and sequence identity.
6. One markdown + JSON report labeled exploratory.
7. Optionally emit ≤3 pre-registered Phase 2 niche hypotheses (or “none”).

### Out of scope

- New PCA ranks, router ablations, reducers, or autoencoders.
- Promoting any win slice to a confirmatory gate.
- Claiming “where MoE excels” from Phase 1C alone.
- Blocking Phase 2 panel / DIAMOND coverage work.
- Fishing over many post-hoc strata after seeing winners.

### Stopping rule

Deliver the report. If no multi-genome, multi-metric niche emerges, write **“no Phase 2 MoE-routing niche hypothesis”** and stop. Do not iterate designs to manufacture a niche.

---

## Data and artifacts needed

### Required (must exist and match commit/panel hashes)

| Artifact | Role |
|----------|------|
| `phase0/retrieval/geometry_g1_broad_per_query.tsv` | Broad per-query metrics for all G1 views |
| `phase0/retrieval/geometry_g1_family_per_query.tsv` | Family per-query metrics |
| `phase0/retrieval/geometry_g1_*_atlas_ids.tsv` | Common atlas membership hashes |
| `phase0/cds/cds_metadata.tsv` | Genome, genus, GC, length, splits, clusters |
| `phase0/labels/family_labels_hmmer.tsv` | Family labels / domain info if present |
| `phase0/reports/geometry_retrieval_summary.json` | Provenance + primary G1 commit/panel fingerprint |

Prefer views:

- Focus: `F7_pca20` (confirmatory geometry) and `F7` (full routing reference)
- Control: `BC3_aa`

If LRC scratch paths are gone, restore from backup or regenerate G1 per-query with the same code commit and panel fingerprint as `geometry_retrieval_summary.json` (`9a1eecc` / panel hash recorded there). Do not mix commits.

### Strongly recommended for case studies

| Artifact | Role |
|----------|------|
| Top-k neighbor ID lists per query×view | Inspect who was retrieved |
| Protein FASTA (`phase0/cds/protein_sequences.faa`) | Align MoE vs BC3 neighbors |
| Optional DIAMOND hits for the same queries | Sequence-support context |

If neighbor lists were not saved, extend `08_retrieval.py` with an optional `--export-topk-neighbors` flag and **re-run only the needed views** under identical settings. Do not change scoring contracts.

### Optional covariates

- Routing entropy / confidence fields if already in metadata or annotator outputs
- Domain architecture columns if already available
- Shuffle-label family floor from prior reports

### Durable archive (required before sharing)

Write `phase0/reports/moe_win_harm_audit_manifest.json` with:

- code commit
- panel fingerprint
- SHA-256 of every input TSV/FASTA used
- command lines
- software versions

Large matrices need not be in Git; paths/hashes must be.

---

## Scripts to write or update

### 1. New: `phase0/p0a/49_moe_win_harm_audit.py`

**Purpose:** Join MoE and BC3 per-query rows; emit win/harm tables, enrichments, and report.

**CLI (suggested):**

```text
--broad-per-query PATH
--family-per-query PATH
--metadata PATH
--family-labels PATH
--focus-views F7_pca20,F7
--control-view BC3_aa
--split leave_genus
--identity hard
--supporting-identity very_hard
--topk-neighbors PATH   # optional
--output phase0/reports/moe_win_harm_audit.md
```

**Must:**

- Restrict to `scored=1` rows and identical query ID intersections per endpoint.
- Validate `code_commit` and `panel_fingerprint_sha256` against the G1 summary sidecar when present.
- Fail fast on mismatched atlas hashes / missing views.
- Write markdown + JSON sidecar + per-query joined TSV.

### 2. Optional update: `phase0/p0a/08_retrieval.py`

- Add optional export of top-k neighbor `cds_id` + similarity per query×view.
- Keep default off so existing contracts stay unchanged.
- Record export path in per-query provenance columns.

### 3. Optional: `phase0/p0a/50_moe_win_case_studies.py`

Only if neighbor export exists. Pull ≤20 MoE-only and ≤20 BC3-only examples (stratified by genome if possible), compute max AA identity to top neighbors (MMseqs/DIAMOND), write a small case-study TSV + short markdown appendix.

### 4. Tests: extend `phase0/tests/test_geometry_residual_views.py` or add `test_moe_win_harm_audit.py`

Synthetic checks:

- Common-pool intersection
- MoE-only / BC3-only logic
- Rejection of mismatched commits/panel hashes
- Empty intersection → incomplete, not fake enrichments
- Enrichment uses locked covariate list only

---

## Metrics and tables (predeclare; do not expand after looking)

### Primary contingency (per focus view × label × identity)

| Cell | Definition |
|------|------------|
| MoE-only | MoE hit@10=1 and BC3 hit@10=0 |
| BC3-only | MoE hit@10=0 and BC3 hit@10=1 |
| Both | both 1 |
| Neither | both 0 |

Report counts, rates, and **per-genome** rates (4 G1 query genomes).

### Secondary paired wins (same queries)

- Δprecision@10 > 0
- ΔMRR (global `rr_first_hit`) > 0
- ΔnDCG@10 > 0 when both defined

### Multi-metric consistent MoE win

Predefine as:

```text
MoE-only hit@10
AND Δprecision@10 > 0
AND (ΔMRR > 0 OR ΔnDCG@10 > 0)
```

Report count and per-genome breakdown. Do not redefine after inspection.

### Enrichment (descriptive)

Among MoE-only vs BC3-only (and vs all scored queries), summarize:

- genome / genus
- GC quartile
- length quartile
- broad label / family label (min n per cell, e.g. ≥20 for family macro cells)
- family atlas support bin
- identity setting (hard vs very_hard retention of the win)
- routing entropy quartile if available

Use genome-clustered summaries. Treat enrichment p-values as exploratory only; prefer effect sizes and replication across genomes.

### Case studies

For each selected query:

- query id, genome, GC, length, labels
- MoE top-10 neighbor ids + labels
- BC3 top-10 neighbor ids + labels
- max AA identity / coverage to first correct neighbor if any
- short note: composition match vs homology match

---

## Outputs

| Path | Content |
|------|---------|
| `phase0/reports/moe_win_harm_audit.md` | Human report with banner |
| `phase0/reports/moe_win_harm_audit.json` | Machine sidecar |
| `phase0/reports/moe_win_harm_joined_per_query.tsv` | Joined MoE vs BC3 rows |
| `phase0/reports/moe_win_harm_case_studies.tsv` | Optional case table |
| `phase0/reports/moe_win_harm_audit_manifest.json` | Provenance / hashes |

### Required banner (every report)

```text
Exploratory Phase 1C closeout. Does not reverse G1 Fail.
Does not authorize routing as a product annotator.
Any niche claim requires Phase 2 confirmation on sealed genomes.
```

### Decision language allowed

- “No defensible multi-genome MoE niche on this panel.”
- “Hypothesis only: MoE-only wins enrich for X; test on Phase 2 confirmation.”
- Not allowed: “MoE excels at X” without Phase 2 confirmation.

---

## Relation to Phase 2

| If audit finds… | Phase 2 action |
|-----------------|----------------|
| No multi-genome / multi-metric niche | Do **not** carry routing into Phase 2. Proceed with DIAMOND→BC3 (± GO hidden-state on DIAMOND gaps). |
| A clear niche hypothesis | Add **one** dated Phase 2 addendum naming the niche covariates and confirmation test. Do not tune on confirmation. |
| Only single-genome quirks | Record as limitation; do not promote. |

This audit runs **in parallel** with Phase 2 panel freezing and DIAMOND coverage diagnostics. It must not delay those stages.

---

## Implementation order

1. Locate or restore G1 per-query + atlas-ID artifacts; write manifest hashes.
2. Implement `49_moe_win_harm_audit.py` + tests on synthetic fixtures.
3. Run hard/broad and hard/family audits for `F7_pca20` and `F7`.
4. Optionally export neighbors and run ≤40 case studies.
5. Write report with explicit “niche hypothesis: none | H1 | H2 | H3.”
6. Science lead tips the report before any Phase 2 niche addendum.

---

## Acceptance checklist

- [ ] Inputs hash-matched to Phase 1C G1 commit/panel
- [ ] Common query pools for every paired comparison
- [ ] Contingency + secondary + multi-metric tables present
- [ ] Per-genome breakdown for all four G1 query genomes
- [ ] Enrichment limited to predeclared covariates
- [ ] Exploratory banner and no Pass/Fail language for MoE product
- [ ] Manifest with SHA-256s
- [ ] Tests for join logic and provenance rejection
- [ ] Phase 2 niche list empty or ≤3 pre-registered hypotheses

---

## Effort estimate

Roughly 1–2 days if per-query TSVs exist; +0.5–1 day if neighbor export + case studies are needed. Cap there. Do not expand into a second geometry campaign.
