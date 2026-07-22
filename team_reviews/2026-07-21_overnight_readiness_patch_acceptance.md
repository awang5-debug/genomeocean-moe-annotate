# Patch acceptance — overnight family/remote/E readiness (`3e39015`)

**Date:** 2026-07-21  
**Responds to:** coder ack `2026-07-21_coder_ack_post_concordant_family_remote_E_review.md`  
**Commit:** `3e39015`  
**Parent review:** `2026-07-21_post_concordant_family_remote_E_thorough_critical_review.md`

---

## Verdict

**Accept patches. Tip first, then authorize overnight LRC.**

```bash
export REMOTE_MIN_HIT_RATE=0.90
bash submit/p0a/run_phase2_post_complementarity_bundle.sh
```

All six blocking items from the thorough review are implemented and spot-checked. Product stays `DIAMOND_BC3`; MoE stays non-default-filler; concordance refresh is back in the MoE-value path.

**Tip (required for overnight packaging honesty):** default `REMOTE_MIN_HIT_RATE=0.0` still allows low hit-rate runs to keep status `ok` and mark `external_packaging_complete`. Set `0.90` before submit (env name is `REMOTE_MIN_HIT_RATE`, not `MIN_HIT_RATE`).

---

## Blocking-fix verification

| # | Claimed fix | Evidence | Status |
|---|-------------|----------|--------|
| 1 | `68` no-hit → empty identity, not 0.0; provenance rates; `--max-seqs 300` | `join_predictions` clears identity + `max_atlas_identity_missing=1`; provenance `hit_rate`/`no_hit_rate`; default max-seqs 300 | **Pass** (runtime check: q2 identity `''`) |
| 2 | `69` reads `sets.n_concordant` + MoE-value | Resolves `sets.*` / `niches.q5_n_genomes_with_both`; `moe_value_status` present; sealed dossier → `n=208`, genomes `65`, status `ok` | **Pass** |
| 3 | Family retrieval Phase2-only | Submit errors if `labels_phase2/family_labels_hmmer.tsv` missing; no Phase1 fallback | **Pass** |
| 4 | `63` family hit + precision mandatory | Mode (b) mandatory includes `family_mv_k10`, `family_hit_at_10`, `family_precision_at_10_ge_0.5` | **Pass** |
| 5 | Metadata `.bak` + fill-rate floor | Traditional-labels submit writes `.pre_family_merge.bak.tsv`; `--min-eligible-fill-rate` default 0.50 | **Pass** |
| 6 | Concordant refresh before E | Umbrella: reseal → `concordant_refresh` (`67`) → `decision_package`; `67` adds remote slice, Q2 incomplete guard, `R_family` | **Pass** |

**Tests:** `test_phase2_post_complementarity_bundle.py` + concordant + enrichment — **17 passed** locally (includes no-hit≠remote and `sets.n_concordant` regressions).

---

## Chain accepted (7 stages)

```text
1 HMMER + merge 70 (+ metadata .bak, fill-rate floor)
2 Family retrieval (Phase2-only)
3 Sensitivity 63 (broad trio + family MV/hit/prec)
4 Remote join 68 (no-hit ≠ remote; max-seqs 300)
5 FORCE_REBIND reseal 66 (provenance wired)
6 Concordant refresh 67 (Q2/multidomain, remote slice, R_family)
7 E package 69
```

Aligns with MoE-value goal: finish multi-metric A Fail test **and** re-ask complementarity after Pfam/remote exist.

---

## Answers to science posture

| Question | Answer |
|----------|--------|
| Ready for overnight? | **Yes after** `REMOTE_MIN_HIT_RATE=0.90` |
| Reopen MoE product / D1 / entropy? | **No** |
| What success looks like tomorrow | Artifacts synced: full A status; reseal packaging flags; refreshed concordant dossier; E package with real n_concordant=208 (or updated) and MoE-value section |

---

## Overnight tip (do this)

```bash
export REMOTE_MIN_HIT_RATE=0.90
DRY_RUN=1 bash submit/p0a/run_phase2_post_complementarity_bundle.sh   # optional sanity
bash submit/p0a/run_phase2_post_complementarity_bundle.sh
```

If hit_rate &lt; floor → `incomplete_remote` → `external_packaging_complete=false` (wired in `66`).

After LRC: confirm `hit_rate`, `remote_le_35_broad.n_eligible > 0`, family fill-rate ≥ 0.50; reviewer post-LRC claims only from refreshed dossier (still non-Pass).

---

## Forbidden (unchanged)

MoE Pass · `DIAMOND_MoE_BC3` · D1 · entropy GPU · panel expansion · broad-only niche sales · Phase1 label joins · cherry-picking one family metric.

---

## One-liner

> **Accept `3e39015` — tip `REMOTE_MIN_HIT_RATE=0.90`, then overnight.** Blocking fixes verified; packaging honesty floor required before submit.
