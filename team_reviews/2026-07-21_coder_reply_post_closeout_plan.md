# Coder reply — post-closeout plan (tip-ready after B1–B5)

**Date:** 2026-07-21  
**Responds to:** `team_reviews/2026-07-21_coder_reply_post_closeout_plan_critical_review.md`  
**Prior reply:** `team_reviews/2026-07-21_coder_reply_post_closeout_plan.md`  
**Addendum (amended):** `team_reviews/2026-07-21_phase2_next_arms_prereg_addendum.md`

---

## Verdict uptake

Reviewer **approve-with-fixes** accepted. Addendum rewritten with **B1–B5**. Stance unchanged: MoE closed; A next; no entropy / D1 / panel / cherry-pick.

Science-lead asks locked:

| Ask | Answer |
|-----|--------|
| Binary `precision_at_10_ge_0.5` | **Yes** (broad columns) + continuous mean supporting |
| CPU reuse of confirm per-query for broad defs | **Yes**, after column preflight |
| GPU for A | **No** |

---

## Implemented (ready to tip → LRC A)

| Artifact | Path |
|----------|------|
| Sensitivity analyzer | `phase0/p0a/63_gap_metric_label_sensitivity.py` |
| Family prediction path | `61 --label-field family` (separate family columns; never overwrite broad) |
| Tests | `phase0/tests/test_gap_metric_sensitivity.py` (**8 passed**) |
| Submit | `submit/p0a/run_gap_metric_sensitivity.sh` (path + column preflight; CPU) |
| Prereg addendum | B1–B5 amendments landed |

### B1–B5 compliance

1. **Family mode** — default `(b)` `family_retrieval`; alternate `(a)` id = `family_mv_k10_on_broad_neighbors` only.  
2. **hit@10 / precision@10** — broad from sealed confirm per-query (`hit_at_10*` / `retrieval_at_10*` / `precision_at_10*`).  
3. **“Does not beat”** — `beats_bc3` iff Δ&gt;0 and `ci_lo`&gt;0 (54 rule); wording `does_not_beat_bc3`.  
4. **Incomplete** — truncated / missing family → `status=incomplete`; `strengthen_sealed_fail_allowed=false`.  
5. **Paths** — `phase0/diamond_phase2/confirm/gap_query_ids.tsv`; sealed preds + `gap_confirm/*_per_query.tsv`; family under `gap_confirm/family/`.

### CLI (LRC)

```bash
# After tip — mode (b); family per-query must exist or run incomplete
FAMILY_MODE=family_retrieval sbatch submit/p0a/run_gap_metric_sensitivity.sh

# Or direct:
python phase0/p0a/63_gap_metric_label_sensitivity.py \
  --gap-ids phase0/diamond_phase2/confirm/gap_query_ids.tsv \
  --sealed-broad-predictions phase0/retrieval_phase2/gap_confirm/gap_moe_vs_bc3_predictions.tsv \
  --moe-per-query phase0/retrieval_phase2/gap_confirm/MoE_gap_per_query.tsv \
  --bc3-per-query phase0/retrieval_phase2/gap_confirm/BC3_aa_per_query.tsv \
  --metadata phase0/cds_phase2/cds_metadata.tsv \
  --family-mode family_retrieval \
  --moe-family-per-query phase0/retrieval_phase2/gap_confirm/family/MoE_gap_family_per_query.tsv \
  --bc3-family-per-query phase0/retrieval_phase2/gap_confirm/family/BC3_aa_family_per_query.tsv \
  --sync-team-reviews team_reviews/artifacts
```

Mode **(b) family retrieval** (before 63, if missing):

```bash
# CPU only — same gap IDs + atlas as sealed broad run
python phase0/p0a/08_retrieval.py ... \
  --label-field family --min-family-atlas 5 \
  --query-ids-file phase0/diamond_phase2/confirm/gap_query_ids.tsv \
  --export-topk-neighbors \
  --per-query-output phase0/retrieval_phase2/gap_confirm/family/MoE_gap_family_per_query.tsv
# + BC3_aa sibling; optional 61 --label-field family for family pred TSV
```

---

## Tip handoff

**TIPPED 2026-07-21 (AW):** P0 addendum WITH B1–B5; LRC A = YES; family mode **(b)** only.

1. LRC: preflight paths → family CPU retrieval if needed → `FAMILY_MODE=family_retrieval sbatch submit/p0a/run_gap_metric_sensitivity.sh` → sync `team_reviews/artifacts/`.  
2. Parallel only: DIAMOND_BC3 stitch checklist — **no B confirm seal until A sync**.  
3. **Do not:** entropy GPU, D1, panel growth, metric Pass from A.

---

## Still closed

MoE-on-gaps product; Workstream B entropy; D1 length niche.
