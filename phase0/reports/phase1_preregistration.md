# Phase 1 Pre-registration — MoE Protein Annotator

**Locked:** 2026-07-09 (updated 2026-07-10 — multi-domain secondary)  
**Branch:** `retrieval-based-pipeline-awang`  
**Scope:** 20 model-organism genomes (no expansion until go/no-go)

---

## Overarching project goal

Build a **retrieval-based functional annotator** powered by **MoE-upcycled routing
features**: given a query CDS, retrieve similar atlas sequences and emit
calibrated labels (broad function, family, multi-domain structure) in one pass —
**without** relying on composition baselines in the product path.

Phase 0 established the pipeline and showed whole-CDS mean routing loses to BC3_aa
on single broad labels. Phase 1 tests localization-aware pooling and finer labels.
**Multi-domain evaluation** (below) tests the product differentiation claim: MoE
retrieval recovers **multiple functional components** on fusion proteins.

---

## Hypothesis

MoE routing features can support a **single-pass protein annotator** (retrieval + selective prediction) when:

1. Token aggregation uses **localization-aware pooling** (not whole-CDS mean only), and/or
2. Evaluation uses **family/Pfam labels** (finer than broad composition-correlated buckets), and
3. The annotator **abstains** when neighbor purity / confidence is low (F10 + calibration).

BC3_aa remains an **eval control**, not the shipped MoE product path.

---

## Primary endpoint

**Feature ablation (broad or family):**

| Setting | Metric | Comparison |
|---------|--------|------------|
| `leave_genus` | `hard` | retrieval@10 |
| Label | `broad` (L2) or `family` (L3 GFF Pfam) | |
| Test | Best MoE view vs **BC3_aa** | Paired bootstrap CI + sign test |

**Win criterion:** paired Δ > 0, **95% CI lower bound > 0**, **p(sign) < 0.05**.

**PRIMARY_VIEW selection:** argmax paired Δ among MoE-native views on this endpoint (not `random|medium`).

---

## Pre-registered pooling variants (Phase 1A)

All derived from per-token router softmax in one GPU re-extract pass:

| View ID | Pooling | F7 recipe |
|---------|---------|-----------|
| `F7` | mean (baseline) | CLR(F1_mean) ∥ F5_mean |
| `F7_max` | per-layer max over tokens | CLR(F1_max) ∥ F5_max |
| `F7_meanmax` | concat(mean, max) per layer | CLR(F1_meanmax) ∥ F5_meanmax |
| `F7_tertile` | mean on 5′/mid/3′ thirds, concat | CLR ∥ F5 on tertile blocks |
| `F7_slide_max` | sliding 300bp windows, max-over-windows | CLR ∥ F5 on slide-max F1 |

Secondary: each variant vs baseline `F7` (paired, same endpoint).

---

## Label tiers (Phase 1B)

### Tier 1 — GFF Pfam (development)

- Source: `pfam_ids` in `cds_metadata.tsv` (GFF Dbxref)
- Script: `04_assign_family_labels.py` → `family_labels.tsv`
- Primary family rule: **longest Pfam span** when multiple; tie-break lexicographic accession
- Eval eligibility: non-empty `primary_family_label`, atlas count ≥ **5** per family
- Matching: exact `primary_family_label` equality
- **Note (2026-07-10):** this 20-genome panel has **0** GFF Pfam Dbxrefs — Tier 1 is unusable here.

### Tier 2 — HMMER Pfam (primary on this panel; confirmatory when GFF exists)

- Source: `02_traditional_labels.py` hmmscan on **eligible** CDS (atlas+query)
- File: `family_labels_hmmer.tsv`
- Family retrieval joins `--family-labels` (not metadata `pfam_ids`)
- When GFF Tier 1 is empty, HMMER is the **primary** family endpoint at `leave_genus|hard`

### Optional intermediate

- `--label-field pfam_clan` when `pfam_clan` column populated

---

## Annotator endpoints (Phase 1C)

On **calibration split** only:

| Level | Target | Metric |
|-------|--------|--------|
| L2 broad | precision ≥ **0.85** | at coverage ≥ **20%** |
| L3 family | precision ≥ **0.90** | at coverage **5–10%** |

Confidence components (MoE-only v2): `topk_broad_purity`, `topk_family_purity`, `hard_negative_margin`, F10 `routing_entropy` / NLL penalty. **No BC3_aa** in product confidence score.

---

## Go / no-go — scale genomes

**Proceed to P0-B genome expansion only if:**

- MoE-native view beats BC3_aa on **broad or family** at `leave_genus|hard` with paired CI support, **OR**
- Pre-specified stratum wins with per-stratum paired CI (e.g. `dna-replication-repair-recombination-related`) after multiplicity note in report

**Otherwise:** stay on 20 genomes; document negative; iterate features/labels.

---

## Explicitly out of scope (Phase 1)

- Hybrid F7+BC3_aa product annotator (Phase 0 inconclusive)
- F6/F8 hidden-state views (leakage gate)
- Learned fusion / probes
- InterProScan / eggNOG at scale
- Genome scaling before go/no-go

---

## Secondary endpoint — multi-domain retrieval (G-PART-07)

**Product question:** Can MoE retrieval identify multi-domain proteins and recover
their functional components from atlas neighbors?

### Label tiers

| Tier | Source | Script | Eval use |
|------|--------|--------|----------|
| Dev | GFF `pfam_ids` | `04b_assign_multidomain_labels.py --tier gff` | Coverage audit only (`architecture_class=unresolved`) |
| Confirmatory | HMMER domtblout | `02_traditional_labels.py` → `04b --tier hmmer` | Primary multidomain metrics |

**Composite label format:** sorted broad components joined with `+`
(e.g. `central-metabolism-enzyme-like+transporter-like`).

**Eval-eligible queries:** `architecture_class=multi_distinct`, ≥2 **distinct
Pfam accessions** (version-stripped), `label_source=hmmer`, metadata
`eligible=True`, query split under `leave_genus`.

Note (2026-07-13): ≥2 broad components was abandoned — `broad_label_rules.yaml`
lists only ~20 Pfams, so nearly all multi_distinct proteins had 0 broad
components. Primary metric uses Pfam components instead.

**Atlas requirement:** HMMER architecture on **eligible** CDS (atlas + query) via
`02_traditional_labels.py --architecture-scope eligible`.

### Metrics (`09_multidomain_retrieval.py`, `leave_genus|hard`)

| Metric | Definition | Role |
|--------|------------|------|
| `component_recall@10` | Mean \|query Pfams ∩ union(top-10 neighbor Pfams)\| / \|query Pfams\| | **Primary** |
| `full_component_hit@10` | Fraction with recall = 1.0 | Paired binary vs BC3_aa |
| `composite_hit@10` | Exact broad composite in top-10 | Exploratory (sparse; often empty) |

**Win criterion (secondary):** best MoE view (incl. pooling variants) beats BC3_aa
on `full_component_hit@10` with paired bootstrap CI lower > 0 and sign p < 0.05.

**Pooling hypothesis test:** if `F7_tertile` or `F7_slide_max` wins on multidomain
subset but not globally, report as localization evidence.

### LRC chain

```bash
sbatch submit/p0a/run_traditional_labels.sh      # HMMER → domain_architecture.tsv
TIER=hmmer sbatch submit/p0a/run_multidomain_labels.sh
sbatch submit/p0a/run_multidomain_eval.sh        # after MoE features merged
```

---

## Analysis scripts

| Artifact | Script |
|----------|--------|
| Pooling ablation metrics | `25_pooling_ablation_summary.py` |
| Pooling SLURM chain | `submit/p0a/run_pooling_ablation.sh` |
| Family coverage | `phase0/reports/family_label_coverage.md` |
| Calibration | `13_calibrate_annotator.py` |
| Annotator v2 | `12_annotate_queries.py --annotator-version 2` |
| HMMER labels | `02_traditional_labels.py` |
| Multi-domain labels | `04b_assign_multidomain_labels.py` |
| Multi-domain retrieval | `09_multidomain_retrieval.py` |
| Multi-domain summary | `26_multidomain_eval_summary.py` |
| Phase 1 validation | `submit/p0a/run_validation_phase1.sh` |

---

## Provenance

- Phase 0 closeout: jobs `23810041`–`23810044`, commit `9c28d18`
- Sign-off uses paired hybrid CI (`24_phase0_milestone_signoff.py`)
