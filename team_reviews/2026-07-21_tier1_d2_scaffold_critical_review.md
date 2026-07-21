# Gap niche Tier 1 + D2 scaffold — critical review

**Date:** 2026-07-21  
**Responds to:** `team_reviews/2026-07-21_coder_reply_length_provisional_tier1_d2.md`  
**Commit:** `8ebf068`  
**Scope:** Tip quality only — no LRC Tier 1/D2 numbers yet.

---

## Verdict

**Accept-with-fixes.** Direction is correct: B closed, length provisional, next = Tier 1 + D2, no D1 / entropy GPU / product Pass.

Safe to run the LRC diagnostic job via `sbatch submit/p0a/run_gap_niche_tier1_d2.sh`. Fix the disk-A overwrite and C3 MD gap before treating the tip as sealed; neither blocks the diagnostic run if submit re-emits A then 62.

---

## What the coder got right

1. Accepts review decisions without reopening B or jumping to D1.
2. `56` MD now prints full Q1–Q4; length block includes genome-mean Δ / CI / pooled means; secondary entropy demoted to `secondary_notes`.
3. `62` covers the required stack: D2 oracle, C2 harm by length tertile, C4 phenotype × rescue, length Δ within phenotype and multidomain, C1 sampled cases, C3 genome map (JSON).
4. Claim language in the reply is appropriately weak.
5. Sync path `team_reviews/artifacts/` is the right place for Dori review after LRC.
6. Existing `56` tests still pass (6/6), including direction-aware B close and secondary footnote.

---

## Must fix (tip polish; do not block LRC diagnostics)

### F1 — Prefer disk A over fresh rebuild (high)

In `62_gap_niche_tier1_d2.py`, comment says prefer fresh A; code overwrites with on-disk `gap_niche_enrichment.json` whenever `status==ok`. If `62` is run alone or against a different prediction set, `from_enrichment_a` can disagree with live `rows` used for D2/C2/C4.

**Fix:** Prefer in-memory A from this run. Only use disk when fresh rebuild failed, or require path/checksum match.

### F2 — C3 not in synced MD (medium)

`c3_genome_map` is in JSON but omitted from `render_md`. Team review via MD alone will miss per-genome rescue × length.

**Fix:** Emit a compact C3 table (or top/bottom genomes by rescue / Δ length) in MD.

---

## Should fix soon (non-blocking)

| Item | Note |
|------|------|
| C1 case fields | Missing identity stratum, cluster, Pfam IDs, neighbors vs prior C1 ask — metadata-only sample is a start, not full case studies |
| C2 overall harm | Report overall `moe_harm_rate` on `both∪comp_only`, not only by tertile |
| Tests for `62` | No oracle / tertile / within-stratum / panel_mismatch tests |
| Soft exit on missing inputs | Missing predictions → stub JSON + exit 0; add path preflight in submit or non-zero exit |
| Naming | Reply “C1” = A effect size; reviewer Tier-1 C1 = case studies — keep both labeled to avoid confusion |

---

## Decision tree after LRC sync (unchanged)

Stop / no D1 if any of:

- Length Δ trivial (tiny aa) or CI includes 0 after confounder strata  
- Length explained away by phenotype or multidomain (Δ collapses within strata)  
- C2 harm on long genes ≥ D2 oracle lift vs always-BC3  
- D2 ceiling too small to matter for product  

Only then consider a **dev-only** length tip (still not product Pass).

---

## Still forbidden until Tier 1 + D2 numbers land

- “Defined length niche” / length-conditioned MoE gap policy  
- `DIAMOND→MoE→BC3` product stack  
- Entropy GPU / Workstream B reopen  
- Product Pass language  

---

## LRC next

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j
git pull origin retrieval-based-pipeline-awang
test -f phase0/retrieval_phase2/gap_confirm/gap_moe_vs_bc3_predictions.tsv
test -f phase0/cds_phase2/cds_metadata.tsv
test -f phase0/diamond_phase2/confirm/diamond_per_query.tsv
sbatch submit/p0a/run_gap_niche_tier1_d2.sh
# sync team_reviews/artifacts/{gap_niche_enrichment,gap_niche_tier1_d2}.{json,md} → Dori
```

Verify: `pursue_entropy_weighted_arm: false`; Q3 Δ/CI/means; Q2/GC/Q4; `oracle_lift_vs_bc3`; C2 harm by tertile; length-within phenotype/multidomain.
