# Reviewer → coder: LeAnn handoff status & action list

**Date:** 2026-07-26  
**From:** science reviewer / Anthony  
**To:** coder  
**Branch:** `retrieval-based-pipeline-awang`  
**Purpose:** What is done, what is lacking, and what you must finish before Anthony emails LeAnn / cleans scratch.

---

## Verdict

**Docs + figures are largely ready. Ops handoff is not.**  
LeAnn still cannot fully work from GitHub alone until (1) polished figures are committed, (2) the branch is pushed, and (3) the Google Drive pack exists and is verified.

Do **not** treat “organized README/HTML” as complete handoff.

---

## Framing reminder (do not regress)

| Keep | Avoid |
|------|--------|
| MoE = lasting goal | Shipping DIAMOND / `DIAMOND_BC3` as success |
| DIAMOND/BC3/BLAST = baselines / scoreboard | “Use DIAMOND as primary product” |
| Honest negatives (lost to BC3; gap MoE unsafe; C = `mixed_recovery`) | Softening harm:help or claiming MoE Pass |

---

## What is already good (no need to redo)

| Item | Notes |
|------|--------|
| Root `README.md` LeAnn start path | HTML → HANDOVER → conclusion → artifacts |
| Drive-first path policy in `HANDOVER.md` / HTML | LRC `/global/scratch/users/awang5/...` marked ephemeral |
| MoE-primary conclusion MD | `team_reviews/2026-07-25_internship_project_conclusion_for_reviewer.md` |
| HTML handoff + `conclusion_figures/` | `2026-07-25_moe_handover_summary_for_leann.html` |
| Sealed `team_reviews/artifacts/*` | B / niche / concordant / C / HMMER snippet |
| `team_reviews/README.md` index | Start-here vs dense trail vs `junho/` |
| Repo tidy commit `fcd7dea` | Dropped blank horizontal poster template; trail reviews tracked |
| Figure layout polish (working tree) | Labels/legends cleaned; **not committed yet** |

---

## What is lacking

### L1 — Uncommitted figure polish (blocking for send)

Polished `build_conclusion_figures.py` + regenerated `conclusion_figures/*` are **modified but not committed**.  
LeAnn will not get the clean figures from GitHub until you commit.

**Also untracked / dirty (decide):**

| Path | Action |
|------|--------|
| `team_reviews/2026-07-26_repo_organization_audit.md` | Commit (optional but useful) |
| `team_reviews/fill_jgi_poster_template.py` | **Do not commit** unless intentional (intro copy churn) |
| `phase0/p0a/restore_phase1c_artifacts_from_lrc.sh` | Optional: commit with a one-line “LRC-era helper; prefer Drive pack” note, or leave untracked / delete |

### L2 — Branch not on GitHub (blocking)

Branch is **ahead of `origin` by 5 commits** (as of review). Until push, LeAnn cannot clone the handoff docs/HTML/figures.

### L3 — Google Drive pack not verified on this host (blocking)

Docs describe `leann_handover_<stamp>/` but a complete pack upload is **not confirmed** here. Without Drive:

- No MoE `F*.npy`
- No Phase2 CDS / DIAMOND / HMMER full trees  
GitHub alone is insufficient.

### L4 — LeAnn restore confirmation (blocking before cleanup)

`HANDOVER.md` requires LeAnn to confirm she can **download + untar into a clone** before Anthony deletes scratch. That loop is still open.

### L5 — Soft leftovers (non-blocking)

| Item | Note |
|------|------|
| Dense dated trail (~80 MDs) | Keep; indexed — do **not** mass-delete |
| Root `seal.md` | Already a pointer; leave |
| Artifact seal files still say “product recommendation: DIAMOND_BC3” | Historical seal language OK if README/HTML call it **scoreboard**; do not rewrite sealed JSON numbers |
| Drive link placeholder | Anthony must paste real Drive URL in email |

---

## Coder action list (do in order)

### P0 — Commit figure polish

```bash
cd /clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j
git add team_reviews/build_conclusion_figures.py team_reviews/conclusion_figures/
# optional:
git add team_reviews/2026-07-26_repo_organization_audit.md
# do NOT add fill_jgi_poster_template.py unless asked

git commit -m "$(cat <<'EOF'
Polish conclusion figures for clean labels and legends.

Keep value labels and legends outside data; regenerate fig1–fig5 for LeAnn HTML.
EOF
)"
```

Quick self-check after commit: open HTML from `team_reviews/` and confirm all 5 PNGs load with no overlaps.

### P0 — Push branch

```bash
git push origin retrieval-based-pipeline-awang
```

Confirm remote has: HTML, `conclusion_figures/`, `HANDOVER.md`, conclusion MD, artifacts.

### P0 — Build + upload Drive pack (on gold host with full `phase0/` tree)

```bash
# wherever the full science tree still lives (usually LRC before cleanup)
git pull origin retrieval-based-pipeline-awang
DRY_RUN=1 bash submit/p0a/package_leann_handover.sh
# fix any MISSING_CRITICAL (especially F1/F7, cds_phase2, phase2_panel_genomes.tsv)
INCLUDE_SHARDS=1 INCLUDE_TOPK=1 INCLUDE_GENOMES=1 bash submit/p0a/package_leann_handover.sh
```

Then:

1. Upload **entire** `phase0/archive/leann_handover_<stamp>/` to shared Google Drive.  
2. Paste `INVENTORY.txt` summary (OK vs MISS) into a short note for Anthony.  
3. **Do not** delete LRC scratch.

### P1 — Hand Anthony the LeAnn send kit

One message with:

1. Repo URL + branch `retrieval-based-pipeline-awang`  
2. Drive folder link + stamp name  
3. Paths: `team_reviews/2026-07-25_moe_handover_summary_for_leann.html` + `conclusion_figures/`  
4. Remind: open HTML from `team_reviews/`; untar Drive archives at **repo root**

### P1 — Wait for LeAnn OK

Only after she confirms restore (`phase0/features/F*.npy` present) may Anthony clean `/global/scratch/users/awang5/...`.

### P2 — Optional cleanup

- Delete or document `restore_phase1c_artifacts_from_lrc.sh`  
- Revert or discard `fill_jgi_poster_template.py` dirty intro rewrite  
- Commit this review file if Anthony wants it on the branch

---

## Acceptance checklist (coder → reviewer)

- [ ] Figure polish committed  
- [ ] `git push` done; LeAnn can pull HTML + figures  
- [ ] Drive pack uploaded; `INVENTORY` has no unexplained `MISSING_CRITICAL` for F1/F7/cds_phase2  
- [ ] Anthony has Drive link + stamp name for email  
- [ ] Scratch **not** deleted yet  

---

## One-liner for coder

> **Commit polished figures → push → pack+upload Drive → give Anthony the three send items.** Docs are ready; the handoff is incomplete until GitHub + Drive are both live.
