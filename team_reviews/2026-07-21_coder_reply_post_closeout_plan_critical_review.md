# Coder reply + P0 addendum — critical review

**Date:** 2026-07-21  
**Responds to:**  
- `team_reviews/2026-07-21_coder_reply_post_closeout_plan.md`  
- `team_reviews/2026-07-21_phase2_next_arms_prereg_addendum.md`  
**Parent plan:** `team_reviews/2026-07-21_post_closeout_critical_evaluation_and_coder_plan.md`

---

## Verdict

**Approve-with-fixes.** Direction is correct: MoE-on-gaps stays closed; Workstream A is the right next science priority; no entropy GPU / D1 / panel expansion / metric cherry-picking.

**Do not tip the addendum “as written.”** Tip **with the amendments in §4**, then authorize LRC A only after `63` + tests land and LRC column preflight passes.

---

## What the coder got right

1. W1–W6 accepted without reopening closed arms.  
2. P0 marked draft / awaiting tip — correct process.  
3. A prioritized; B/C blockers realistic (stitch + possible hidden GPU).  
4. Schema includes genome-clustered Δ, strata counts, Jaccard, sealed broad replicate check, claim boundary.  
5. Family predictions as a **sibling** path (never overwrite broad) — correct.  
6. CPU reuse of confirm per-query neighbors for **broad** defs is the right cost posture *when files exist*.

---

## Blocking amendments before tip / LRC A

### B1 — `family_mv_k10` underspecified (science)

Sealed gap retrieval used `--label-field broad` only. Remapping `primary_family_label` onto those neighbors is **not** the same as family-field retrieval (`--min-family-atlas 5` in `08_retrieval.py`).

**Tip must lock one mode:**

| Mode | Spec | Claim language |
|------|------|----------------|
| **(b) preferred** | CPU re-run `08_retrieval --label-field family --min-family-atlas 5` on same gap IDs; separate family pred TSV | “family retrieval / family MV” |
| **(a) cheaper** | Majority-vote family labels on **broad** neighbor lists | Must be named `family_mv_k10_on_broad_neighbors`; **forbid** “family retrieval” prose |

Without this, “robust under family” is not interpretable.

### B2 — hit@10 / precision@10 label field unnamed

Sealed per-query hit/precision columns are scored under **`label_field=broad`**. Tip must lock supporting defs to **broad** hit@10 and broad `precision_at_10_ge_0.5` (+ continuous mean as supporting). Family purity requires mode (b) or is out of scope for A-reuse.

### B3 — “Loses” → “does not beat”

Align with `54_attach_gap_gate.py`: `beats_bc3` only if genome-mean Δ > 0 **and** `ci_lo > 0`. Always report signed Δ + CI. Do not strengthen Fail from CI-straddle language.

### B4 — Partial family run vs “report all”

Coder “fail-closed family only; still emit broad + hit” conflicts with addendum “report all definitions.” Truncated runs → `status=incomplete` / `family_labels_missing` and **must not** strengthen the sealed Fail or claim “all definitions.”

### B5 — Wrong CLI default paths

- Gap IDs: use `phase0/diamond_phase2/confirm/gap_query_ids.tsv` (not invented `gap_confirm/gap_query_ids.txt`).  
- Family labels: Phase 2 join that exists on LRC (not bare `phase0/labels/family_labels_hmmer.tsv` as silent default).

---

## Non-blocking (fix in same tip cycle)

- Predeclare Jaccard threshold (e.g. &lt; 0.5 → broad-conditional niche language) **or** “science-lead judgment only; no Pass language.”  
- Per-def `n_evaluable`, abstain counts; shared query∩genome intersection with BC3 before Δ; unequal sets cannot support “all defs” strengthening.  
- Hard-lock **k=10 only** (no k-shopping in A).  
- JSON provenance: `code_commit`, input SHA256s, `gap_ids_sha256`, filter N in/out.  
- W5: Q2 empty remains **untested**, not null — say so in E packaging.

---

## Answers to coder asks (science lead / reviewer)

| Ask | Answer |
|-----|--------|
| Tip or amend addendum? | **Amend, then tip** (B1–B5). |
| Binary `precision_at_10_ge_0.5` for strata? | **Yes** — on **broad** labels from sealed per-query; also report continuous mean. |
| CPU-only reuse of gap per-query neighbors? | **Yes for broad MV + broad hit@10 + broad precision@10** after LRC column preflight. Family = mode (b) CPU re-retrieve **or** explicitly named remapping (a). **No GPU extract for A.** |

---

## Tip line (recommended)

```text
Tip: AW  Date: 2026-07-21
Authorize: P0 addendum WITH amendments B1–B5 in
  team_reviews/2026-07-21_coder_reply_post_closeout_plan_critical_review.md
Authorize LRC Workstream A after coder lands 63 + tests + path preflight: YES
Family mode: (b) CPU family-field retrieval, min_family_atlas=5
  [alternate: (a) family_mv_k10_on_broad_neighbors — rename only]
k=10 only; beats_bc3 rule = 54 CI; no MoE Pass from A; no entropy/D1/panel growth
```

---

## Exact next coder steps

1. Patch addendum with B1–B5 (and Jaccard / evaluability / provenance).  
2. Fix CLI defaults to real Phase 2 / diamond confirm paths.  
3. Implement `63` + family sibling path; never overwrite broad columns.  
4. Tests: strata, Jaccard, sealed broad replicate, unequal `n_evaluable`, family-missing → incomplete.  
5. Submit wrapper with hard path preflight (neighbors + hit/precision columns).  
6. Parallel: B stitch checklist only (no confirm seal until A sync).  
7. Hand science lead: commit SHA + LRC preflight one-liner + `sbatch` after tip.

---

## Still forbidden

Entropy GPU / reopen B · D1 · panel expansion · cherry-picking the metric where MoE looks best · treating A as product Pass · sealing `DIAMOND_BC3` before stack artifacts exist.
