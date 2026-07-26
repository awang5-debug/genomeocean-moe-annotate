# Phase 2 panel freeze — coder's summary

**Date:** 2026-07-17  
**Plan followed:** `team_reviews/2026-07-17_phase2_panel_selection_plan.md`  
**Seed:** `20260717`

---

## Verdict

Frozen **150** genus-unique RefSeq genomes (75 development / 75 confirmation), **excluding all Phase 1C genera** (and listed synonyms). Selection used only assembly quality, length, GTDB taxonomy, and locked taxonomic/GC quotas — **not** BC3/DIAMOND/MoE/Pfam.

| Artifact | Path | SHA-256 (prefix) |
|----------|------|------------------|
| Candidates (150) | `phase0/data/phase2_candidate_genomes.tsv` | see provenance |
| Candidates provenance | `phase0/data/phase2_candidates.provenance.json` | — |
| Panel roles | `phase0/data/phase2_panel_genomes.tsv` | `0ee71c349a4050…` |
| Panel provenance | `phase0/data/phase2_panel_genomes.provenance.json` | — |

Script: `phase0/p0a/55_build_phase2_candidates.py` (plan’s Script A; `43_*` was already taken by PCA diagnostics).

---

## Composition (selected 150)

### Taxonomic groups (exact targets)

| group | N |
|-------|--:|
| Proteobacteria | 40 |
| Firmicutes | 30 |
| Actinobacteria | 25 |
| Bacteroidota | 20 |
| Archaea | 12 |
| Cyanobacteria | 8 |
| Spirochaetota_or_AT_rich | 8 |
| Other_bacteria | 7 |

### GC bins (minima all met)

| gc_bin | N | minimum |
|--------|--:|--------:|
| `<35` | 23 | 15 |
| `35-45` | 35 | 25 |
| `45-55` | 40 | 40 |
| `55-65` | 25 | 25 |
| `>65` | 27 | 20 |

### Roles

- Development / confirmation: **75 / 75**
- Genus overlap between roles: **0**
- Phase 1C genera in panel: **0** (excluded 24 spellings including Borrelia/Borreliella, Lactobacillus/Lactiplantibacillus, etc.)

Role-wise taxonomic/GC counts are in `phase2_panel_genomes.provenance.json` under `role_wise` (documentation only). Assignment is seed-random after taxonomic round-robin, so roles can be uneven — **do not reshuffle**. GTDB `Clostridium_*` placeholders may appear while exact `Clostridium`/`Clostridioides` stay excluded (rule-compliant).

---

## Sources (pinned)

NCBI RefSeq `assembly_summary.txt` (bacteria + archaea) and GTDB `bac120_taxonomy.tsv` + `ar53_taxonomy.tsv` under `phase0/data/phase2_catalog/` with SHA-256 in `phase2_candidates.provenance.json`. Prefer reference/representative Complete/Chromosome assemblies; one genome per genus.

---

## Tests

```bash
python3.11 -m pytest phase0/tests/test_phase2_panel_selection.py phase0/tests/test_phase2_coverage_annotator.py -q
```

---

## What science lead should do next (LRC)

Panel freeze needs **no tip**. Sync panel TSV + fetch script (not `phase2_catalog/`). Then:

```bash
sha256sum phase0/data/phase2_panel_genomes.tsv
# expect 0ee71c349a405025ac779bfa6733496887e115b245a5546e3944bda04b946449

export PHASE2_PANEL=$PWD/phase0/data/phase2_panel_genomes.tsv
export PHASE2_FASTA_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/genomes/phase2/fasta
export PHASE2_GFF_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/genomes/phase2/gff3
bash phase0/p0a/fetch_phase2_panel_genomes.sh          # dry-run
bash phase0/p0a/fetch_phase2_panel_genomes.sh --run    # asserts 150/150
```

When both counts are 150, tell coder; next is CDS extract / DIAMOND wiring.
