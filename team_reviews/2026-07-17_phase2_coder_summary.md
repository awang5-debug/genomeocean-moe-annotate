# Phase 2 coder's summary

**Date:** 2026-07-17  
**Branch / Dori HEAD (scaffold):** `55ca916` (+ uncommitted Phase 2 scaffold)  
**Phase 1C G1 provenance:** `9a1eecc`  
**Operator split:** coder plans/codes/writes **coder's summaries** on Dori; AW runs LRC jobs and returns artifacts; reviewer critiques coder's summaries.

---

## Executive verdict

1. **Phase 1C routing closeout stands:** G1 Fail; G2 did not establish residual lift; G3 incomplete post-mask shortfall. Routing is not a primary annotator.
2. **Win/harm (exploratory):** multi-genome multi-metric MoE-only niche exists on the locked 20-genome panel → **hypothesis only** to preregister confirmation of `DIAMOND → MoE(F7_pca20) → BC3`.
3. **Tip recorded:** AW / 2026-07-17 — allows confirmation-arm **planning/coding** and MoE-view lock; **not** a product/deployment lock.
4. **Phase 2 scaffold:** gates fail-closed; `audit_ready=true` after G1 TSV restore; **14/14** unit tests pass. Heavy extraction / DIAMOND writers still pending (LRC).

---

## Win/harm numbers (primary: F7_pca20 · broad · hard)

| cell | n |
|------|--:|
| MoE-only | 283 |
| BC3-only | 787 |
| both | 3533 |
| neither | 460 |
| multi-metric MoE wins | 283 |
| genomes with multi-metric wins | **4 / 4** |

BC3 still wins more MoE-only contrasts than MoE does. Niche claim is “MoE-only wins exist on every query genome and pass floors,” not “MoE dominates.”

**Locked MoE gap view:** `F7_pca20`  
Artifacts: `phase0/reports/moe_win_harm_audit.md`, `.json`, `moe_win_harm_joined_per_query.tsv`  
Lock: `phase0/calibration/phase2_moe_gap_view_lock.json`

---

## What is locked in config / prereg

| Item | Value |
|------|--------|
| Confirmatory product gate | **broad** precision–coverage |
| Family | supporting only |
| Power floors | ≥200 gap queries; ≥20 confirmation genomes with gap → else `underpowered` |
| Gap MoE/GO Pass | requires `gap_gate.beats_bc3` + confirmation `ci_lo > 0` |
| Protein-LM | `esm2_t33_650M_UR50D` mean pool — external reference only |
| Panel | 75/75 genus-disjoint (candidates TSV **not yet assembled**) |

---

## Tests

```text
python3.11 -m pytest phase0/tests/test_phase2_coverage_annotator.py -q
# 14 passed
bash phase0/p0a/run_phase2_smoke.sh
# smoke OK
```

---

## Next work packages (ordered)

| # | Who | Work |
|---|-----|------|
| 1 | Coder | Build / document Phase 2 **candidate genome list** (≥150 genera) → freeze with `44` |
| 2 | LRC (AW) | After panel freeze: labels, identity, DIAMOND-dev, calibrate |
| 3 | LRC (AW) | MoE-gap (`F7_pca20`) + GO-hidden + protein-LM **on DIAMOND gaps only** |
| 4 | Coder | Attach `gap_gate` (`54`), evaluate, write **coder's summary** |
| 5 | Reviewer | Critique coder's summaries; no deployment wording without sealed-panel Pass |

---

## Explicit non-claims

- Tip ≠ shipping DIAMOND→MoE→BC3.
- Win/harm ≠ reversing G1 Fail.
- Scaffold ≠ end-to-end annotator until LRC extraction/prediction writers exist.
