# Geometry / residual / traditional-reference plan — review response (2026-07-15)

**Parent:** `team_reviews/2026-07-15_geometry_residual_advisor_methods_plan.md`
**Coder stance:** **Accept most**; **deny** a few traps; **add** a traditional
sequence-search reference as Claim **G3** (science lead asked for all three strands).

---

## Overarching project goal (locked)

Build an honest **retrieval-based functional annotator** from **frozen GenomeOcean MoE routing**, and decide whether MoE should **replace**, **sidecar**, or **cede** amino-acid composition (**BC3_aa**) under `leave_genus` · `hard` on the 20-genome panel.

Phase 0–1 already answered the **replace** claim: **No** (F7 ≪ BC3 on broad / family / multidomain).
This next phase asks: (1) was that partly a **geometry / dim** artifact, (2) does MoE still have **residual value beside BC3**, and (3) where do both sit beside a **traditional sequence-search reference** (DIAMOND).

---

## Accept / deny table

| Item | Stance | Notes |
|------|--------|-------|
| Claims G1 (geometry) + G2 (residual) | **Accept** | Core of Phase 1C |
| Metrics: hit@10 + precision@10 + MRR; paired CI | **Accept** | Same language as Phase 1 |
| PCA fit on atlas/calibration only | **Accept** | Hard requirement |
| Dim-match primary = `F7_pca20` vs BC3 broad | **Accept** | Lock before LRC |
| Block ablations (F2/F5, early/late layers) | **Accept** | Interpretable |
| Single-coord anonymous drop / blind UMAP retune | **Deny** | Multiplicity / uninterpretable |
| More pooling as primary | **Deny** | Already falsified |
| P0-B expansion | **Deny** | Needs new locked win first |
| UMAP/Leiden as Pass metric | **Deny** | Diagnostic only (Accept as diagnostic WP) |
| Per-layer noise for all 12 layers as confirmatory | **Deny as confirmatory** | **Accept as exploratory** CLI (`--exploratory-noise`) |
| Classification probe concat vs BC3 | **Accept** | G2 win rule |
| Junho continuity framing | **Accept** | Coarse channel ≠ annotator |
| WP0 rebuild_A / abandon B | **Accept separately** | Does not block WP1 coding; still open on LRC |
| **DIAMOND sequence-search reference (family@10)** | **Accept as G3** (addendum) | Not numbered in parent plan; added as WP7 / Claim G3 |

---

## Research questions this phase must answer

1. **RQ-G1.** After locking dim-matched PCA (`F7_pca20`) and pre-registered block ablations, does MoE beat BC3_aa on leave_genus · hard · hit@10 (broad primary; family supporting)?
2. **RQ-G2.** Does concat(BC3 ∥ F7_pca20) improve macro-F1 over BC3-only on CDS labels under leave-one-genome CV?
3. **RQ-G3.** On the same query pool / family labels, where do F7 and BC3 sit vs DIAMOND top-10 family retrieval (traditional reference)?
4. **RQ-D (diagnostic).** Do UMAP/Leiden maps of MoE vs BC3 show taxonomy/function structure consistent with Junho’s coarse-channel story — without treating plots as a Pass?

Falsifiers: G1 Fail documents “geometry did not rescue kNN.” G2 Fail → no
residual sidecar lift. G3 places both methods beside a classical search reference;
DIAMOND is not a mathematical or biological upper bound.

---

## Implementation map

| WP | Scripts |
|----|---------|
| Prereg | `phase0/reports/phase1c_geometry_residual_preregistration.md` |
| WP1 | `36_build_reduced_views.py` |
| WP2 | `37_build_ablated_views.py` |
| WP3 | reuse `08_retrieval.py` + `38_geometry_retrieval_summary.py` |
| WP4 | `39_probe_beyond_bc3.py` |
| WP5 | `40_routing_umap_leiden_report.py` |
| WP6 | `41_geometry_residual_decision.py` |
| WP7 (G3) | `42_diamond_family_ceiling.py` |
| Submit | `submit/p0a/run_geometry_residual_phase1c.sh` |
| Tests | `phase0/tests/test_geometry_residual_views.py` |

---

## Explicit non-goals

- Reopening Phase 1 full-pool Fail as provisional.
- Scaling to P0-B.
- New pooling campaign.
- F6/F8 without a dated leakage arm.
