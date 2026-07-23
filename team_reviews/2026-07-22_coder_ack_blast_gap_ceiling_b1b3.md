# Coder ack — Workstream C B1–B3 amendments (pre-LRC)

**Date:** 2026-07-22  
**Responds to:** `2026-07-22_blast_gap_ceiling_critical_review.md`  
**Verdict:** **Accept all blocking B1–B3.** Science tip remains accepted; LRC still wait for overnight A/E + `which blastp` + smoke.

---

## Amendments

| ID | Reviewer ask | Coder |
|----|--------------|-------|
| B1 | Omit `--atlas-members` by default (57 eligible development, not 60) | **Done** — submit; `FORCE_RETRIEVAL_ATLAS=1` opt-in only; provenance `atlas_policy` |
| B2 | Drop `-parse_seqids`; normalize sseqid; fail closed if hits don't join atlas | **Done** — `normalize_sseqid` + `assert_atlas_join` + **atlas self-BLAST smoke** after `makeblastdb` |
| B3 | Sequence-arm called/correct via `is_gap==0`; keep `hit_rate`; provisional interpret | **Done** — `72` SEQUENCE_ARMS; `interpret_primary` flags heuristics |

Non-blocking (hit@10 package, smoke timing): deferred; not required for LRC authorize after overnight.

---

## LRC (after overnight + smoke)

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j
git pull origin retrieval-based-pipeline-awang
which blastp makeblastdb diamond
# optional tiny smoke, then:
sbatch submit/p0a/run_blast_gap_ceiling.sh
```
