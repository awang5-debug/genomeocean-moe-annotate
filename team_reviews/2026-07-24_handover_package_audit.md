# Handover package audit (coder vs Anthony’s instructions)

**Date:** 2026-07-24  
**Auditor:** science reviewer / Autopilot  
**Instructions (paraphrase):** Organize scripts/data/values; clearly named folders referred in handover MD; all data files labeled + referred; full narrative report (goal → MoE lost to composition → MoE on DIAMOND fails); pack on LRC; Drive/laptop if too big for GitHub (512 GB OK).

---

## Verdict

**Good scaffold — not yet ready to treat as “done.”**  
Coder delivered the right *shape* (checklist + full report + data-status + named LRC packer). Several **accuracy / completeness gaps** should be fixed **before** you rely on Dori/LRC cleanup or send LeAnn the Drive link.

| Gate | Status |
|------|--------|
| Narrative arc (goal → MoE&lt;BC3 → DIAMOND-gap MoE value) | **Pass** |
| Clear archive names + MD cross-refs | **Pass** |
| Script catalog | **Mostly pass** (banded; not every `.sh` line-item) |
| Every key data file labeled + referred | **Partial** (wrong panel filename; stale artifact README; thin sealed numbers) |
| Pack everything on LRC | **Not verified here** — docs tell you to run packer; confirm `DRY_RUN` + full pack on LRC |
| GitHub vs Drive split | **Pass** (conceptually) |
| Push / discoverability for successor | **Fail until fixed** (branch ahead; root README still Junho training) |

---

## What coder got right

1. **`HANDOVER.md` (root)** = transfer checklist; **`team_reviews/handover/PROJECT_FULL_REPORT.md`** = narrative + catalogs; **`DATA_STATUS.md`** = Dori ≠ LRC honesty. Matches your “another summary file” ask.
2. **Story arc** is correct and claim-safe: MoE lost to `BC3_aa` → ask complementarity on DIAMOND gaps → product **`DIAMOND_BC3`** → C **`mixed_recovery`** → no MoE Pass / no `DIAMOND_MoE_BC3`.
3. **`package_leann_handover.sh`** uses clearly named buckets (`00_docs_…` … `05_hmmer_…`), `LABEL.txt`, `README_START_HERE.md`, `INVENTORY.txt`, `CHECKSUMS.sha256`, Drive guidance, 512 GB note.
4. Presentation / seal / C result paths cited in `HANDOVER.md` §2 mostly **exist on Dori**.
5. Correct warning: **do not treat Dori clone as data handoff**; package from LRC.

---

## Blocking / fix-before-send

### 1. Confirm LRC pack actually ran (your “pack everything on LRC”)

Docs *describe* packing; this audit cannot see `/global/scratch/.../phase0/archive/leann_handover_*`.  
**Do on LRC before Drive upload:**

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j
git pull origin retrieval-based-pipeline-awang   # after you push
DRY_RUN=1 bash submit/p0a/package_leann_handover.sh
INCLUDE_SHARDS=1 INCLUDE_TOPK=1 INCLUDE_GENOMES=1 bash submit/p0a/package_leann_handover.sh
# then read INVENTORY.txt / MISSING_CRITICAL / README_START_HERE.md
```

If `F1.npy` / `F7.npy` / `cds_phase2` show `MISSING_CRITICAL`, the handoff is incomplete even if docs look polished.

### 2. Push handover commits (branch was **ahead 4** at audit)

LeAnn cannot get `HANDOVER.md` / packer / full report from GitHub until you push `retrieval-based-pipeline-awang`.

### 3. Packer wrong panel path

`package_leann_handover.sh` copies `phase0/data/phase2_panel_manifest.tsv` — **that file does not exist**.  
Canonical panel is **`phase0/data/phase2_panel_genomes.tsv`** (used by DIAMOND / BLAST submits). Also consider packing `phase2_candidate_genomes.tsv` + provenance if present.

### 4. Root `README.md` does not point to the internship handoff

Root README is still the **Junho MoE-training** story. Successor landing on GitHub will miss retrieval Phase0–2 work.  
**Add a short top blurb:** branch `retrieval-based-pipeline-awang` → start at `HANDOVER.md` + `team_reviews/handover/PROJECT_FULL_REPORT.md`.

### 5. `team_reviews/artifacts/README.md` is stale

Still only Tier1+D2 / Workstream A partial. Missing index rows for:

- `phase2_diamond_bc3_confirm.*` (B seal)  
- `moe_concordant_rescue_dossier.*`  
- `blast_gap_ceiling.*` (C)  
- updated `gap_metric_sensitivity.*`

Successor will think sealed B/C aren’t synced.

---

## Important but non-blocking

| Issue | Why it matters | Suggested fix |
|-------|----------------|---------------|
| **Full report lacks sealed numbers** | Narrative is strong; LeAnn still needs one table of headline metrics (DIAMOND_BC3 prec/cov, gap MoE vs BC3, concordant n, BLAST hit_rate/coverage) | Add a “Locked results at a glance” section citing `team_reviews/artifacts/*` |
| **F6** | Schemas mention F6; packer copies F1–F5,F7,F9 but not F6 | On LRC: if `F6.npy` never built, say so in DATA_STATUS; if it exists, add to packer |
| **Doc map omits C critical review** | `2026-07-23_blast_gap_ceiling_results_critical_review.md` exists | Add to `HANDOVER.md` §8 |
| **`poster_assets/`** | Used for poster figs; only PPTX listed in §2 | One line under presentations or “also `team_reviews/poster_assets/`” |
| **HMMER job `24229657` status** | Still written as “may be running” | `squeue`/`sacct` on LRC; update HANDOVER §5.5 before emailing LeAnn |
| **LeAnn LBL username** | ACLs can’t finish | Confirm before `setfacl` / rsync dest |
| **Dirty uncommitted files on Dori** | `geometry_residual_decision.*`, possibly churned `gap_metric_sensitivity.*` | Decide commit vs revert before freeze |
| **Tarball ≠ code** | Packer does not include `phase0/p0a`, `lib`, `submit` | OK **if** README stresses: clone branch first, then untar into clone (already implied — bold it) |
| **Phantom `team_reviews/handover/HANDOVER.md`** | NFS `ls` glitch earlier; `find` only has DATA_STATUS + PROJECT_FULL_REPORT | Keep **single** checklist at repo root `HANDOVER.md` (current intent) |

---

## Against your instruction checklist

| Your ask | Coder status |
|----------|--------------|
| Folders clearly named / labeled | **Yes** (`leann_handover_<stamp>/`, `00_`…`05_`, `LABEL.txt`) |
| Referred in handover MD | **Yes** (root + full report §7) |
| Data files clearly labeled + referred | **Mostly** — fix panel filename; refresh artifacts README; add headline numbers |
| Full detail report (goal, steps, progression, scripts, results) | **Yes on story/scripts**; **weak on numeric results / plots index** |
| Pack on LRC | **Script ready; execution not verified in this audit** |
| Too big for GitHub → laptop/Drive | **Correctly guided** |

---

## Recommended order for you (Anthony)

1. Fix packer panel path + artifacts README + root README pointer (coder or you).  
2. Push branch.  
3. On LRC: `DRY_RUN=1` then full `INCLUDE_*=1` pack; read `MISSING_CRITICAL`.  
4. Update HMMER job line in `HANDOVER.md`.  
5. Upload `leann_handover_<stamp>/` to shared Drive; email LeAnn: Drive link + git URL/branch + “start at `HANDOVER.md`” + product table.  
6. Only then ACL/rsync + cleanup.

---

## One-liner

> **Handover docs/packer are the right idea and mostly accurate; do not ship until LRC pack is run and checked, panel path is fixed, GitHub is pushed, and root README / artifacts index point LeAnn at the internship work.**
