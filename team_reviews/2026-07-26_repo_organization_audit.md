# Repo organization audit (LeAnn handoff)

**Date:** 2026-07-26  
**Commit:** `fcd7dea` (on top of Drive-first reorg)

---

## Verdict

**Codebase is in good shape for LeAnn navigation** after cleanup. Entry path is clear; figures and sealed reports match numbers; unnecessary template removed.

| Area | Status |
|------|--------|
| Entry docs (`README` → HTML → HANDOVER → conclusion → artifacts) | **Good** |
| Conclusion figures (5) | **Good** (numbers match seals; fig2 source fixed) |
| Sealed `artifacts/*` reports | **Good** |
| Poster / talk assets | **Good** (canonical kept) |
| Dense dated trail | **OK** — indexed; read on demand |

---

## Figures QA

| Fig | Content | Match seals? |
|-----|---------|--------------|
| 1 | DIAMOND 0.984/0.850; +BC3 0.912/1.000 | **Yes** |
| 2 | MoE 0.389; BC3 0.508; oracle 0.580; lift ~0.07 | **Yes** (source now `gap_niche_tier1_d2`) |
| 3 | Help 208 vs harm 4081 | **Yes** |
| 4 | BLAST hit 0.299 / cov 0.015; MoE 993 vs BC3 1323 | **Yes** |
| 5 | MoE-improvement roadmap (not DIAMOND product) | **Yes** |

---

## Cleanup done this pass

- Deleted local `__pycache__/`  
- Removed blank **`JGI_Poster_Horizontal_42x36_Feb2025.pptx`** from git  
- Softened root **`seal.md`** (scoreboard, not MoE success)  
- Clarified **`team_reviews/README.md`** (start here vs trail vs `junho/`)  
- Fixed fig2 source attribution; regenerated figures  
- Tracked missing Phase2 trail reviews that were sitting untracked  

---

## Left alone (intentionally)

| Item | Why |
|------|-----|
| ~80 dated `team_reviews/2026-07-*.md` | Methods provenance; do not mass-delete |
| `team_reviews/junho/` | Prior training decks — context only |
| `fill_jgi_poster_template.py` dirty intro rewrite | Unrelated poster copy churn — not committed |
| `restore_phase1c_artifacts_from_lrc.sh` | LRC-era helper; optional; still untracked |
| Large plans PDFs at repo root | Useful project plans |

---

## Still required for a complete handoff

1. **Push** (`ahead 5` of origin)  
2. **Drive pack** upload + LeAnn restore confirm  
3. Only then clean Anthony’s scratch  

---

## One-liner

> **Organized and figure-checked** — LeAnn can follow README→HTML; seals/figures consistent; push + Drive still required before cleanup.
