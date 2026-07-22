# Phase 2 DIAMOND_BC3 confirmation seal (Workstream B)

**Status:** `pass`  
**Product recommendation:** `DIAMOND_BC3`  
**power_status:** `powered`  
**calibration_sha256:** `365aa510fbbc58a7e7edc9ed2ad52d597eee37ee16a445a6debbfae6d402fbf0`  
**n_gap / genomes_with_gap:** 21424 / 74

## Claim boundary

Workstream B seals literal DIAMOND selective + BC3 on formal gaps. Does not reopen MoE-on-gaps. Does not authorize MoE product Pass. Family labels remain supporting / parallel hygiene.

## Broad precision–coverage (confirmatory)

| method | broad prec | broad cov |
|--------|-----------:|----------:|
| `DIAMOND_only` | 0.9843 | 0.8498 |
| `DIAMOND_BC3` | 0.9125 | 1.0000 |

coverage lift (BC3 − only): `0.1502`  
precision Δ (BC3 − only): `-0.0719`

Targets: prec ≥ `0.85` at cov ≥ `0.2`

## Decision rationale

DIAMOND→BC3 meets broad precision–coverage gate.

## Remote-identity (supporting)

See JSON `remote_identity_supporting`. Not a Pass/Fail gate.

## Stitch policy

DIAMOND selective call when abstain=0; else BC3_aa on gap; else abstain

### Stitch counts

- diamond_call: `107661`
- bc3_fill: `19023`
- abstain: `4`
- gap_missing_bc3: `4`

