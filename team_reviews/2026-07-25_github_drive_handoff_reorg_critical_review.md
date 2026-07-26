# Critical review — GitHub+Drive handoff reorg (`a8b6dd2`)

**Date:** 2026-07-25  
**Commits:** `e71b0ab` (conclusion) → `207c41a` (HTML+figs) → `a8b6dd2` (README/HANDOVER/Drive-first)  
**Branch:** `retrieval-based-pipeline-awang` (**3 ahead of origin** — push before emailing LeAnn)

---

## Verdict

**Accept the reorg.** Durable handoff = **GitHub docs + Drive `leann_handover_<stamp>/`**; LRC absolute paths correctly marked ephemeral. MoE-primary framing preserved in root `README.md` / `HANDOVER.md` / HTML.

**Do not clean LRC until** Drive pack is uploaded **and** LeAnn confirms restore. **Push** the 3 commits first.

---

## What works

| Item | Status |
|------|--------|
| Root `README.md` LeAnn start path (HTML → HANDOVER → conclusion → artifacts) | **Good** |
| Paths policy: GitHub + Drive durable; `/global/scratch/users/awang5/...` ephemeral | **Good** |
| Relative restore paths (`phase0/features/F*.npy`, etc.) | **Good** |
| `team_reviews/README.md` index | **Good** |
| HTML updated to Drive-first (no LRC dependency for finding data) | **Good** |
| Cleanup: duplicate presentation (1), Beto example, slide template, job `.out`s | **Good** (canonical talk `(2).pptx` + poster kept) |
| Phase2 panel scripts added to git | **Useful** for continuation |
| Give-LeAnn triad (repo+branch, Drive link, HTML+figs) | **Correct** |

---

## Blocking before you tell LeAnn “you’re set”

| # | Issue | Action |
|---|--------|--------|
| 1 | **Drive pack may not exist yet** — docs describe packing; handoff is incomplete without an uploaded stamp folder + `INVENTORY` | On gold host: `DRY_RUN=1` then full `INCLUDE_*=1` pack → upload **entire** folder → she confirms download/untar |
| 2 | **Branch not on GitHub** (3 commits ahead) | `git push origin retrieval-based-pipeline-awang` |
| 3 | Cleanup too early | `HANDOVER.md` §6–7: delete scratch **only after** her OK |

---

## Non-blocking polish

| Item | Note |
|------|------|
| `team_reviews/artifacts/README.md` | Still says Workstream B “**product** `DIAMOND_BC3`” and leads with Anthony’s Dori SSH — soft clash with MoE-primary / Drive-first. Soften to “baseline scoreboard seal” and drop Dori-as-entrypoint. |
| Dirty working tree | Uncommitted: `geometry_residual_decision.*`, packer 1-line, `fill_jgi_poster_template.py`, many untracked July-17 reviews — either commit, ignore, or leave; don’t confuse “clean handoff” with a messy status |
| `seal.md` | Still deprecated stub — OK if README points to artifacts (it does) |
| Email body | Paste Drive link + exact stamp folder name + “untar at repo root” |

---

## Feedback to coder (short)

1. **Good job** on Drive-first path policy and README entry point.  
2. **Finish the operational loop:** push + pack + Drive upload + LeAnn confirm — docs alone ≠ handoff.  
3. **One doc tweak:** artifacts README “product DIAMOND_BC3” → “baseline calibration / scoreboard” for consistency with MoE goal.  
4. Optional: scrub remaining “bookmark LRC” vibes in older dated reviews (not required for send).

---

## One-liner for Anthony

> **Accept `a8b6dd2` narrative; push; then make Drive pack real before any scratch delete.** LeAnn gets: repo+branch, Drive folder link, HTML+`conclusion_figures/`.
