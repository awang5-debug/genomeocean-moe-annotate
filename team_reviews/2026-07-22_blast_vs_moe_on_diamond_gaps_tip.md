# Tip — BLAST (sensitivity) arm on DIAMOND gaps vs MoE

**Date:** 2026-07-22  
**From:** science lead / reviewer  
**Status:** **TIPPED for analysis** (do not block overnight family/remote/E)  
**Does not reopen:** MoE Pass · `DIAMOND_MoE_BC3` · D1 · sealed `DIAMOND_BC3` product

---

## Tip line (science lead)

```text
Tip: AW  Date: 2026-07-22
Authorize: Workstream C — BLAST (+ DIAMOND-ultra) ceiling on DIAMOND gaps vs MoE/BC3
Primary cohort: gap_phenotype=no_raw_alignment
Secondary: all confirmation gaps stratified by phenotype
Rules: same postmask / MV@k=10 / bitscore+qcov gates as Phase2 DIAMOND (57)
FORBID: MoE Pass, DIAMOND_MoE_BC3, softer BLAST voting, blocking overnight A/E
```

---

## Motivation

DIAMOND may abstain partly because it trades sensitivity for speed. If so, some “DIAMOND gaps” are recoverable by a slower sequence search (NCBI BLAST), and MoE “rescues” on those genes are not evidence of non-homology complementarity — they are evidence that the **sequence-search reference was under-powered**.

That is a strong alternative hypothesis to MoE-value niches. Test it before interpreting gap MoE wins as biology beyond BLAST/DIAMOND.

---

## Important phenotype fact (do not ignore)

Confirmation gap phenotypes (`gap_niche_enrichment` Q4 join):

| Phenotype | n (approx) | Interpretation |
|-----------|------------|----------------|
| `postmask_shortfall` | ~15554 | DIAMOND **had** hits; cross-genus/cluster mask left &lt; topk |
| `no_raw_alignment` | ~3469 | DIAMOND returned **no** raw hit |
| `low_qcov` | ~2230 | weak coverage after keep |
| `low_bitscore` | ~167 | weak score after keep |

**Sensitivity-for-speed mainly predicts recovery on `no_raw_alignment`.**  
Most gaps are mask/shortfall, not “DIAMOND too fast to see a homolog.” BLAST on the full 21k gap set is still useful as a ceiling, but **primary science is stratified**.

Also: Phase2 DIAMOND already uses `--sensitive` (`57_run_phase2_diamond.py`), not default fast mode. So this is “BLAST vs DIAMOND-sensitive,” not “BLAST vs DIAMOND-fast.”

---

## Locked experiment (Workstream C — sequence ceiling on gaps)

### Cohort

1. **Primary:** gap IDs with `gap_phenotype=no_raw_alignment`  
2. **Secondary (reporting only):** all confirmation `gap_query_ids.tsv`  
3. **Required control:** same queries under DIAMOND `--ultra-sensitive` (isolates “need BLAST” vs “need more DIAMOND sensitivity”)

### Search arms (same atlas, same postmask, same MV@k=10)

**Atlas (locked):** Phase2 **confirmation** atlas = all eligible development CDS (`71.build_development_atlas` / `57`), **not** the label-filtered `60` / `phase2_development_atlas_members.tsv` list. Submit omits `--atlas-members` by default.

| Arm | Tool | Role |
|-----|------|------|
| `BLAST_gap` | NCBI `blastp` vs development atlas FAA | Sensitivity ceiling |
| `DIAMOND_ultra_gap` | DIAMOND `--ultra-sensitive` | Mode control |
| `MoE_gap` | Existing sealed gap MoE preds | Comparator |
| `BC3_gap` | Existing sealed BC3 gap preds | Comparator (already product fill) |

Reuse Phase2 postmask / majority-vote / abstain rules from DIAMOND (`topk=10`, bitscore/qcov gates). Do **not** invent a softer BLAST-only voting rule. Sequence-arm called/correct in compare require `is_gap==0`; keep `hit_rate` (`n_raw_hits>0`) for the under-search hypothesis.

### Success metrics (pre-register; all reported)

On each stratum, for each arm:

- `broad_mv_k10` (primary, matches sealed gap MoE story)
- `hit_at_10`, `precision_at_10_ge_0.5` (sensitivity)
- Family metrics only if Phase2 Pfam labels exist for that ID (same fail-closed as overnight A)

### Decision table (claim boundary)

| Outcome | Interpretation | Product implication |
|---------|----------------|---------------------|
| BLAST recovers many `no_raw_alignment` **and** is correct; MoE≪BLAST | Gaps were under-searched | Consider BLAST- or ultra-DIAMOND-on-gaps as **traditional** fill; MoE still not default filler |
| BLAST recovers alignments but labels wrong / abstains like DIAMOND | Homologs exist but label/MV fails | Not a MoE win; fix search→label path |
| BLAST ≈ DIAMOND (still empty / shortfall) on `no_raw_alignment` | Not a DIAMOND speed artifact | Hard cases remain; MoE complementarity still allowed as **non-product** research |
| MoE-only correct where BLAST also empty | Candidate non-homology signal | Keep non-Pass; strengthen dossier language only if concordant metrics agree |

**Forbidden claims from this arm alone:** MoE Pass; replace `DIAMOND_BC3` with `DIAMOND_MoE`; “BLAST proves MoE useless” without BC3 comparison on the same IDs.

---

## Ops sketch (coder)

1. Extract query FAA for primary (+ optional full gap) IDs.  
2. `makeblastdb` on same atlas FAA used by Phase2 DIAMOND.  
3. `blastp -max_target_seqs` ≥ DIAMOND’s; threads high; e-value / matrix defaults documented in provenance.  
4. Parse to same hit schema as DIAMOND (`qseqid sseqid bitscore qcovhsp`), run shared postmask→MV→predictions.  
5. Join MoE/BC3 gap preds; emit contingency: BLAST-only / MoE-only / both / neither (broad_mv).  
6. Stratify by locked `gap_phenotype`.  
7. Side JSON: tool versions, DB SHA, hit-rate, no-hit rate, walltime.

Scripts: `phase0/p0a/71_blast_gap_ceiling.py`, `phase0/p0a/72_compare_blast_moe_on_gaps.py`,  
`submit/p0a/run_blast_gap_ceiling.sh`.

`blastp` is optional in tools audit — confirm availability on LRC before submit.

---

## Relation to current overnight

**Do not block** the family/remote/E overnight bundle.  
This is a **new tip** after (or parallel to) that chain — it answers a different question (sequence-search ceiling on gaps) than Pfam multi-metric A or remote packaging.

Suggested order:

1. Finish overnight A/remote/concordant refresh/E.  
2. Run Workstream C (primary = `no_raw_alignment`).  
3. Re-read MoE complementarity only after BLAST stratum is known.

---

## One-liner

> **Workstream C tipped:** BLAST + DIAMOND-ultra on DIAMOND gaps, **stratified by `no_raw_alignment`**, same MV rules, vs MoE/BC3; does not reopen MoE product Pass.
