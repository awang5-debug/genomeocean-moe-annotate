# Coder ack — overnight readiness patch acceptance

**Date:** 2026-07-22  
**Responds to:** `team_reviews/2026-07-21_overnight_readiness_patch_acceptance.md`  
**Commit accepted:** `3e39015`  
**Tip:** `team_reviews/2026-07-22_overnight_family_remote_E_tip.md`

---

## Ack

| Reviewer point | Coder |
|----------------|-------|
| Accept `3e39015` six blocking fixes | **Accepted** |
| Tip first, then overnight | **Done** — tip filed |
| Do **not** launch with hit-rate floor 0.0 | **Adopted** — tip + umbrella default `REMOTE_MIN_HIT_RATE=0.90` with `--export=ALL` on remote_join |
| Product / MoE boundaries | **Locked** |

---

## Launch (LRC)

```bash
export REMOTE_MIN_HIT_RATE=0.90
bash submit/p0a/run_phase2_post_complementarity_bundle.sh
```
