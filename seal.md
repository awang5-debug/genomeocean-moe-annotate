# Phase 2 DIAMOND_BC3 confirmation seal (Workstream B)

**Status:** `pass`  
**Product recommendation:** `DIAMOND_BC3`  
**power_status:** `powered`  
**calibration_sha256:** `calsha`  
**n_gap / genomes_with_gap:** 300 / 40

## Claim boundary

Workstream B seals literal DIAMOND selective + BC3 on formal gaps. Does not reopen MoE-on-gaps. Does not authorize MoE product Pass. Family labels remain supporting / parallel hygiene.

## Broad precision–coverage (confirmatory)

| method | broad prec | broad cov |
|--------|-----------:|----------:|
| `DIAMOND_only` | 0.9000 | 0.1500 |
| `DIAMOND_BC3` | 0.8800 | 0.4200 |

coverage lift (BC3 − only): `0.2700`  
precision Δ (BC3 − only): `-0.0200`

Targets: prec ≥ `0.85` at cov ≥ `0.2`

## Decision rationale

DIAMOND→BC3 meets broad precision–coverage gate.

## Remote-identity (supporting)

See JSON `remote_identity_supporting`. Not a Pass/Fail gate.

## Stitch policy

DIAMOND selective call when abstain=0; else BC3_aa on gap; else abstain

