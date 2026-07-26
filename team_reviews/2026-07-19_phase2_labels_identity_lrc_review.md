# Phase 2 labels + identity — LRC results review

**Date:** 2026-07-19  
**Audience:** Science lead / coder  
**Job:** `p0a_phase2_labels_id_24058264`  
**Inputs:** `phase0/cds_phase2/` (150 genomes; prior extract accepted)

---

## Verdict

**Accept this stage.** Broad labels + MMseqs identity (90/70/50) completed cleanly on the frozen Phase 2 CDS set. Safe to proceed to **DIAMOND-dev** (development genomes only).

This is **not** a DIAMOND, gap-gate, or product result.

---

## What the logs show (verified against pasted LRC output)

| Check | Result |
|-------|--------|
| Genomes | 150 |
| CDS rows | 575,500 |
| Eligible | 562,550 (~97.8%) |
| `with_broad_label` | 575,500 |
| `with_cluster_70` | 562,550 (0 missing) |
| Cluster files | 90 / 70 / 50 written (~63M each) |
| Broad labels file | written (~57M) |
| Job exit narrative | `=== labels/identity done ===` |

Identity cluster counts are coherent (stricter identity → more clusters):

| Threshold | Clusters | Members |
|-----------|---------:|--------:|
| 90% | 543,670 | 562,550 |
| 70% | 479,588 | 562,550 |
| 50% | 343,711 | 562,550 |

Broad-label category mix is dominated by `mixed-ambiguous` and `hypothetical-uncharacterized` — expected for PGAP product text; not a failure.

---

## Important: `split_*` are secondary

The job ran `05_splits.py --phase P0-A`, which writes `splits_random` / `leave_genome` / `leave_genus` with P0-A atlas/calibration/query **counts**. That matches the submit script comment:

> Phase 2 development/confirmation roles stay in `phase2_panel_genomes.tsv` (`phase2_role`). `split_*` from `05_splits` are secondary; `cluster_*` are required for identity masking.

**Do not** treat those P0-A-style CDS splits as the Phase 2 75/75 design. Confirmation atlas/query remains:

- atlas = all **development** genomes  
- queries = sealed **confirmation** genomes  
- no within-confirmation leave-genus  

Joint clustering over all 150 is appropriate so `cluster_70` hard-mask IDs are consistent across roles.

---

## Non-blocking notes

1. ~13k ineligible CDS (`excluded` in splits) — normal eligibility filter; ensure DIAMOND/eval use eligible only.
2. MMseqs tmp left under `identity_phase2/tmp` — delete on LRC if disk is tight (log already says so).
3. Checklist on Dori should mark labels+identity **done** once coder seals a short summary; science lead can already hand these paths back.

---

## What science lead should do next

1. Paste this job summary to the coder (paths below).
2. Wait for coder DIAMOND-dev submit helper / sync, then run **development-only** DIAMOND (not confirmation yet).
3. Do **not** peek at confirmation metrics or retune thresholds on confirmation genomes.

### Paths to return

```text
phase0/cds_phase2/cds_metadata.tsv          # now has broad_label + cluster_* (+ secondary split_*)
phase0/labels_phase2/broad_labels.tsv
phase0/labels_phase2/broad_label_rules.provenance.json
phase0/identity_phase2/identity_clusters_{90,70,50}.tsv
phase0/splits_phase2/splits_*.tsv           # secondary only
phase0/splits_phase2/splits.provenance.json
phase0/logs/p0a_phase2_labels_id_24058264.{out,err}
```

### One-line handback for coder

`labels/identity OK: genomes=150 cds=575500 eligible=562550 with_broad_label=575500 with_cluster_70=562550; ready for diamond-dev on development role only.`
