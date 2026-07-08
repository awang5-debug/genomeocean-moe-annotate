---
title: "F9 Experiment Report"
---

# F9 Experiment Report

## Scope
- Hypothesis: window-level routing (`F9`) improves broad functional retrieval versus whole-CDS MoE (`F7/F2`) and composition controls (`BC3_aa`, `BC2_codon`).
- Primary settings: `leave_genus` + hard/very_hard identity.

## Native ranking (random | broad | medium)

| View | retrieval@10 | n_scored |
|------|-------------:|---------:|

## Hard-identity comparison (random | broad@10)

| View | retrieval@10 (hard) |
|------|--------------------:|

## Hard-identity comparison (leave_genus | broad@10)

| View | retrieval@10 (hard) |
|------|--------------------:|

## Decision rubric
- **Promising**: `F9` or `F9+BC3_aa` beats `BC3_aa` on `leave_genus` hard/very_hard with stable CI.
- **Mixed**: gains only in random/medium or only genus diagnostics.
- **Negative**: no robust gains under hard settings; report negative result and pivot.

## Robustness diagnostics
- See `phase0/reports/f9_reviewer_diagnostics.md` for CIs, paired tests, length bins, and coverage checks.

_No F9 metrics found yet. Run submit/p0a/run_moe_eval_f9_native.sh and run_moe_eval_f9_hard_identity.sh first._
