# Phase 2 panel selection plan — coder owns candidates + 75/75 freeze

**Date:** 2026-07-17  
**Audience:** Coder  
**Roles (locked for Phase 2):** Coder plans, codes, freezes the panel, interprets results, and writes summary/test files. Science lead runs LRC jobs and returns artifacts when finished. Reviewer critiques the coder’s summary files — not live hand-picking of accessions. **No science-lead tip is required after panel freeze.**  
**Why this exists:** `44_build_phase2_panel.py` only assigns roles. A candidates builder is required. Current `phase0/data/genomes_manifest.tsv` has 20 genomes — too small and must stay Phase 1C-only.

---

## Goal

Produce an **immutable** Phase 2 panel:

| Role | N | Use |
|------|--:|-----|
| Development | 75 | Atlas + threshold/gap calibration; leave-genus CV within development only |
| Confirmation | 75 | Sealed queries; atlas = all 75 development genomes; one-shot eval |
| **Total** | **150** | Genus-disjoint between development and confirmation |

Science lead does not invent the list. Coder implements selection from public catalogs under locked rules below, freezes roles with seed `20260717`, and documents the freeze in provenance + a short summary for the reviewer.

---

## Hard rules (do not violate)

1. **Never** select by BC3, DIAMOND, MoE, protein-LM, Pfam-support, or any Phase 1C metric.
2. **One genome per genus** in the final 150 (after genus normalization).
3. **No genus overlap** between development and confirmation.
4. **Exclude all Phase 1C panel genera** (the 20 in `genomes_manifest.tsv`) from Phase 2 entirely — keep Phase 2 independent of the old 4-query-genome story.
5. Prefer **RefSeq complete** bacterial/archaeal genomes with **PGAP** (or equivalent RefSeq) annotation.
6. Record every exclusion count (N in → N out) and provenance hashes.
7. After selection, **report** family-support attrition; do **not** reselect to enrich families.

---

## Data sources (coder downloads)

| Source | Use |
|--------|-----|
| NCBI RefSeq assembly summary (bacteria + archaea) | Assembly quality, length, level, taxid, FTP paths |
| GTDB metadata (latest release used must be pinned in provenance) | Consistent genus/phylum; map assembly → GTDB taxonomy |
| Optional: NCBI taxonomy dump | Fallback if GTDB missing for a few rows |

Pin URLs + file SHA-256 in `phase0/data/phase2_candidates.provenance.json`.

---

## Eligibility filters (apply in order; log attrition)

Keep an assembly only if **all** hold:

1. `assembly_level` ∈ {`Complete Genome`, `Chromosome`} (exclude Scaffold/Contig).
2. RefSeq category representative/reference preferred; if pool is thin, allow other Complete RefSeq with note.
3. `superkingdom` ∈ {Bacteria, Archaea}.
4. Genome length ∈ **[1.0 Mb, 12.0 Mb]** (exclude tiny plasmids-as-genomes and giant outliers unless in `Other_bacteria` quota with note).
5. Contig count ≤ 20 for Complete; ≤ 5 preferred for Chromosome-only.
6. Has protein annotation available via RefSeq (GBFF/GFF with CDS).
7. GTDB (or NCBI) **genus** assigned and non-empty.
8. Not in the Phase 1C excluded-genus set.
9. Deduplicate: one assembly per genus — prefer reference genome, else longest Complete, else lowest GCF accession (deterministic tie-break).

---

## Taxonomic + GC quotas (locked composition)

Reuse project groups from `phase0/schemas/genomes_manifest.md`:

`Proteobacteria`, `Firmicutes`, `Actinobacteria`, `Bacteroidota`, `Cyanobacteria`, `Spirochaetota_or_AT_rich`, `Other_bacteria`, `Archaea`

### Target among 150 selected genomes

| taxonomic_group | Target N | Soft range |
|-----------------|---------:|------------|
| Proteobacteria | 40 | 35–45 |
| Firmicutes | 30 | 25–35 |
| Actinobacteria | 25 | 20–30 |
| Bacteroidota | 20 | 15–25 |
| Archaea | 12 | 10–15 |
| Cyanobacteria | 8 | 6–10 |
| Spirochaetota_or_AT_rich | 8 | 6–10 |
| Other_bacteria | 7 | 5–10 |
| **Sum** | **150** | |

### GC bins (whole-genome GC)

Across the 150, require at least:

| gc_bin | Minimum N |
|--------|----------:|
| `<35` | 15 |
| `35-45` | 25 |
| `45-55` | 40 |
| `55-65` | 25 |
| `>65` | 20 |

If quotas conflict, **taxonomic_group targets win**; record GC shortfalls in provenance (do not cheat by picking high-Pfam genomes).

---

## Algorithm (deterministic)

### Script A — `phase0/p0a/43_build_phase2_candidates.py` (new; coder writes)

1. Download/pin RefSeq + GTDB tables.
2. Apply eligibility filters; write attrition table.
3. Build Phase 1C excluded-genus list from `phase0/data/genomes_manifest.tsv`.
4. One assembly per genus with locked tie-break.
5. Assign `taxonomic_group` and `gc_bin` using existing project rules.
6. **Quota fill:** for each taxonomic_group, sample without replacement using `random.Random(20260717)` among eligible genera in that group until target N (or soft max). If short, borrow from overfull groups only after logging.
7. Enforce GC minima with constrained swaps **within the already-selected taxonomic pools** only (no new performance-based intake).
8. Write:
   - `phase0/data/phase2_candidate_genomes.tsv` (≥150 rows meeting quotas; may write exactly 150 “selected_for_panel” plus a larger eligible pool file if useful)
   - `phase0/data/phase2_candidates.provenance.json`

Minimum columns for candidates TSV:

```text
genome_id, assembly_accession, genus, species, taxonomic_group, gc_content, gc_bin,
assembly_level, total_length_bp, n_contigs, annotation_source, taxid, ftp_path,
phase1c_excluded (False)
```

Prefer `genome_id = assembly_accession` (e.g. `GCF_…`) for Phase 2 to avoid colliding with Phase 1C friendly IDs.

### Script B — existing `44_build_phase2_panel.py`

1. Input = the **exactly 150** selected candidates (or `44` selects 150 from a larger candidate pool using the same seed + taxonomic round-robin — either way must be documented).
2. Assign 75 development / 75 confirmation with:
   - genus-disjoint roles
   - stratified by `taxonomic_group` (round-robin / block randomization with seed `20260717`)
   - roughly balanced GC bins across roles when possible
3. Write `phase0/data/phase2_panel_genomes.tsv` + provenance.
4. Optionally report family-support attrition **after** freeze if metadata exist (never reselect).

### Confirmation atlas/query (already locked)

- Confirmation **atlas** = all CDS from the 75 development genomes.
- Confirmation **queries** = CDS from the 75 confirmation genomes.
- No leave-genus within confirmation.

---

## Phase 1C exclusion list (must automate)

Read genera from `phase0/data/genomes_manifest.tsv` (e.g. Escherichia, Bacillus, Pseudomonas, …) and exclude those genus names (normalize GTDB vs NCBI synonyms where known: e.g. *Borreliella*/*Borrelia*, *Lactiplantibacillus*/*Lactobacillus* if both appear).

If a synonym table is uncertain, exclude both spellings and log it.

---

## Division of labor (matches science-lead instruction to coder)

| Who | Does |
|-----|------|
| **Coder** | Planning + coding for candidates/`43`/`44`; freeze panel; write provenance; interpret selection QC; write summary files and tests for reviewer |
| **Science lead** | Run LRC jobs (download/extract/eval) when coder has prepared scripts/paths; hand back finished artifacts |
| **Reviewer** | Read coder summaries + audit artifacts; give feedback. Does not approve each accession |

**Do not** wait for a tip after freeze. Freeze is coder-owned under these rules.  
**Do not** add/remove genomes because DIAMOND/MoE “needs” them. Fix only clear eligibility bugs, and log every override in provenance.

---

## Deliverables checklist

- [ ] `43_build_phase2_candidates.py` with `--help`, attrition logs, pinned sources
- [ ] `phase0/data/phase2_candidate_genomes.tsv`
- [ ] `phase0/data/phase2_candidates.provenance.json` (URLs, SHAs, seed, exclusion counts)
- [ ] `44_build_phase2_panel.py` run → `phase0/data/phase2_panel_genomes.tsv`
- [ ] Panel provenance: 75/75 counts, genus overlap = 0, taxonomic_group table, GC table, Phase 1C genera excluded
- [ ] Tests: exclusion of Phase 1C genera; genus-disjoint roles; quota smoke on a tiny fake RefSeq slice; seed reproducibility
- [ ] Short summary for reviewer (composition tables + freeze hash); optional prereg addendum pointing at frozen panel hash
- [ ] Clear handoff note for science lead: which LRC stages to run next and expected output paths

---

## Effort / ops note

Candidate building is CPU/network, not GPU. Coder can do it on Dori or a login node with outbound NCBI/GTDB access. Downstream CDS download + GO extraction is LRC work by science lead after the panel is frozen.

---

## One-line instruction for the coder

**You own panel construction end-to-end:** write `43` to select 150 genus-unique RefSeq genomes under the locked taxonomic/GC/eligibility rules (excluding Phase 1C genera), run `44` to freeze genus-disjoint 75/75 roles with seed `20260717`, summarize for the reviewer, and tell science lead which LRC jobs to run next. No tip-after-freeze gate; do not ask science lead for a hand-built candidates TSV.
