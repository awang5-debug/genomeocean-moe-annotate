# Phase 1B proposal — Composition-weak (BC3-stress) regimes

**Date:** 2026-07-14  
**Audience:** Coder (implement + run); science lead (lock prereg before jobs)  
**Related:** `team_reviews/2026-07-14_phase1_closeout_critical_review.md` (path **B**), Final Plan regimes / `phase0/schemas/decision_gates.md` (G-PASS-10, G-PART-03/04), `phase0/schemas/metrics_dashboard.md`  
**Status:** Design / pre-registration draft — **not** Phase 1 confirmatory results. Do **not** treat exploratory wins as P0-B go.

---

## 1. Why this document exists

Phase 0–1 primary endpoints (full-length CDS, broad / exact Pfam, `leave_genus` · `hard`) are regimes where **amino-acid composition (BC3_aa) is expected to be strong**. MoE routing lost there. That does **not** answer: *are there controlled niches where composition fails and MoE fingerprints help?*

This review specifies **difficult tests for BC3_aa** (composition-weak / remote / fragment regimes) where MoE **may** outperform — including how to build query slices, which genomes/CDS to use, metrics, run order, and win/fail rules.

**Claim under test:** On at least one pre-registered composition-weak regime, PRIMARY_VIEW MoE (locked `F7` mean unless science lead re-locks) beats BC3_aa on paired metrics under the same leakage controls used in Phase 1.

**Null:** MoE ≤ BC3_aa (paired CI does not clear the win rule) on every locked regime below.

**Falsifier:** No MoE win after all locked regimes + multiplicity correction (see §7).

---

## 2. Scientific rationale (why BC3 may fail)

| Regime | Why composition can look weak | Why MoE *might* help (hypothesis only) |
|--------|--------------------------------|----------------------------------------|
| **A. Remote homology slice** | Same Pfam family, but query vs remaining same-family atlas neighbors are distant in AA %id; composition neighborhoods drift | Routing / codon–LM structure might still link remote members if the frozen MoE encodes recoverable patterns |
| **B. Short CDS fragments** | Truncated nt windows destroy full-protein AA bag-of-words geometry | Local router statistics may remain informative on 600–900 bp snippets |
| **C. Hypothetical-but-evidenced** | Broad rules send many proteins to `hypothetical-uncharacterized`; composition still may find AA neighbors that share Pfam | MoE neighbor graph might recover Pfam identity when product text is uninformative |

**Already known (do not re-sell as a new remote-homology win):** Phase 0 `leave_genus` · `very_hard` (exclude `cluster_50`) on **full-pool broad** already showed MoE behind BC3_aa. Regime A below is **stricter and different**: subset queries by **low pairwise AA identity to same-family atlas members**, not just cluster_50 exclusion on all labels.

**Controls that stay mandatory:** `leave_genus` (and report `leave_genome` as secondary). Identity masking remains on for every paired score (default `hard` = exclude co-members of query `cluster_70`; also report `very_hard` = `cluster_50`).

---

## 3. Dataset — genomes and CDS

### 3.1 Primary panel (start here — no P0-B expansion)

Reuse the locked **P0-A 20-genome** panel and existing CDS corpus. Do **not** add genomes until §7 go criteria are met.

| Field | Value |
|-------|------:|
| Genomes | **20** (18 bacteria + 2 archaea) |
| Manifest | `phase0/data/genomes_manifest.tsv` (+ `genomes_manifest.provenance.json`) |
| CDS metadata | Panel table with ~**70,120** annotated CDS rows (eligible subset used for eval) |
| Atlas / query roles | Existing `05_splits.py` roles; primary = `leave_genus` |
| Identity clusters | `identity/identity_clusters_{90,70,50}.tsv` via `04_identity_clusters.py` |
| Family ground truth | HMMER Pfam: `family_labels_hmmer.tsv` / domain architecture from Phase 1 |
| MoE features | Existing merged views; PRIMARY = **`F7`** (mean). Pooling variants are **exploratory only** in this program (multiplicity). |
| BC3 control | Existing `BC3_aa` (20-d AA composition), same standardize + cosine protocol as MoE |

**Genome IDs (locked list):**

`bburgdorferi_b31`, `bsubtilis_168`, `bthetaiotaomicron_5482`, `ccrescentus_na1000`, `cdifficile_630`, `cglutamicum_13032`, `dradiodurans_r1`, `ecoli_k12`, `hpylori_26695`, `hsalinarum_nrc1`, `lplantarum_wcfs1`, `mjannaschii_dsm2661`, `mtb_h37rv`, `paeruginosa_pao1`, `saureus_nctc8325`, `scoelicolor_a32`, `spneumoniae_tigr4`, `synechocystis_6803`, `tthermophilus_hb8`, `vcholerae_n16961`

### 3.2 Eligibility gates (all regimes)

Query CDS must be:

1. `eligible == True` (standard Phase 0 QC: no pseudo/partial/internal stop, length%3==0, `aa_length >= 33`, low ambiguous fraction).
2. Non-empty **scoring label** defined per regime (§4).
3. Atlas support: ≥ **5** atlas CDS with the same scoring label after identity + split exclusions (same idea as Phase 1 family `min_family_atlas`).
4. Logged **N in / N out** per regime filter.

### 3.3 Secondary panel (only if primary regimes are underpowered)

If any locked regime finishes with **n_scored < 500** after filters, science lead may authorize **one** of:

- Soften one filter (document change in prereg addendum), **or**
- Add a pre-registered remote-homology **external query set** (e.g. curated UniProt remote pairs mapped into the same Pfam space) **without** claiming P0-B product scale-up.

Do **not** silently enlarge the 20-genome atlas for a “win.”

---

## 4. Regime designs (locked set)

Implement **three** regimes. Names match Final Plan / schema where possible.

### Regime A — `remote_family` (primary BC3-stress)

**Goal:** Same functional family (HMMER primary Pfam), but composition / near-identity neighbors are unavailable.

**Query set construction:**

1. Start from Phase 1 family-eval eligible CDS (`primary_family_label` from HMMER, atlas count ≥ 5 under `leave_genus`).
2. For each query, consider atlas CDS with the **same** `primary_family_label`, after applying:
   - `leave_genus` atlas mask, and
   - `hard` identity exclusion (`cluster_70`).
3. Compute **global AA identity** (or MMseqs easy-search %id) between query AA and each remaining same-family atlas member. Use the **maximum** id to any such member → `max_same_family_aa_id`.
4. Keep query in remote slice iff:
   - `max_same_family_aa_id <= 40` (locked default; sensitivity: also report 30 and 50 as **secondary**, not win metrics), **and**
   - ≥ 5 same-family atlas neighbors remain after masks.

**Label for scoring:** exact HMMER `primary_family_label` (same as Phase 1B).

**Why this stresses BC3:** Remaining same-label neighbors are remote in sequence space; bag-of-AA geometry is poorly calibrated for distant homologs, while Phase 1 family@10 on the *unfiltered* hard pool already showed composition still finds some AA-similar family mates that this slice removes.

**Implementation notes for coder:**

- Prefer one MMseqs/BLASTp search of all family-eligible query AA vs atlas AA, then join — not N×N Python loops.
- Persist slice table: `phase0/reports/remote_family_query_slice.tsv` with columns
  `cds_id, primary_family_label, max_same_family_aa_id, n_same_family_atlas_after_mask, split_policy, identity_setting`.
- Log histogram of `max_same_family_aa_id` for QC.

### Regime B — `short_fragment_600bp` and `short_fragment_900bp`

**Goal:** Composition loses full-length AA context; compare MoE vs BC3 on **truncated DNA queries** (and matching truncated features).

**Query set construction:**

1. Eligible full-length CDS with length ≥ fragment length + 30 aa equivalent (e.g. nt_length ≥ 900 for 900 bp regime).
2. For each query, extract **one** contiguous nt window:
   - Default: **middle** window of length L ∈ {600, 900} bp, in-frame (start offset multiple of 3).
   - Secondary (exploratory): 5′ and 3′ windows — do **not** pick the best post hoc for the win metric.
3. Translate window → partial AA for **BC3_aa** recomputation on the fragment only.
4. Re-extract or re-pool MoE features on the **same nt window only** (router aggregates over fragment tokens). Do **not** reuse full-CDS F7 vectors for fragment queries (that would leak length/context BC3 never had).

**Label for scoring (locked primary):** `broad` (Level 2), same YAML rules as Phase 0 — so the comparison is comparable to Phase 0 broad@10 at fragment scale.  
**Secondary label:** HMMER primary Pfam of the **parent** full CDS (family@10 on fragments) — report, not win gate unless prereg addendum locks it.

**Atlas:** Full-length atlas CDS (standard Phase 0 atlas), same `leave_genus` · `hard`. (Atlas stays full-length so retrieval answers “does this fragment find the right protein?”.)

**Implementation notes:**

- New feature view IDs e.g. `F7_frag600`, `BC3_aa_frag600` (and 900).
- Fail fast if fragment extraction yield N_out / N_in < 0.5 of eligible long CDS.
- Do not claim F9 window concat success from Phase 1 as this regime — F9 failed on full CDS windows; this is **query truncation vs full atlas**.

### Regime C — `hypothetical_but_evidenced`

**Goal:** Product text is uninformative (`hypothetical-uncharacterized` / similar), but HMMER (or strong Pfam) still assigns a primary family — composition may or may not recover that family; test whether MoE neighbors recover Pfam better than BC3.

**Query set construction:**

1. Broad label ∈ {`hypothetical-uncharacterized`} (and optionally `mixed-ambiguous` as **secondary / exploratory only**).
2. Non-empty HMMER `primary_family_label` with atlas support ≥ 5 under `leave_genus` · `hard`.
3. Prefer consistent Phase 0 broad-rule assignment (do not hand-edit labels).

**Label for scoring:** HMMER `primary_family_label` (not broad — broad is collapsed by design).

**Why this stresses the *product* narrative more than BC3 chemistry:** Broad annotators abstain or dump to hypo; family recovery is the useful claim. BC3 may still win; the point is a **niche where traditional product keywords fail**.

---

## 5. Metrics and scoring

### 5.1 Locked primary metric (all regimes)

Same as Phase 1 paired protocol:

| Item | Spec |
|------|------|
| Retrieval | Cosine kNN on standardized features, **k = 10** |
| Split | `leave_genus` (primary); also log `leave_genome` |
| Identity | `hard` (`cluster_70` exclude) primary; also report `very_hard` |
| Views | MoE `F7` vs `BC3_aa` (regime-specific fragment views for B) |
| **Primary score** | **Binary hit@10**: 1 iff ≥1 of top-10 atlas neighbors shares the scoring label |
| **Paired win** | Per-query MoE − BC3 differences; bootstrap **95% CI**; sign test |
| **Win rule** | Mean Δ > 0 **and** CI_lo > 0 **and** p(sign) < 0.05 (same as Phase 1 prereg) |

Report n_scored, wins/losses/ties.

### 5.2 Locked secondary metrics (must ship in the same report)

These address density / product use and do **not** replace the paired win rule unless science lead re-locks.

| Metric | Definition |
|--------|------------|
| **Precision@10** | (# neighbors with correct label) / (neighbors returned ≤ 10) |
| **Mean Precision@10** | Mean over scored queries; also paired Δ vs BC3 |
| **MRR / first-hit rank** | Use / expose `first_hit_rank` in `08_retrieval.py`; report mean reciprocal rank |
| **Annotator-style** (optional arm) | Majority-vote label + `vote_fraction`; precision among non-abstain calls; coverage = fraction non-abstain |

For Regime A/C (family labels), precision@10 is especially important: absolute binary rates will be low.

### 5.3 Regime-specific extras

| Regime | Extra |
|--------|--------|
| A | Stratify Δ by bins of `max_same_family_aa_id` (≤30 / 30–40 / exploratory 40–50) |
| B | Plot hit@10 and precision@10 vs fragment length {600, 900}; full-length F7/BC3 on same query set as sanity (expect BC3 stronger at full length) |
| C | Head-to-head vs **HMMER** as upper-bound reference (traditional tool gets family from hmmscan by construction — use as ceiling, not MoE win condition) |

### 5.4 What **not** to use as the confirmatory gate

- Best-of-N over pooling views or fragment positions without multiplicity control.
- Aggregate-only Δ without paired CI.
- Pooled metrics that re-include easy near-identity family mates into Regime A.

---

## 6. How to run (coder checklist)

Assume LRC scratch checkout; Dori for code; features already extracted for full CDS.

### 6.0 Preflight

1. Write `phase0/reports/phase1b_composition_weak_preregistration.md` locking §4–§5 (copy from this review; get science-lead OK).
2. `bash submit/p0a/check_moe_overnight.sh` (or project equivalent) before GPU queues.
3. Record git commit in all metric TSVs / summaries.

### 6.1 Shared eval plumbing

Extend retrieval summary path (prefer minimal diffs to `08_retrieval.py` or a thin `28_*` / `29_*` script) to emit **per-query**:

`hit_at_10`, `precision_at_10`, `first_hit_rank`, labels, view, split, identity, `regime`.

Reuse `phase0/lib/paired_stats.py` for MoE vs BC3.

### 6.2 Regime A — remote family

```text
1. Build AA FASTAs for family-eligible CDS (query+atlas).
2. MMseqs easy-search query AA vs atlas AA; keep %id.
3. Join to leave_genus · hard masks → remote_family_query_slice.tsv.
4. Run retrieval_at_k for F7 and BC3_aa on slice only (label=family).
5. Paired stats + precision@10 + MRR → remote_family_eval_summary.md
6. QC: n_scored, id histogram, atlas support failures.
```

**Expected wall time:** mostly search+join CPU; retrieval reuse of existing feature matrices.

### 6.3 Regime B — short fragments

```text
1. Select long eligible CDS; cut in-frame middle windows (600, 900).
2. Write fragment FASTA + fragment CDS id map (parent_cds_id, frag_id, start, end).
3. GPU: extract F7 (or F1∥F5 recipe) on fragments only → F7_frag{L}.
4. CPU: BC3_aa on fragment translation → BC3_aa_frag{L}.
5. Merge into feature store; run 08-style retrieval (queries=fragments, atlas=full CDS).
6. Score broad@10 (+ secondary family@10); paired F7_frag vs BC3_frag.
7. Sanity: same queries, full-length F7 vs BC3 (expect BC3 ≥ MoE as Phase 0).
```

**Note:** Fragment extract is the expensive step — schedule LRC GPU; do not invent new pooling campaigns.

### 6.4 Regime C — hypo-but-evidenced

```text
1. Filter cds_metadata / broad labels → hypothetical-uncharacterized ∩ HMMER primary present.
2. Family retrieval F7 vs BC3 under leave_genus · hard (reuse Phase 1 family machinery).
3. Report n, paired Δ, precision@10; optional annotator abstain rates on this slice.
```

### 6.5 Deliverables (paths)

Suggest under `phase0/reports/`:

| File | Content |
|------|---------|
| `phase1b_composition_weak_preregistration.md` | Locked text |
| `remote_family_query_slice.tsv` | Slice membership |
| `remote_family_eval_summary.md` | Metrics + QC |
| `short_fragment_eval_summary.md` | 600/900 |
| `hypothetical_evidenced_eval_summary.md` | Regime C |
| `composition_weak_decision.md` | Pass/partial/fail vs §7 |

Add a short section to the team HTML/PPTX **only after** prereg + results, labeled exploratory/confirmatory clearly.

### 6.6 Tests

Add or extend `phase0/tests/`:

- Slice builder: remote filter respects id threshold and masks.
- Precision@10 unit test on a tiny fake neighbor table.
- Fragment offsets are codon-aligned.

Run `phase0/tests/test_moe_pipeline_integration.py` if merge/retrieval I/O changes.

---

## 7. Decision rules (go / partial / stop)

Aligned with Final Plan spirit (G-PASS-10 / G-PART-03/04), adapted to **MoE vs BC3_aa** (not only vs DIAMOND):

| Outcome | Rule |
|---------|------|
| **Pass (niche found)** | ≥1 of {A, B@600, B@900, C} meets §5.1 win rule on `leave_genus` · `hard`, with n_scored ≥ 500 (or science-lead waiver logged). |
| **Partial** | MoE wins only on fragments (B) but not A/C → G-PART-03-like; or wins only on remote slice → G-PART-04-like. Product claim must name that niche only. |
| **Fail** | No regime meets win rule. Close path B; return to product reframing (path A) or representation change (F6/F8 / retrain). |
| **Do not scale** | Even on Pass, P0-B genome expansion still needs a **new** prereg; one niche ≠ general annotator. |

**Multiplicity:** Primary win metric is pre-declared: **Regime A first**, then B@900, then B@600, then C. If scanning all four without correction, require CI_lo > 0 on the **pre-declared primary** only for “Pass”; others are supporting.

---

## 8. Pos / neg controls for this program

| Control | Role |
|---------|------|
| **BC3_aa** (full or fragment-matched) | Composition competitive baseline — the thing we stress |
| **BC2_codon** | Secondary composition; useful on DNA fragments |
| **leave_genus + hard/very_hard** | Negative / leakage controls (mandatory) |
| **Full-length same queries (Regime B sanity)** | Positive control that Phase 0 ordering (BC3 ≥ MoE) still holds |
| **Random / shuffled labels** (optional) | Floor for low absolute family rates |
| **HMMER** | Upper-bound family oracle / traditional reference (Regime C), not a MoE substitute in product path |

---

## 9. Scope limits (honesty)

1. These regimes can **rescue a niche claim**; they do **not** erase Phase 1’s negative on the general full-length pool.
2. If MoE still loses on A–C, that strengthens “routing ≠ function even when composition is handicapped.”
3. Hidden-state F6/F8 is **out of scope** here unless science lead adds a separately locked arm with leakage audit.
4. Do not reopen pooling-primary on full-length broad to “help” these regimes.

---

## 10. One-page summary for the coder

1. **Stay on the 20-genome CDS panel** (~70k CDS metadata; eligible subset).  
2. Build three stress regimes: **remote same-Pfam + low AA id**, **600/900 bp fragments**, **hypothetical + HMMER family**.  
3. Compare **F7 vs BC3_aa** with `leave_genus` · `hard`, paired CI win rule.  
4. Ship **binary hit@10 + precision@10 (+ MRR)** every time.  
5. Prereg → run → `composition_weak_decision.md`. No P0-B without a new lock.

---

*Companion to Phase 1 closeout critical review. For implementation, prefer CLI-rerunnable scripts under `phase0/p0a/` and summaries under `phase0/reports/`.*
