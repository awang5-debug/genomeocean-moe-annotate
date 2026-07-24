# Critical review — Workstream C BLAST gap ceiling **results**

**Date:** 2026-07-23  
**Responds to:** `2026-07-23_blast_gap_ceiling_results_for_reviewer.md`  
**Code at run:** `85c2e36` (B1–B3) · LRC job `24212432`  
**Tip / pre-LRC:** `2026-07-22_blast_vs_moe_on_diamond_gaps_tip.md`, `2026-07-22_blast_gap_ceiling_critical_review.md`

---

## Verdict

**Accept primary closeout as `mixed_recovery` (non-product).** Workstream C primary is **closed for product decisions.** Do **not** tip MoE Pass, `DIAMOND_MoE_BC3`, or BLAST-on-gaps as product from this arm. Optional `COHORT=all_gaps` is **not required**; prefer finishing overnight A/remote/E.

**Caveat:** `team_reviews/artifacts/blast_gap_ceiling.{md,json}` are **not yet on Dori** in this workspace. Numbers below are accepted from the for-reviewer summary + internal consistency with sealed MoE/BC3 niche tables; **sync artifacts before external talks**, then spot-check JSON once.

---

## Answers to ask-of-reviewer

| # | Question | Answer |
|---|----------|--------|
| 1 | Accept **`mixed_recovery`** (provisional thresholds)? | **Yes** |
| 2 | Under-search **partial** (hit_rate ~0.30) but gated coverage ~1.5% does **not** clear traditional fill / explain MoE? | **Yes** |
| 3 | MoE & BC3 dominate correct labels vs BLAST; **BC3 > MoE**? | **Yes** |
| 4 | Close C primary non-product; no MoE Pass / no `DIAMOND_MoE_BC3`? | **Yes** |
| 5 | Next: all-gap secondary vs stop C / wait A/E? | **Stop C for product; wait A/E.** All-gap secondary optional only for dossier completeness |

---

## What checks out

1. **B1–B3 shipped in `85c2e36`** — submit omits `--atlas-members` by default; no `-parse_seqids` + sseqid normalize + atlas join smoke; compare uses `is_gap==0` for sequence arms; thresholds marked provisional.
2. **Decision matches tip middle row** — raw recovery without gated dominance → `mixed_recovery`, not `under_searched_gaps` product redesign and not “BLAST empty like DIAMOND.”
3. **MoE vs BC3 contingency is a strong QC fingerprint** — reported `764 / 229 / 559 / 1917` on n_eval=3469 matches the sealed `no_raw_alignment` MoE-vs-composition table from gap niche work. Same stratum, same sealed preds.
4. **Claim hygiene in the for-reviewer note is good** — careful one-liners table; product flags false; forbids soft voting and “BLAST proves MoE useless.”
5. **Ultra control did its job** — ultra hit_rate 0.188 &lt; BLAST 0.299 and almost no gated calls → “more DIAMOND sensitivity” ≠ BLAST ceiling on this set, and neither is a product fill path from these numbers.

---

## Blocking issues

**None for primary closeout** (pending artifact sync to the review workspace / GitHub before citing externally).

---

## Non-blocking / soft notes

| Item | Note |
|------|------|
| **Sync artifacts** | Copy LRC `blast_gap_ceiling.{md,json}` (+ provenance if useful) into `team_reviews/artifacts/` and commit before slides/email |
| **Precision = 1.0 on n=52** | Point estimate only; do not sell as “BLAST is perfectly precise when it calls.” Prefer “52/52 gated-correct on this stratum (small n).” |
| **Why hits fail gates** | Still open research: of ~30% with raw hits, how many fail topk vs bitscore vs qcov? Optional follow-up table from `BLAST_gap_per_query.tsv` — not required to close C |
| **hit@10 / precision@10** | Still missing vs tip wishlist; not needed to close primary given gated coverage already answers traditional-fill |
| **n=3471 vs prior phenotype ~3469** | Trivial; ignore |
| **Framing** | Keep coder’s preferred wording: MoE has more **gated-correct labels** than BLAST; BLAST has more **raw hits** than ultra. Do not say unqualified “MoE beats BLAST on DIAMOND gaps.” |

---

## Science read (locked language)

On confirmation **`no_raw_alignment`** gaps (~3.5k):

- **Partial under-search is real** (BLAST raw hit_rate ~0.30; ultra ~0.19).  
- **Traditional sequence fill under Phase2 gates is not** (BLAST gated coverage ~1.5%, n_correct=52).  
- **Composition (BC3) still leads MoE** on correct count on this stratum; MoE still far ahead of gated BLAST.  
- Therefore: sensitivity-for-speed does **not** license replacing BC3/MoE research with BLAST-on-gaps as product, and does **not** reopen MoE Pass.

Product stack remains **`DIAMOND_BC3`**. MoE default gap filler remains **closed**.

---

## Next (authorized)

| Priority | Action |
|----------|--------|
| P0 | Sync `blast_gap_ceiling` artifacts to Dori/GitHub |
| P1 | Continue overnight **HMMER → family / remote / E** (do not block on C) |
| P2 | Skip `all_gaps` unless someone needs phenotype-wide ceiling for the dossier |
| P3 | Optional: gate-failure breakdown on BLAST hits with `is_gap=1` (research-only) |

---

## Suggested reply to coder

> Accept `mixed_recovery` on primary `no_raw_alignment`. Workstream C closed for product. Sync artifacts; no all-gap secondary required. Proceed A/E; keep MoE complementarity non-Pass.

---

## One-liner

> **Accept C primary:** partial BLAST under-search, almost no gated traditional fill; BC3 > MoE ≫ BLAST on correct labels; product unchanged.
