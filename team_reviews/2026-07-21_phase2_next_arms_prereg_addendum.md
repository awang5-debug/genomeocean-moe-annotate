# Phase 2 next arms — prereg addendum (P0)

**Date:** 2026-07-21  
**Status:** **TIPPED** (B1–B5 locked) — LRC Workstream A authorized  
**Parent prereg:** `phase0/reports/phase2_coverage_aware_preregistration.md`  
**Sealed MoE-on-gaps closeout:** `team_reviews/2026-07-21_gap_niche_tier1_d2_seal_acceptance.md`  
**Critical review of draft:** `team_reviews/2026-07-21_coder_reply_post_closeout_plan_critical_review.md`  
**Code commit at tip:** `7ab4f18` (63 + tests + submit present)

---

## Tip line (science lead)

```text
Tip: AW  Date: 2026-07-21
Authorize: P0 addendum WITH amendments B1–B5 (this file)
Authorize LRC Workstream A after 63 + tests + path preflight: YES
Family mode: (b) CPU family-field retrieval, min_family_atlas=5
  [mode (a) NOT tipped — do not use family_mv_k10_on_broad_neighbors]
k=10 only; beats_bc3 = 54 CI rule; no MoE Pass from A; no entropy/D1/panel growth
Locked defs: broad_mv_k10, hit_at_10, precision_at_10_ge_0.5, family_mv_k10
```

---

## 0. Non-negotiables (inherited)

- MoE-on-gaps **product arm closed**; no D1; Workstream B (entropy-weighted) **closed**.
- Primary **product** endpoint unchanged: **broad** precision–coverage for DIAMOND-first stacks.
- Family metrics remain **supporting** — never the primary product Pass gate.
- No panel expansion; no metric cherry-picking; no entropy GPU.
- Dev locks thresholds / view names; confirmation is one-shot.
- **k=10 only** for Workstream A (no k-shopping).

---

## 1. Metric definitions (locked)

Same confirmation gap query IDs as sealed MoE-vs-BC3 gap run  
(`phase0/diamond_phase2/confirm/gap_query_ids.tsv`).

| ID | Definition | Label field | Role |
|----|------------|-------------|------|
| `broad_mv_k10` | Majority-vote neighbor labels @ k=10; correct ⟺ pred == true; abstain if &lt;k labeled | **broad** | Historical primary (sealed) |
| `hit_at_10` | Binary hit@10 from sealed/confirm **broad** per-query columns | **broad** | Mandatory supporting |
| `precision_at_10_ge_0.5` | Binary: broad precision@10 ≥ 0.5; also report continuous mean | **broad** | Mandatory supporting |
| `family_mv_k10` | Mode **(b)** only: family-field retrieval neighbors @ k=10, `--min-family-atlas 5`, then family MV | **family** | Mandatory supporting when mode (b) completes |
| `family_mv_k10_on_broad_neighbors` | Mode **(a)** only: remap `primary_family_label` onto **broad** neighbor lists | family labels on broad nbrs | Allowed **only** if tipped; **forbid** “family retrieval” prose |

### Family mode lock (B1)

| Mode | Spec | Claim language |
|------|------|----------------|
| **(b) preferred / default** | CPU re-run `08_retrieval --label-field family --min-family-atlas 5` on same gap IDs + atlas; separate family pred TSV via `61 --label-field family` | “family retrieval / family MV” |
| **(a) alternate** | MV family labels on broad neighbor CDS IDs | Must use id `family_mv_k10_on_broad_neighbors` only |

### Completeness (B4)

- A run that cannot emit **all tipped mandatory definitions** → `status=incomplete` (e.g. `family_labels_missing` / `family_per_query_missing`).
- **Incomplete runs must not strengthen** the sealed MoE-gap Fail or claim “robust under all definitions.”
- Broad + hit@10 + precision@10 may still be reported as a **partial** artifact with explicit incomplete banner.

### Beats rule (B3)

Align with `54_attach_gap_gate.py`:

```text
beats_bc3 ⟺ genome_mean_delta > 0 AND ci_lo > 0
```

Always report signed Δ + CI. Prefer wording **“does not beat BC3”** over “loses” when CI straddles 0.

### Rescue overlap (Jaccard)

Report Jaccard of MoE-only gene sets across definitions.  
**Threshold:** Jaccard &lt; **0.5** vs `broad_mv_k10` → prior niche enrichments labeled **broad-definition–conditional**.  
(No Pass language from Jaccard; science-lead judgment for narrative only.)

---

## 2. Workstream A — decision rules

| Outcome | Action |
|---------|--------|
| MoE **does not beat** BC3 under **all completed** locked definitions in a **complete** (`status=ok`) run | Strengthen sealed Fail narrative; proceed B + C |
| MoE beats BC3 only under family and/or hit@10 / precision | Sensitivity report only; **no** auto-Pass |
| Incomplete family / unequal evaluable sets | Do **not** claim all-def robustness |
| Low Jaccard of MoE-only vs broad | Broad-conditional niche language |

**Out of scope:** GPU extract, entropy gates, D1, panel growth, k≠10.

**CPU reuse:** Yes for `broad_mv_k10` + broad `hit_at_10` + broad `precision_at_10_*` after column preflight on confirm per-query TSVs. Family mode (b) = additional **CPU retrieval**, not GPU model extract.

---

## 3. Paths (B5)

| Artifact | Path |
|----------|------|
| Gap query IDs | `phase0/diamond_phase2/confirm/gap_query_ids.tsv` |
| Sealed broad predictions | `phase0/retrieval_phase2/gap_confirm/gap_moe_vs_bc3_predictions.tsv` |
| Broad MoE/BC3 per-query | `phase0/retrieval_phase2/gap_confirm/*_per_query.tsv` (preflight neighbor + hit/precision cols) |
| Metadata | `phase0/cds_phase2/cds_metadata.tsv` |
| Family labels | `primary_family_label` on metadata and/or Phase 2 family join TSV present on LRC (fail-closed if missing for mode b/a) |
| Family per-query (mode b) | `phase0/retrieval_phase2/gap_confirm/family/*_per_query.tsv` (or tipped path) |

---

## 4. Workstreams B–E

Unchanged in spirit from parent plan:

- **B** — Seal literal `DIAMOND_BC3` stack (prec–cov + calibration SHA + remote-identity + vs `DIAMOND_only`).  
- **C** — One locked final-hidden confirm vs BC3 on broad primary + A supporting defs.  
- **D** — Protein-LM external reference only.  
- **E** — Decision package; Q2 multidomain remains **untested** (not null) until join fixed.

---

## 5. Provenance (required in A JSON)

`code_commit`, input file SHA256s, `gap_ids_sha256`, `family_mode`, `n_in` / `n_out` filters, per-def `n_evaluable` / abstain counts, shared MoE∩BC3∩genome intersection size.
