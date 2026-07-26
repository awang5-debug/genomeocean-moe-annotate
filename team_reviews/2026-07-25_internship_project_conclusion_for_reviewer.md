# Internship project conclusion — GenomeOcean MoE retrieval annotator

**Author:** Anthony Wang (`awang5`)  
**Date:** 2026-07-25 (reframed 2026-07-25 for MoE-primary science goal)  
**Audience:** science reviewer / project lead  
**Branch:** `retrieval-based-pipeline-awang`  
**Repo:** https://github.com/jgi-genomeocean/genomeocean-moe-j  
**Handoff index:** [`HANDOVER.md`](../HANDOVER.md) · catalog: [`handover/PROJECT_FULL_REPORT.md`](handover/PROJECT_FULL_REPORT.md)

This document is the **scientific closeout** of the summer project: goals, knowledge gaps, data collection, methods, results, **discussion (how to make MoE win)**, limitations, deliverables, and next steps.

**Numeric seals:** prefer [`team_reviews/artifacts/`](artifacts/). Root [`seal.md`](../seal.md) is a **deprecated pointer** — do not use it for numbers.

---

## Framing (read first)

| Item | Position |
|------|----------|
| **Overarching goal** | Build a **MoE-based** retrieval annotator that eventually **beats composition and classical search (DIAMOND/BLAST)** under honest evaluation |
| **What this summer showed** | With **frozen** GenomeOcean MoE routing features + kNN label transfer, MoE **does not yet** beat `BC3_aa` or DIAMOND on the tests we ran |
| **Role of DIAMOND / BC3 / BLAST** | **Strong baselines and diagnostic controls** — not the internship’s intended primary product |
| **Role of “DIAMOND_BC3 Pass”** | An **engineering calibration seal**: how good homology+composition already is on this panel. It is **not** a recommendation to ship DIAMOND instead of pursuing MoE |

---

## Ask of reviewer

| # | Question | Suggested |
|---|----------|-----------|
| 1 | Accept MoE as the lasting project goal, with DIAMOND/BC3 as baselines MoE must beat? | **Yes** |
| 2 | Accept the **negative results** as honest (MoE lost to BC3; gap MoE not safe default; C = `mixed_recovery`)? | **Yes** |
| 3 | Accept discussion next steps as **MoE-improvement research**, not a DIAMOND-product roadmap? | **Yes** |
| 4 | Accept handoff (code + LRC data pack) for LeAnn to continue **MoE** work? | **Yes**, if pack inventory is clean |
| 5 | Anything that forces abandoning MoE as the goal? | **No** — failures motivate better MoE methods |

---

## 1. Executive summary

**Goal.** Use **GenomeOcean MoE** (routing / related representations) for **retrieval-based CDS functional annotation**, aiming to surpass cheap composition (`BC3_aa`) and sequence search (DIAMOND).

**What we built.** End-to-end panel → CDS → labels → MoE feature extract → atlas retrieval → selective prediction, plus stress tests and gap diagnostics against composition and DIAMOND.

**What we found (honest negatives).**

1. Under leave-genus / hard-identity splits, **MoE retrieval did not beat `BC3_aa`** on broad labels.  
2. On formal **DIAMOND gaps**, MoE still **trails composition** (~39% vs ~51% always-correct); concordant MoE-only niches **fail** harm/help tests.  
3. **BLAST** on hard no-hit gaps shows only thin gated recovery (`mixed_recovery`) — classical search is not an easy “fix” for MoE either.  
4. Homology+composition on this panel is already strong (DIAMOND selective ≈ prec 0.98 / cov 0.85; stacking BC3 on gaps reaches cov ≈ 1.0 at prec ≈ 0.91). That sets a **high bar MoE must clear**, not a product we adopt as the end state.  
5. Phase2 **HMMER Pfam** labels are complete (fill_rate ≈ 0.82) so family-level MoE tests can proceed.  
6. Code, seals, and LRC data packs are ready for continuation **toward a better MoE annotator**.

---

## 2. Goals

### 2.1 Primary scientific goal (unchanged)

Deliver evidence and a pipeline toward an annotator whose **core signal is MoE** (routing fingerprints and/or related GenomeOcean representations), competitive with or better than:

- amino-acid composition (`BC3_aa` and related), and  
- classical homology search (DIAMOND / BLAST).

### 2.2 Summer objectives (how we pursued that goal)

- Test whether **frozen** MoE routing/pooling already encodes transferable function beyond composition.  
- Build a reproducible retrieval stack: atlas → kNN / majority vote → abstain on impure neighborhoods.  
- After MoE lost overall, ask whether MoE still helps on **hard cases** (DIAMOND gaps, remote / family strata).  
- Keep evaluation **honest** (identity masks, leave-genus, harm/help, multi-metric sensitivity).

### 2.3 Engineering goals

- LRC-reproducible SLURM pipelines, provenance, sealed artifacts.  
- Hand off GPU-expensive features so the next researcher does not re-extract weeks of MoE matrices.

### 2.4 Non-goals

- Declaring DIAMOND (or DIAMOND+BC3) the **desired long-term product**.  
- Claiming MoE Pass on current evidence.  
- Retraining GenomeOcean from scratch within this internship (optional future work — see Discussion).  
- Treating PGAP names as produced by this project (they are external ground truth).

---

## 3. Knowledge gap

| Gap | Why it mattered for MoE |
|-----|-------------------------|
| MoE routing looked structured in prior GO work | Unclear if that structure **transfers CDS function labels** |
| Composition is a strong, cheap control | MoE must **beat** it, not merely correlate with it |
| DIAMOND already annotates many genes well | MoE must win on **overall** utility and/or on cases search misses — not hide behind homology |
| Broad labels are composition-entangled | May hide MoE gains that appear at **family / remote / curated** labels |
| Frozen features vs trained-for-annotation | Negative results may reflect **feature recipe**, not MoE’s ceiling |

**Question evolution (MoE-centric):**

1. *Does frozen routing MoE beat composition?* → **Not yet.**  
2. *Does it help on DIAMOND-hard genes?* → **Not as a safe default**; signal exists but harm dominates under concordant defs.  
3. *What next?* → **Improve MoE representations, labels, and objectives** until MoE clears composition and search baselines.

---

## 4. Data collection and ground truth

### 4.1 Genomes and CDS

- Frozen **RefSeq** panel genomes (Phase0 small panel → Phase2 expanded confirmation/development split).  
- CDS extract → protein/nucleotide FASTA → metadata (`cds_metadata.tsv`).  
- Identity clusters (MMseqs) for hard splits; train/atlas/query roles.

### 4.2 Ground-truth labels

- GFF product names from NCBI **PGAP** (GeneMark + homology + HMMER family models, etc.) — **external**, not from our DIAMOND or MoE.  
- Mapped to **broad** categories via `broad_label_rules.yaml`.  
- Phase2 **HMMER Pfam** family / multidomain labels completed (job `24229657`, exit 0, ~35.5 h; n_family ≈ 461,720; fill_rate ≈ 0.821) — see `artifacts/phase2_hmmer_labels_lrc.*`.

### 4.3 MoE and baseline features (expensive data)

| Asset | Role |
|-------|------|
| MoE `F1`–`F7`, `F9*` `.npy` | Routing / pooling views (GPU extract on LRC) |
| `BC1`–`BC4` | Composition / simple controls (`BC3_aa` primary) |
| DIAMOND / BLAST hits | **Baselines + gap diagnostics** (not MoE substitutes) |
| Retrieval metrics TSVs | hit@k, precision, coverage, abstain |

Canonical large files live on **LRC**; Drive pack via `package_leann_handover.sh`.

### 4.4 What “abstain” means

A **method decision** (purity / selective search gates), not “NCBI left the gene unlabeled.” Evaluation uses PGAP-derived labels as truth for eligible CDS.

---

## 5. Methods (pipeline arc)

### Phase 0 — MoE retrieval prototype

Extract → identity → splits → atlas → MoE merge → native / hard-identity / hybrid / F9 retrieval and annotator sweeps.

### Phase 1 — Stress MoE vs composition

Composition-weak regimes, pooling ablations, geometry/residual (1C), secondary metrics without moving the goalposts after seeing winners.

### Phase 2 — Harder tests + baselines

Larger panel; DIAMOND as **baseline** to define gaps; MoE vs BC3 on gaps; niche enrichment; concordant rescue; BLAST ceiling as **sensitivity diagnostic**; HMMER family labels for finer MoE evaluation.

**Compute:** Lawrencium (`lr7` / `pc_jgiga`). Code on Dori + GitHub.

---

## 6. Results (locked numbers)

Sources: `team_reviews/artifacts/*` unless noted.

**Figures (MoE-primary closeout):** [`conclusion_figures/`](conclusion_figures/) — regenerate with `python3 team_reviews/build_conclusion_figures.py` (PNG / PDF / SVG).

| Fig | File | Maps to |
|-----|------|---------|
| 1 | [`fig1_baseline_scoreboard`](conclusion_figures/fig1_baseline_scoreboard.png) | §6.2 scoreboard MoE must clear |
| 2 | [`fig2_gap_always_correct`](conclusion_figures/fig2_gap_always_correct.png) | §6.3 gap MoE vs BC3 |
| 3 | [`fig3_concordant_help_harm`](conclusion_figures/fig3_concordant_help_harm.png) | §6.3 harm∶help |
| 4 | [`fig4_workstream_c_ceiling`](conclusion_figures/fig4_workstream_c_ceiling.png) | §6.4 Workstream C |
| 5 | [`fig5_moe_improvement_roadmap`](conclusion_figures/fig5_moe_improvement_roadmap.png) | §7 Discussion |

### 6.1 Phase 0/1 — MoE vs composition

Under leave-genus / hard identity, **MoE views lost to or failed to clearly beat `BC3_aa`** on broad retrieval. Hybrids/F9 did not overturn that.

**Reading for MoE goal:** Frozen routing + kNN is **insufficient** today; improvement must change representation, labels, or learning — not only stitching.

### 6.2 Baseline calibration — how strong are composition and DIAMOND?

| Method | Broad precision | Broad coverage |
|--------|----------------:|---------------:|
| `DIAMOND_only` (selective) | 0.984 | 0.850 |
| `DIAMOND` + `BC3` on gaps | 0.912 | 1.000 |

- Formal gaps: **n = 21,424** / 74 genomes.  
- BC3-on-gap fill alone: prec ≈ **0.51** (n_fill ≈ 19,023).

**Reading for MoE goal:** These numbers are the **scoreboard MoE must beat** (or match with better science on hard cases). They are **not** “ship DIAMOND.”

### 6.3 MoE on DIAMOND-hard genes (gap niche)

- Always-correct on gaps: MoE ≈ **0.39**, BC3 ≈ **0.51** (D2).  
- Oracle lift vs always-BC3 ≈ **0.07** — little headroom from naive MoE/BC3 switching.  
- Concordant MoE-only rescue **n = 208**; Comp-only harm:help ≈ **19.6**.  
- Entropy-weighted MoE arm: **closed** on this evidence.  
- Family multi-metric sensitivity: completed supporting run (`gap_metric_sensitivity.*`); **no MoE Pass**.

**Reading:** MoE is not ready as a gap policy; research should reduce harm and raise MoE-only precision, not declare defeat of the MoE goal.

### 6.4 Classical-search ceiling on hard gaps (Workstream C)

`no_raw_alignment` n = 3471:

| Arm | Hit rate | Gated coverage | Prec@called | n_correct |
|-----|---------:|---------------:|------------:|----------:|
| BLAST | 0.299 | 0.015 | — | 52 |
| DIAMOND-ultra | 0.188 | 0.002 | — | 5 |
| MoE (always-call) | — | 1.000 | 0.286 | 993 |
| BC3 | — | 1.000 | 0.381 | 1323 |

**Reading:** Even BLAST barely clears Phase2 gates on these genes. Hard gaps are **hard for search too** — a place MoE *could* win if representations improve, but current MoE still trails BC3 on correct count.

### 6.5 Phase2 family labels

HMMER complete (see §4.2). Enables family-level MoE evaluation that is less tied to broad composition.

---

## 7. Discussion — why MoE failed *so far*, and how to make MoE win

### 7.1 Why negatives do not end the MoE goal

- We tested **frozen** routing/pooling recipes, not a MoE trained end-to-end for annotation.  
- **Broad** PGAP-mapped labels favor composition-like signals.  
- Gap MoE used the same retrieval recipe that already lost overall — failure can be **recipe + label**, not “MoE cannot work.”  
- Concordant niches are small but **non-zero** — signal to amplify, not ignore.

### 7.2 What MoE must beat (success criteria for successors)

Pre-register before chasing wins:

1. **Beat `BC3_aa`** on broad and/or family retrieval under leave-genus + hard identity (genome-clustered metrics).  
2. **Beat or match DIAMOND** on precision–coverage **or** dominate a powered **homology-hard** stratum where DIAMOND abstains / no-hit, with harm controls.  
3. Report help/harm and multi-metric sensitivity (hit@10, precision@10, family) — no metric cherry-picking.

### 7.3 Concrete directions to improve MoE (priority order)

| Priority | Idea | Why it could beat BC3 / DIAMOND |
|----------|------|--------------------------------|
| **P0** | **Final-hidden / alternate GO representation** (one locked view, SHA before confirm) | Routing Fail ≠ all GO representations Fail; hidden may carry function DIAMOND misses |
| **P0** | **Family / multidomain primary endpoints** now that HMMER labels exist | Broad labels are composition-entangled; family is closer to biological function |
| **P1** | **Annotation-aware fine-tune or probe** on MoE (even lightweight) | Frozen kNN may underuse MoE; supervised heads / contrastive retrieval can target BC3 errors |
| **P1** | **Hard-negative / remote-homology training** (identity-masked pairs, DIAMOND-gap queries as curriculum) | Directly optimize the regime where search is weak |
| **P1** | **Protein-LM ceiling** (e.g. ESM) on the **same** gap IDs | Separates “embeddings can’t win” from “this MoE recipe can’t win” |
| **P2** | **Better labels** (curated subsets, reduce PGAP-name ↔ composition leakage) | Raises ceiling for any learned method |
| **P2** | **Calibrated MoE selective prediction** (abstain when uncertain) aimed at **precision ≥ DIAMOND** on a MoE-called subset | Path to MoE-primary selective annotator without requiring full coverage on day one |
| **P2** | Pooling / window / multidomain-aware aggregation beyond F9 | CDS-scale pooling may be discarding expert structure |
| **P3** | Larger or metagenome-fragment panels **only after** a locked MoE win on current panel | Avoid tip-shopping via panel expansion |

### 7.4 What not to do (keeps MoE goal honest)

- Do **not** redefine success as “ship DIAMOND_BC3.”  
- Do **not** soft-vote BLAST/DIAMOND to fake MoE wins.  
- Do **not** tip D1 length/entropy MoE gap policies without new powered evidence (already failed / fragile).  
- Do **not** claim MoE Pass from small MoE-only counts while Comp-only harm dominates.

### 7.5 Discussion takeaway

This summer **falsified the simplest MoE recipe** (frozen routing → kNN → beat BC3/DIAMOND). It **did not** falsify MoE as the research destination. The bar is high and now quantified; the next phase should change **representation + objective + label grain** until MoE clears that bar.

---

## 8. Limitations

- Broad labels from PGAP product rules → composition-correlated.  
- Frozen MoE checkpoint–specific.  
- Family labels arrived late relative to some gap seals.  
- Remote-identity packaging incomplete at one calibration seal (supporting).  
- C thresholds provisional.  
- Panel = curated RefSeq, not fragments.  
- Large MoE matrices are LRC/Drive, not GitHub.

---

## 9. Engineering deliverables

| Deliverable | Location |
|-------------|----------|
| Code + SLURM | `retrieval-based-pipeline-awang` |
| Sealed results | `team_reviews/artifacts/` |
| Talks / posters | `team_reviews/`, `phase0/reports/` |
| Handoff | `HANDOVER.md`, `team_reviews/handover/*` |
| LRC MoE features + CDS + metrics | Drive pack `phase0/archive/leann_handover_<stamp>/` |

Packer: `submit/p0a/package_leann_handover.sh`.

---

## 10. Next steps (for LeAnn — MoE continuation)

**Do first**

1. Clone branch + Drive pack; verify MoE `F*.npy` present.  
2. Re-read sealed negatives (so new work does not repeat failed recipes blindly).  
3. **Tip a MoE-improvement arm** from §7.3 (recommended start: **hidden representation** and/or **family-primary MoE vs BC3/DIAMOND** with pre-reg).

**Research next (MoE-primary)**

- Lock one hidden (or new) view → confirm vs BC3 and vs DIAMOND strata.  
- Family-level MoE retrieval with harm/help.  
- Optional protein-LM ceiling on the same IDs.  
- Only then consider selective MoE-primary product language.

**Do not**

- Treat DIAMOND+BC3 as the project’s success condition.  
- Re-open failed entropy/length gap policies without new prereg.  
- Confuse PGAP/HMMER ground truth with “our predictor.”

---

## 11. Acknowledgments

GenomeOcean / JGI mentoring and compute (Dori, Lawrencium); prior MoE training foundations; reviewer pressure that forced honest negatives — necessary to improve MoE rather than overclaim it.

---

## 12. One-paragraph abstract

We pursued a **GenomeOcean MoE–based** retrieval annotator for prokaryotic CDS, aiming to surpass amino-acid composition and classical sequence search. With frozen MoE routing features, MoE did **not** beat composition under honest splits, and MoE on DIAMOND-hard gaps failed concordant harm tests. Homology and composition set a high quantified baseline; BLAST on the hardest gaps also recovers little under strict gates. These results falsify the simplest MoE recipe, not the MoE goal. Phase2 Pfam labels and LRC feature packs enable the next stage: better MoE representations, objectives, and label grain so MoE can clear composition and DIAMOND. Code and data are handed off for that continuation.

---

*Companion artifacts: `team_reviews/artifacts/`. Request reviewer acceptance of MoE-primary framing, honest negatives, and MoE-improvement next steps.*
