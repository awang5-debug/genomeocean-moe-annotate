# `calibration.json` + reliability tables schema

**Version:** 0.1 (draft).
**Aligned to:** Final Phase 0 Plan §20 (Calibration and selective prediction), §21 (Abstention policy), §22 target precision/coverage.
**Purpose:** Persist all calibration outputs — Level-2 and Level-3 thresholds, per-feature-view weights, expected calibration error, reliability curves, and the abstention reason-code counts. This file is the source of truth for what "confident MoE call" means in every downstream table.

## Files in this group

- `calibration.json` — thresholds + summary stats.
- `reliability_level2.tsv`, `reliability_level3.tsv` — bin-level reliability data.
- `abstention_reasons.tsv` — per-reason abstention counts.

## `calibration.json` structure

```json
{
  "schema_version": "0.1",
  "generated_utc": "…",
  "calibration_split": "calibration",
  "n_calibration_queries": 5000,
  "atlas_id": "A1",
  "identity_setting": "medium",

  "confidence_score_definition": {
    "components": [
      "topk_family_purity",
      "topk_broad_purity",
      "hard_negative_margin_rank",
      "feature_view_agreement",
      "window_agreement",
      "cross_genus_support_count",
      "bootstrap_stability_fraction",
      "leakage_risk_penalty",
      "nll_entropy_penalty",
      "trad_agreement_penalty"
    ],
    "component_weights": {
      "topk_family_purity": 0.30,
      "…": "…"
    },
    "final_score_range": [0.0, 1.0],
    "score_formula": "sigmoid(weighted_sum) or logistic regression on calibration set (documented separately)."
  },

  "level_2_broad": {
    "target_precision": 0.85,
    "target_coverage": 0.20,
    "chosen_threshold": 0.72,
    "achieved_precision_on_calibration": 0.87,
    "achieved_coverage_on_calibration": 0.24,
    "expected_calibration_error": 0.03,
    "brier_score": 0.11,
    "feature_view_agreement_requirement": ">= 2 MoE-native views agree",
    "hard_negative_margin_requirement": "positive_negative_margin > 0",
    "leakage_gate": "acceptable_for_level_2 == True for the primary view"
  },

  "level_3_family": {
    "target_precision": 0.90,
    "target_coverage_min": 0.05,
    "target_coverage_max": 0.10,
    "chosen_threshold": 0.88,
    "achieved_precision_on_calibration": 0.91,
    "achieved_coverage_on_calibration": 0.07,
    "expected_calibration_error": 0.04,
    "brier_score": 0.09,
    "feature_view_agreement_requirement": ">= 2 MoE-native views agree",
    "hard_negative_margin_requirement": "positive_negative_margin > 0",
    "cross_genome_support_requirement": ">= 1 cross-genome supporting neighbor",
    "cross_genus_support_requirement": "preferred, not required",
    "bootstrap_stability_requirement": ">= 4 of 5 atlas subsamples agree",
    "leakage_gate": "acceptable_for_level_3 == True for the primary view",
    "trad_conflict_penalty_gate": "no strong DIAMOND/HMMER contradiction with e_value < 1e-20 and bit_score > 200"
  },

  "level_4_architecture": {
    "target_precision": null,
    "target_coverage": null,
    "notes": "No hard numeric target for P0-A; report domain precision/recall only.",
    "requirement": "multiple non-overlapping windows retrieve compatible domain neighborhoods"
  },

  "level_5_name": {
    "notes": "Post-hoc naming only, requires Level 3 or 4 plus external validation. Not scored as MoE-only output."
  },

  "primary_feature_view": "F7",
  "primary_distance_metric": "cosine",
  "selection_rationale": "Chosen on calibration precision/coverage curves; ties broken by lower leakage_risk. See report.",

  "selected_subsets": [
    {
      "stratifier": "family:PF00189",
      "human_name": "Ribosomal_S3_C-like",
      "achieved_precision": 0.94,
      "achieved_coverage": 0.08,
      "n_calibration": 240,
      "rationale": "High-purity retrieval on E3 queries; low taxonomy leakage; positive hard-negative margin."
    },
    {
      "stratifier": "category:ribosomal-protein-like",
      "human_name": "Ribosomal proteins (broad)",
      "achieved_precision": 0.92,
      "achieved_coverage": 0.09,
      "n_calibration": 610,
      "rationale": "…"
    }
  ]
}
```

## `reliability_level{2,3}.tsv` columns

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `confidence_bin` | float32 | no | Bin midpoint (e.g. 0.05, 0.15, …, 0.95 for 10 bins). |
| `bin_low` | float32 | no | Left edge. |
| `bin_high` | float32 | no | Right edge. |
| `n_queries_in_bin` | int64 | no | Query count. |
| `mean_confidence_in_bin` | float32 | no | Mean predicted confidence. |
| `empirical_precision_in_bin` | float32 | no | Empirical precision in the bin (calibration data). |
| `bootstrap_ci_low` | float32 | no | 95 % CI low for `empirical_precision_in_bin`. |
| `bootstrap_ci_high` | float32 | no | 95 % CI high. |

## `abstention_reasons.tsv` columns (§21 reason codes)

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `reason_code` | str | no | One of: `no_same_family_positive_in_atlas`, `low_topk_purity`, `feature_views_disagree`, `hard_negative_margin_failed`, `high_gc_leakage_risk`, `high_taxon_leakage_risk`, `insufficient_cross_genome_support`, `insufficient_cross_genus_support`, `low_bootstrap_stability`, `strong_conflict_with_traditional_evidence`, `fragment_too_short`, `multi_domain_conflict`. |
| `output_level` | str | no | `level_2_broad` or `level_3_family`. |
| `atlas_id` | str | no | Atlas ID. |
| `identity_setting` | str | no | Identity setting. |
| `n_queries_abstained` | int64 | no | Count of queries abstaining for this reason. |
| `n_queries_total` | int64 | no | Total queries evaluated. |
| `fraction_abstained` | float32 | no | Ratio. |

Multiple reasons may fire per query; each contributes to its own row's count. A companion table `abstention_per_query.tsv` records the full reason-code multiset per query for detailed analysis.

## `selected_subsets` semantics

`selected_subsets` is a list of per-family or per-broad-category subsets that the calibration pipeline judges as passing the Level 3 target (§23: "Selected Level 3 family-like precision ≥ 0.90 at 5-10% coverage for selected neighborhoods"). Each element is a `stratifier` value matching the `stratifier` column in `metrics_dashboard.tsv` (see [metrics_dashboard.md](metrics_dashboard.md)).

Selection rules (deterministic; documented in the calibration script):

1. Enumerate candidate stratifiers: every `family:{label}` with `n_calibration >= 30` and every `category:{broad_label}` with `n_calibration >= 100`.
2. For each candidate, compute achievable precision and coverage on the calibration set at the L3 threshold.
3. Keep candidates satisfying `achieved_precision >= 0.90` and `0.05 <= achieved_coverage <= 0.10`.
4. Rank by `achieved_precision * achieved_coverage`; keep the top-K by rank (K documented in `calibration.json.selected_subsets_K`).

The `LEVEL_3_ACCEPTED` eligibility class (used in G-PASS-07/08/09 in [decision_gates.md](decision_gates.md)) is the union of queries where the L3 gate fires for the primary view / primary distance metric — a query-level property, not a subset-level property. `selected_subsets` and `LEVEL_3_ACCEPTED` are orthogonal.

## Related

- [hard_negatives.md](hard_negatives.md) — supplies margin gate.
- [leakage_report.md](leakage_report.md) — supplies leakage gate.
- [head_to_head_comparison.md](head_to_head_comparison.md) — supplies traditional-conflict gate.
- [feature_manifest.md](feature_manifest.md) — supplies bootstrap stability across atlas subsamples.
- Final Phase 0 Plan §20, §21, §22.
