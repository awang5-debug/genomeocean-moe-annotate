# Critical review — Workstream C BLAST gap ceiling (pre-LRC)

**Date:** 2026-07-22  
**Responds to:** `2026-07-22_blast_gap_ceiling_for_reviewer.md` (commit `848734e`)  
**Impl:** `249c4f5` (`71` / `72` / submit / tests)  
**Tip:** `2026-07-22_blast_vs_moe_on_diamond_gaps_tip.md`

---

## Verdict

**Science tip: accepted. LRC: tip first — amend three wiring issues, then authorize after overnight A/E + `which blastp`.**

Hypothesis, primary cohort, ultra control, product boundary, and “do not block overnight” are sound. Do **not** run full LRC on `249c4f5` as-is: atlas path and BLAST ID hygiene can invalidate the ceiling, and compare soft-scores calls that would still be formal DIAMOND gaps.

---

## Answers to ask-of-reviewer

| # | Question | Answer |
|---|----------|--------|
| 1 | Accept under-search hypothesis? | **Yes** |
| 2 | Primary = `no_raw_alignment`; all-gap secondary? | **Yes** |
| 3 | Require DIAMOND `--ultra-sensitive`? | **Yes** (required control) |
| 4 | Same postmask / MV / bitscore+qcov as `57`? | **Yes** — enforce in **compare** via `is_gap` (search already shares `57` helpers) |
| 5 | Authorize LRC after overnight + `which blastp`? | **Amend first**, then yes |

**Not reopening:** MoE Pass · `DIAMOND_MoE_BC3` · D1 · entropy · panel expansion · `postmask_shortfall` as speed failure.

---

## What is already good

1. **Primary cohort fail-closed** — `select_cohort(primary)` keeps only `phenotypes[q]==no_raw_alignment`; missing phenotype excluded (`n_missing_phenotype` logged).
2. **Search reuses `57`** — `postmask_topk` + `majority_label`, `TOPK`, bitscore/qcov gates, `exclude_same_genus=False` for confirmation atlas.
3. **Ultra arm present** — isolates BLAST vs more-DIAMOND.
4. **Claim flags** — provenance + package set `product_pass_authorized=false`, `moe_as_default_gap_filler=false`.
5. **Overnight not blocked** — separate submit; correct process order.
6. **Tests** — unit coverage for cohort + compare scaffolding (6 claimed).

---

## Blocking amendments (before LRC)

### B1 — Atlas must match `57` confirmation, not `60` retrieval members

`57` confirmation atlas = **all eligible development CDS** (no broad-label filter).  
`60` / `phase2_development_atlas_members.tsv` = eligible development **with evaluable broad labels** (drops `NON_EVAL`).

Submit currently:

```bash
ATLAS=.../phase0/atlas/phase2_development_atlas_members.tsv
# if file exists → --atlas-members (label-filtered)
```

On a normal LRC tree that file exists → Workstream C searches a **smaller / different** DB than the one that defined the gaps. Ceiling becomes incomparable to sealed DIAMOND.

**Fix:** default submit to **omit** `--atlas-members` so `71.build_development_atlas` matches `57`. Record `n_atlas` + SHA; optionally assert against DIAMOND-confirm provenance `n_atlas`. Do not pass `60` members unless explicitly for a documented non-primary sensitivity check.

### B2 — BLAST subject ID hygiene (`-parse_seqids`)

`71.run_makeblastdb` uses `-parse_seqids`. NCBI often emits `lcl|…` (or other prefixed) `sseqid`s; those fail `sid not in atlas_set` in `postmask_topk` and look like a **false empty ceiling**.

**Fix:** drop `-parse_seqids` for plain `cds_id` headers, **and/or** strip common prefixes before join. Add a smoke assert: ≥1 known atlas self/control hit has `sseqid ∈ atlas_set` (or fail closed).

### B3 — Compare must not soft-score sequence-arm “calls”

Tip forbids softer BLAST voting and requires bitscore≥50 / qcov≥0.5. `71` writes `is_gap` with those gates (matching `57`), but `72.broad_correct` / `arm_summary` treat `abstain=0` as called/correct even when `is_gap=1` (weak top hit). Auto-`interpret_primary` can overstate recovery as product-quality fill.

**Fix for sequence arms (`BLAST_gap`, `DIAMOND_ultra_gap`):**

- **Sensitivity hypothesis:** keep reporting `hit_rate` (`n_raw_hits>0`) — this answers under-search.
- **Label / traditional-fill claim:** require `is_gap==0` (or equivalent bitscore+qcov+topk) before counting called/correct.
- MoE/BC3: keep sealed semantics (their own `abstain`).
- Mark `interpret_primary` thresholds (`hit_rate≥0.25`, etc.) as **provisional heuristics**, not locked science — or remove auto-decision until gates match.

---

## Non-blocking (fix before team claims, not before smoke)

| Item | Note |
|------|------|
| Tip metrics | Package lacks explicit `hit_at_10` / `precision_at_10_ge_0.5` on kept neighbors; add before claims |
| Wording | Tip “leave_genus/hard” — confirmation uses `exclude_same_genus=False` + `cluster_70`; say “confirmation development atlas + hard cluster” |
| Runtime | 48h/32cpu for ~3.5k blastp vs full development FAA may be tight; plan smoke timing / shards |
| Family metrics | Tip optional; OK to defer until Phase2 Pfam on these IDs |
| `evalue=1e-3`, `max_target_seqs=1000` | Acceptable if documented; align with DIAMOND confirm defaults in provenance |

---

## Authorized after amend

```bash
# Dori: patch B1–B3 + tests, then push
# LRC (after overnight A/E):
which blastp makeblastdb diamond
# Prefer tiny smoke (≤50 no_raw_alignment IDs) asserting sseqid∈atlas and n_atlas≈57 confirm
sbatch submit/p0a/run_blast_gap_ceiling.sh
# Secondary later: COHORT=all_gaps …
```

**Success for review tomorrow:** provenance shows `57`-parity `n_atlas`, BLAST `sseqid` join OK, primary stratum hit_rate + **gap-gated** precision, ultra vs BLAST note, `product_pass_authorized=false`. Re-read MoE complementarity only after that clean stratum.

---

## Forbidden (unchanged)

MoE Pass · `DIAMOND_MoE_BC3` · softer BLAST voting · “BLAST proves MoE useless” without BC3 · treating `postmask_shortfall` as DIAMOND-speed failure · blocking overnight A/E for C

---

## One-liner

> **Accept tip; block LRC until atlas=`57` (not `60`), BLAST ID join is safe, and compare uses `is_gap` for sequence-arm calls.** Then run after overnight + `which blastp`.
