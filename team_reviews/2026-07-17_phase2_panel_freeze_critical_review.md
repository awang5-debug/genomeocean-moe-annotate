# Phase 2 panel freeze — critical review (pre-LRC)

**Date:** 2026-07-17  
**Audience:** Coder / science lead  
**Coder summary reviewed:** `team_reviews/2026-07-17_phase2_panel_freeze_coder_summary.md`  
**Plan:** `team_reviews/2026-07-17_phase2_panel_selection_plan.md`  
**Tests run:** `pytest phase0/tests/test_phase2_panel_selection.py phase0/tests/test_phase2_coverage_annotator.py` → **19 passed**

---

## Verdict

**Panel scientific freeze: Accept.**  
**LRC `--run` as shipped: Hold** until download is pointed at scratch + completeness-checked (manual gates OK for one job).

Verified against `phase0/data/phase2_panel_genomes.tsv` + provenance:

| Lock | Status |
|------|--------|
| N=150 | Pass |
| 75/75 roles | Pass |
| Genus-disjoint roles | Pass (overlap 0; 150 unique genera) |
| Phase 1C exact genera excluded | Pass |
| Taxonomic quotas exact | Pass |
| GC minima met | Pass |
| `panel_sha256` matches file | Pass (`0ee71c349a405025…`) |
| All rows have `ftp_path` | Pass |
| No method/Pfam selection in code path | Pass (by inspection) |

This freeze only supports “panel construction under locked rules.” It is **not** an annotator or MoE result.

---

## Blocking before unattended `--run`

1. **Default download path is under the repo** (`phase0/genomes/phase2/…`), and that path is **not** gitignored (unlike `phase0/genomes/fasta/`). On LRC, set scratch dirs explicitly:
   ```bash
   export PHASE2_FASTA_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/genomes/phase2/fasta
   export PHASE2_GFF_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/genomes/phase2/gff3
   ```
2. **Fetch script lacks gates:** no `panel_sha256` check, no fail if row count ≠ 150, no post-download assert of 150×FASTA + 150×GFF nonzero. Before treating download as done, count files.
3. **Coder summary overclaim (L55):** “Role-wise taxonomic/GC tables are in `phase2_panel_genomes.provenance.json`” — provenance only has pooled counts. Fix summary or regenerate provenance.

None of these invalidate the freeze itself. Science lead can sync the panel TSV and download **with scratch paths + a completeness count**.

---

## Non-blocking (fix in follow-up; do not reselect panel)

1. **Role GC/taxonomy balance** is seed-random after round-robin, not stratified as the plan’s soft wording suggested. Role-wise composition is acceptable but uneven (e.g. confirmation Archaea 5 vs development 7). Document; do not reshuffle post-hoc.
2. **Freeze test is soft:** `test_frozen_panel_files_if_present` returns early if files missing; does not assert GC minima or SHA. Harden with `PHASE2_REQUIRE_FREEZE=1` or always-on asserts for this repo.
3. **GTDB `Clostridium_*` placeholders** (`Clostridium_AD`, `Clostridium_AV`, `Peptoclostridium_A`) are in panel while exact `Clostridium`/`Clostridioides` are excluded — rule-compliant; note as neighborhood residual.
4. **`Spirochaetota_or_AT_rich`** includes AT-rich non-spirochaetes by design — do not overinterpret the bucket name.
5. Sequential `curl`×300 may hit NCBI rate limits; prefer retries/backoff or array jobs, still with final completeness gate.
6. Family-support attrition still `null` — allowed; watch underpowered family metrics later.

---

## What science lead should do on LRC now

1. Sync: panel TSV + provenance + `55`/`44`/`fetch` scripts (not the large `phase2_catalog/` unless needed).
2. Verify hash once on LRC:
   ```bash
   sha256sum phase0/data/phase2_panel_genomes.tsv
   # expect 0ee71c349a405025ac779bfa6733496887e115b245a5546e3944bda04b946449
   ```
3. Dry-run, then download to **scratch**:
   ```bash
   export PHASE2_PANEL=$PWD/phase0/data/phase2_panel_genomes.tsv
   export PHASE2_FASTA_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/genomes/phase2/fasta
   export PHASE2_GFF_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/genomes/phase2/gff3
   bash phase0/p0a/fetch_phase2_panel_genomes.sh          # dry-run
   bash phase0/p0a/fetch_phase2_panel_genomes.sh --run
   ls "$PHASE2_FASTA_DIR"/*.fna.gz | wc -l   # expect 150
   ls "$PHASE2_GFF_DIR"/*.gff.gz | wc -l     # expect 150
   ```
4. Tell coder when both counts are 150; next is CDS extract / DIAMOND wiring — **not** confirmation peeking.

---

## Coder follow-ups (before next summary seal)

1. Correct summary L55 (role-wise tables).
2. Harden fetch: SHA + N=150 + post-count gate; default or document scratch-only.
3. Harden freeze tests (GC + SHA + unique genera; fail if freeze absent when required).
4. Optionally add role-wise counters to panel provenance (documentation only).
5. Do **not** regenerate the panel from live NCBI/GTDB “latest” — this freeze is immutable via TSV + SHA.
