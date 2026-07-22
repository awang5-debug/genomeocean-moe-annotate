# Thorough review — post-concordant family / remote / E LRC bundle

**Date:** 2026-07-21  
**Audience:** Coder (implement / amend before overnight LRC)  
**Coder note:** `team_reviews/2026-07-21_post_concordant_family_remote_E_for_reviewer.md` (`2bf2478`)  
**Code tip:** `448bca2` (`68`, `69`, `70`, umbrella + related submits, tests)  
**Science goal (applied harshly):** MoE fails as default gap filler, but we still want **defensible evidence of where (if anywhere) MoE adds value** when DIAMOND and composition fail — without inventing product Pass.

---

## Executive verdict

| Layer | Judgment |
|-------|----------|
| Bundle as **packaging + finish Workstream A** | **Accept direction** |
| Bundle as **sufficient MoE-value program** | **Reject** — mostly closes books; under-invests in post-family complementarity |
| Code / tests ready for overnight as written | **No** — blocking bugs + metric holes |
| Overnight LRC | **Authorize after patches** (runtime OK; science lead can leave overnight) |

**Overall: approve-with-substantial-fixes.** Keep the six-stage chain, but (1) fix remote no-hit and E schema bugs, (2) require **multi-metric family** scoring, (3) add a **post-family complementarity refresh** stage aligned with the MoE-value goal, (4) harden fail-closed paths and tests.

---

## 0. Overarching goal alignment

### What is already locked (do not reopen)

- Product: **`DIAMOND_BC3` Pass** (prec≈0.912 / cov≈1.00; BC3-fill≈0.51).  
- MoE **not** default gap filler; absolute harm ≫ help (4081 vs 1545; concordant 208 vs 4081 ≈20:1).  
- Concordant complementarity tip: **powered covariate-null** (no entropy/length/GC niche).  
- Broad-only length (+35 aa) is **metric-fragile**.

### What “MoE value” still needs

Finding value ≠ packaging Pass/Fail. After family labels exist, the open questions are:

1. Does MoE still **not beat** BC3 under **family** (and family hit/precision), i.e. Fail strengthened?  
2. Among concordant (or family-concordant) rescues, does **multidomain / Pfam structure** now show a niche Q2 could not test?  
3. Do rescues concentrate in **remote** (≤35% atlas identity) genes — the honesty stratum the product prereg asked for?  
4. Optional later: hidden / protein-LM ceilings (new tip).

**Gap in the proposed bundle:** stages 1–3 serve (1) partially; stages 4–6 serve product packaging. **Nothing re-runs the complementarity dossier with family + multidomain + remote covariates**, and family scoring is **single-metric (MV only)** while broad already uses three metrics.

---

## 1. Proposed jobs — stage-by-stage critique

| # | Stage | Aligns with MoE-value goal? | Verdict |
|---|--------|------------------------------|---------|
| 1 | Phase2 HMMER + metadata merge | **Yes** — unlocks family Fail test + Q2 multidomain | Keep; overnight OK (48h wall) |
| 2 | Gap family retrieval (`08` `--label-field family`) | **Yes** — mode (b) family geometry | Keep; fail-closed if Phase2 labels missing |
| 3 | `63` sensitivity | **Partial** — family MV only | Keep + **expand family metrics** |
| 4 | Remote-identity join (`68`) | **Indirect** — product honesty; also enables rescue×remote slice | Keep after **no-hit fix** |
| 5 | `FORCE_REBIND` B reseal | Packaging | Keep |
| 6 | Workstream E (`69`) | Packaging | Keep after **schema fix** |
| **7 (missing)** | Post-family **concordant / complementarity refresh** (`67` + remote + Q2) | **Core MoE-value** | **Add** to umbrella (or mandatory follow-on) |

### Recommended umbrella order (amended)

```text
1 HMMER + merge 70
2 Family retrieval (MoE + BC3), fail if labels_phase2 missing
3 Sensitivity 63 with family MV + family hit@10 + family precision@10
4 Remote join 68 (no-hit = NA, not 0.0)
5 FORCE_REBIND reseal 66
6 Concordant refresh 67 (metadata now has Pfam/multidomain; optional remote stratum on rows)
7 E package 69 (reads sealed schemas correctly)
```

Runtime: fine to leave overnight. Prefer longer HMMER / MMseqs / family retrieval walls over cutting metrics.

---

## 2. Scripts & code — detailed findings

### 2.1 `68_join_remote_identity.py` — blocking science bug

**Bug:** no MMseqs hit → `max_atlas_identity=0.0` → `47.remote_stratum` treats as `remote_le_35`.

**Consequence:** remote prec/cov mixes true ≤35% hits with search failures / ID mismatches / missing FAA. That is not a defensible supporting metric and can falsely flip `remote_identity_populated`.

**Fix:**

```text
no hit → leave max_atlas_identity empty (exclude from remote_le_35; stratum=other/unknown)
write max_atlas_identity_missing=1
provenance: n_with_hit, n_no_hit, no_hit_rate, hit_rate
remote_identity_populated ⇔ remote_le_35 n_eligible > 0 AND hit_rate reported
optional floor: hit_rate ≥ tipped value (e.g. 0.95) else status=incomplete_remote
```

**Other `68` notes:**

- Definition (max MMseqs pident to any **development** atlas member, fraction) is correct and matches prereg spirit.  
- `--max-seqs 50`: usually enough for max pident; for overnight, raise to **300–1000** to reduce “missed better hit” risk.  
- In-place overwrite of `diamond_predictions.tsv` with `.pre_remote_identity.bak.tsv` is good.  
- Bind (`58`) + stitch (`65`) preserve extra columns via `dict(row)` — remote should survive `FORCE_REBIND` **if** join runs on RAW before bind (submit order is correct).

### 2.2 `69_phase2_decision_package.py` — blocking schema bug

Sealed concordant dossier stores:

- `sets.n_concordant`, `niches.q5_n_genomes_with_both`, `decision.*`, `power_floors_met`, `niche_hypotheses_passed`

`_concordant_block` reads **top-level** `n_concordant` → on current artifact → **`status=incomplete`**, null n — **silently drops the accepted MoE-value negative from E**.

**Fix:** resolve:

```python
sets = dossier.get("sets") or {}
n = dossier.get("n_concordant") or sets.get("n_concordant")
n_genomes = (
    dossier.get("n_genomes_concordant")
    or (dossier.get("niches") or {}).get("q5_n_genomes_with_both")
)
```

Also pull `help_harm_concordant_vs_comp_only`, Jaccard, and decision id into E MD (not just one line).

**E content gap vs MoE-value goal:** package should include a short **“MoE value status”** section: sealed concordant null + post-family refresh outcome (stage 7) + strengthen-Fail flag — not only product Pass.

### 2.3 `70_merge_phase2_family_into_metadata.py`

**OK:** merges `primary_family_label`, `pfam_ids`, architecture; provenance sidecar; does not drop columns.

**Issues:**

- Overwrites metadata in place in submit (`--output "${META}"`) with **no `.bak`** (unlike remote join). Add backup + SHA of pre-merge file.  
- Writes `is_multidomain`, but `56._is_multidomain` ignores that column and derives from `pfam_ids` / `domain_architecture`. That is fine **if** those fields are filled; add assert in merge logs: `n_with_pfam_ids`, and a unit test that `_is_multidomain` becomes true after merge.  
- Empty family for a CDS leaves prior empty — good; report fill rate and fail if fill rate &lt; tipped floor (e.g. &lt;50% of eligible) before calling A complete.

### 2.4 `run_gap_family_retrieval_confirm.sh`

**OK:** separate `gap_confirm/family/` tree; does not overwrite broad artifacts; `--label-field family --min-family-atlas 5`; both MoE and BC3 views; exports neighbors + `61` family predictions.

**Blocking process risk:**

```bash
# Falls back to Phase1 HMMER if labels_phase2 missing
elif [[ -f "${HMMER_PHASE1}" ]]; then
  HMMER="${HMMER_PHASE1}"  # WRONG ID SPACE — previously 0 overlap
```

**Fix:** **fail-closed** unless `labels_phase2/family_labels_hmmer.tsv` exists (after stage 1). No Phase1 fallback in the tipped bundle.

**Metrics hole:** `08_retrieval` already writes family `hit_at_k` / `precision_at_k` on per-query when `--label-field family`. Stage 3 currently uses **only neighbor MV** for `family_mv_k10`. Require also:

| Family def ID | Source |
|---------------|--------|
| `family_mv_k10` | MV on family-field neighbors (locked primary for family) |
| `family_hit_at_10` | per-query hit@10 under family label field |
| `family_precision_at_10_ge_0.5` | per-query precision@10 ≥ 0.5 under family |

Same “report all; no cherry-pick; strengthen Fail only if **none** beat BC3” rule as broad.

### 2.5 `63_gap_metric_label_sensitivity.py` (family path)

**OK:** mode (b) vs (a) naming; mandatory list includes family when mode b; Jaccard vs broad; `strengthen_sealed_fail_allowed` gate.

**Amend:** emit family hit/precision defs from family per-query columns (same helpers as broad hit/prec). Include them in mandatory set for mode (b) completeness **or** as mandatory-supporting with explicit incomplete reasons.

### 2.6 Umbrella `run_phase2_post_complementarity_bundle.sh`

**OK:** `afterok` chain; `SKIP_STAGES`; `DRY_RUN`; exports `FAMILY_MODE` / `FORCE_REBIND` on the right stages.

**Amend:** insert stage 7 concordant refresh; remove reliance on Phase1 family fallback by failing family_retrieval if labels_phase2 absent; document expected wall times (HMMER ≤48h, remote ≤24h, family retrieval ≤12h).

### 2.7 B reseal path

`FORCE_REBIND=1` → bind RAW (with identity) → stitch → `47` eval → `48` → `66` seal. Column preservation looks correct. Confirm in LRC logs that `remote_le_35_broad.n_eligible > 0` after reseal.

---

## 3. Tests & fixtures — gaps

Current `test_phase2_post_complementarity_bundle.py` (4 tests): join from m8, merge family, seal completeness, E package skeleton.

| Missing test | Why it matters |
|--------------|----------------|
| No-hit → **empty** identity (not 0.0); excluded from remote | Encodes A1; current test **asserts the bug** (`q3 → 0.0`) |
| E package loads **real sealed dossier schema** (`sets.n_concordant`) | Encodes A2 |
| Merge → `_is_multidomain` true via pfam_ids/architecture | Q2 unlock |
| Family mode rejects Phase1-only labels when `require_phase2=1` | ID-space footgun |
| Family hit + precision defs present when per-query has columns | Multi-metric |
| `strengthen_sealed_fail_allowed` false if any family def beats BC3 | Fail-closed Pass |

Synthetic fixtures are fine; add one fixture that mirrors production JSON shapes.

---

## 4. Datasets & scoring metrics

### Datasets (confirm paths)

| Asset | Role | Check |
|-------|------|-------|
| `cds_phase2/{cds_metadata,protein_sequences.faa}` | Labels + MMseqs/HMMER | Backup metadata before merge |
| `labels_phase2/family_labels_hmmer.tsv` + `domain_architecture.tsv` | Family / multidomain | Must exist before family retrieval |
| `diamond_phase2/confirm/gap_query_ids.tsv` | Sealed gap universe | Same IDs as prior A/concordant |
| `atlas/phase2_development_atlas_members.tsv` | Remote + retrieval atlas | Build if missing (submit does) |
| `gap_confirm/*_per_query.tsv` | Broad metrics | Untouched |
| `gap_confirm/family/*` | Family metrics | New |
| Sealed `moe_concordant_rescue_dossier.json` | MoE-value negative | Must appear correctly in E |

### Scoring metrics — require multiple where applicable

**Product (unchanged primary):** broad precision–coverage @ locked calibration; report BC3-fill stratum; remote_le_35 broad prec/cov as **supporting**.

**MoE vs BC3 on gaps (Workstream A) — minimum set:**

| ID | Label space | Role |
|----|-------------|------|
| `broad_mv_k10` | broad | Historical primary |
| `hit_at_10` | broad | Supporting |
| `precision_at_10_ge_0.5` | broad | Supporting (+ continuous mean) |
| `family_mv_k10` | family | Family primary |
| `family_hit_at_10` | family | Supporting (**add**) |
| `family_precision_at_10_ge_0.5` | family | Supporting (**add**) |

Gate language: **does not beat** (54 CI rule) on each; strengthen sealed Fail only if **all completed mandatory defs** do not beat BC3.

**Complementarity / MoE-value (refresh after family):**

| Analysis | Metrics |
|----------|---------|
| Concordant sets | `R_concordant`, `R_triple`, optional `R_family = MoE-only(family_mv) ∩ R_concordant` |
| Help/harm | Absolute + concordant-scale + family MoE-only vs Comp-only |
| Niches Q1–Q5 | Entropy, **multidomain (now testable)**, length, GC, phenotype, genome |
| Remote slice | Rescue rate / help-harm among `max_atlas_identity ≤ 0.35` vs &gt;0.35 (exclude missing) |
| Controls | Neither_concordant secondary; `R_broad_only` fragile |

Do **not** reduce to a single “favorite” metric after peeking.

---

## 5. Answers to coder’s five asks (updated)

| # | Ask | Answer |
|---|-----|--------|
| 1 | Phase2 HMMER → finish A? | **Yes**, with fail-closed Phase2-only labels + **multi-metric family** |
| 2 | Remote = max MMseqs id to development atlas, ≤0.35? | **Yes**, with **no-hit ≠ 0.0 / not auto-remote** |
| 3 | Packaging complete = Pass ∧ BC3-fill ∧ remote? | **Yes**; family not required for packaging; **required** to strengthen MoE-gap Fail |
| 4 | E package shape? | **Yes**, after schema fix + richer MoE-value section |
| 5 | Authorize LRC umbrella? | **Yes after patches**; overnight OK; add complementarity refresh stage |

---

## 6. Blocking patch list (coder checklist)

1. **`68`:** no-hit → empty identity; provenance hit/no-hit rates; update test (stop asserting 0.0 remote).  
2. **`69`:** read `sets.*` / niches genome counts; regression on sealed dossier shape; expand MoE-value section.  
3. **`70` + submit:** metadata `.bak` + pre-merge SHA; fill-rate log; optional floor.  
4. **Family retrieval submit:** remove Phase1 HMMER fallback in tipped bundle.  
5. **`63` + family per-query:** add `family_hit_at_10` + `family_precision_at_10_ge_0.5`.  
6. **Umbrella:** add stage **concordant refresh** after labels/remote (or hard-required follow-on before E).  
7. **Tests:** cover 1–6; delete/replace test that encodes no-hit=remote.

---

## 7. Claim boundaries after a successful overnight

| Claim | Allowed if |
|-------|------------|
| `DIAMOND_BC3` Pass + `external_packaging_complete` | Remote join clean (A1) + reseal shows remote n_eligible&gt;0 |
| MoE-gap Fail **strengthened** | All mandatory broad+family defs complete and none beat BC3 |
| MoE value / niche | Only from **post-family** complementarity refresh (and prior concordant null); never product Pass |
| MoE in stack | Still **false** |

### Still forbidden

`DIAMOND_MoE_BC3` · MoE Pass from A/concordant · D1 · entropy GPU · panel expansion · selling broad-only length niches · Phase1 label joins · cherry-picking the one family metric where MoE looks best.

---

## 8. Suggested tip line (science lead)

```text
Tip: AW  Date: ________
Authorize post-complementarity LRC overnight WITH amendments in
  team_reviews/2026-07-21_post_concordant_family_remote_E_thorough_critical_review.md

MUST: (1) no-hit≠remote (2) E reads sets.n_concordant (3) Phase2-only family labels
      (4) family hit@10 + precision@10 in 63 (5) concordant refresh after family
      (6) metadata backup on merge

Goal: finish A multi-metric Fail test + re-ask MoE-value niches with Pfam/multidomain/remote
Product: DIAMOND_BC3 unchanged; MoE not default filler
FORBID: MoE Pass, DIAMOND_MoE_BC3, D1, entropy GPU, panel expansion, broad-only niche sales
```

---

## 9. One-liner for coder

> Bundle is the right packaging spine but incomplete for MoE-value: fix remote no-hit and E schema, require multi-metric family + Phase2-only labels, and add a post-family concordant/Q2/remote complementarity refresh before calling the overnight a science success.
