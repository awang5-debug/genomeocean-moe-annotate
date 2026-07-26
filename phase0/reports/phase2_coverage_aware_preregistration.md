# Phase 2 preregistration — Coverage-aware functional annotator

**Date:** 2026-07-17
**Branch:** `retrieval-based-pipeline-awang`
**Parent plans:** Phase 1C decision `55ca916`; coverage-aware Phase 2 spine (amended)
**Science tip:** AW / 2026-07-17 — confirmation-arm planning/coding + MoE-view lock (`F7_pca20`) authorized; not a product lock. Reviewer critiques **coder's summaries**; LRC jobs by AW.

**Panel freeze (2026-07-17):** `phase0/data/phase2_panel_genomes.tsv` — 75/75 genus-disjoint; `panel_sha256=0ee71c349a405025ac779bfa6733496887e115b245a5546e3944bda04b946449`. Candidates via `55_build_phase2_candidates.py` (seed `20260717`); Phase 1C genera excluded. No tip required after freeze.

---

## Overarching goal

Build an honest retrieval-based functional CDS annotator. Phase 0–1C showed frozen
GenomeOcean **routing** should neither replace nor sidecar BC3_aa on the locked
20-genome panel. Phase 2 reframes the product as **DIAMOND-first**, with
composition and (conditionally) MoE/GO-hidden only on DIAMOND gaps.

## Research questions

1. Can a coverage-aware DIAMOND selective annotator meet preregistered **broad**
   precision–coverage targets on a sealed independent panel?
2. On DIAMOND gaps, should Phase 2 **preregister confirmation** of MoE-before-BC3
   (if a multi-genome multi-metric Phase 1C niche appears) or default to BC3?
   Sealed-panel Pass is required before deployment wording.
3. On the formal gap subset, does one locked GenomeOcean **final-hidden-state**
   representation beat BC3 enough to enter the stack? Protein-LM is an external
   reference only.
4. Prerequisite closeout: where (if anywhere) did MoE beat BC3 on Phase 1C
   per-query metrics?

## Locked design

| Item | Spec |
|------|------|
| Panel | 150 genomes; 75 development / 75 sealed confirmation; genus-disjoint |
| Selection | Taxonomy, assembly quality, size, annotation availability only — **never** method performance or Pfam support |
| Confirmation atlas | All 75 development genomes |
| Confirmation queries | 75 sealed genomes; **no** leave-genus within confirmation; one-shot |
| Confirmatory endpoint | **Broad** precision–coverage |
| Supporting | Family = sequence-family utility only |
| Stack | DIAMOND first always |
| Gap definition | Development-locked: abstain OR post-mask `< k` OR bitscore/coverage below threshold (missing bitscore/cover fields fail closed) |
| MoE gap view | Exactly one of `F7` / `F7_pca20`, locked before confirmation (no post-hoc switch) |
| Win/harm niche floors | ≥`MIN_GENOMES_WITH_MULTI_METRIC_MOE` (=2) genomes and ≥`MIN_MULTI_METRIC_MOE_WINS` (=50) multi-metric MoE wins on hard·broad |
| Gap gate vs BC3 | Beat BC3 (genome-clustered CI) and raise coverage without breaking precision floor — not “beat DIAMOND”; confirmation JSON must carry `gap_gate.beats_bc3` for MoE/GO outcomes |
| Protein-LM | `esm2_t33_650M_UR50D` mean pooling; external reference only |
| Power floors | `MIN_GAP_QUERIES_CONFIRM=200`, `MIN_CONFIRM_GENOMES_WITH_GAP=20` → **underpowered** not Fail/Pass |
| Audit vs product | Win/harm may authorize a confirmation arm; **cannot** lock DIAMOND→MoE→BC3 as product |
| Calibration binding | Confirmation predictions must carry `calibration_sha256` + `threshold_applied` matching the locked development calibration |

## Product outcomes (enumerated)

- `DIAMOND_only`
- `DIAMOND_BC3`
- `DIAMOND_MoE_BC3` (confirmation Pass only; never from audit alone)
- `DIAMOND_GO_hidden`
- `DIAMOND_BC3_GO_hidden`
- `abstain_no_validated_annotator`

## Targets (development-locked; confirmation applies unchanged)

- Broad precision ≥ 0.85 at coverage ≥ 0.20 (calibration may fail_coverage honestly)
- Remote-identity strata (≤35% identity with coverage) reported for all arms

## Artifact hygiene prerequisite

Restore Phase 1C G1 per-query TSVs and write
`phase0/reports/phase1c_durable_artifact_manifest.json` with `audit_ready=true`
**before** the MoE win/harm audit. No audit → no MoE-middle confirmation arm.

## Win/harm → MoE-before-BC3 addendum

Requires science-lead tip/date on `moe_win_harm_audit` **and** on this prereg
(or a dated addendum) before `moe-gap-dev` / `moe-gap-confirm` stages run.

## Stages

`panel`, `labels`, `identity`, `diamond-dev`, `calibrate`, optional `moe-gap-dev`,
`hidden-dev`, `proteinlm-ref`, `lock`, `diamond-confirm`, optional `moe-gap-confirm`,
`hidden-confirm`, `decision`.

## Do not

- Reopen routing PCA / ablation sweeps
- Select confirmation genomes after seeing outcomes
- Promote family metrics to the Pass gate
- Ship MoE above BC3 from the Phase 1C four-query-genome panel alone
