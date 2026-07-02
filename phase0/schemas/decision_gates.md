# Phase 0 decision gates

**Version:** 0.1 (draft).
**Aligned to:** Final Phase 0 Plan §23 (Decision gates) and Final Plan §18 (Pass / partial / fail).
**Purpose:** Reduce the pass/partial/fail decision to a set of predicates over `metrics_dashboard.tsv`. The decision memo cites these predicate IDs; the aggregator produces a `phase0_gates.tsv` mirror table of `(gate_id, status, evidence_row_ids)` at report time.

## Predicate language

Predicates are written as SQL-flavored expressions against `metrics_dashboard.tsv`. The special macro `METRIC(metric_name, ...filters)` resolves to a single `(value, ci_low, ci_high)` by filtering the dashboard to matching rows. Available filter keywords match the dashboard columns exactly:

- `method` (`moe` / `traditional` / `baseline` / `random`)
- `feature_view` (`F1`…`F10`)
- `distance_metric` (`cosine` / `euclidean` / `jensen_shannon` / `standardized_cosine`)
- `tool`, `tool_mode`, `baseline_name`
- `atlas_id`, `identity_setting`, `split_policy`, `eligibility_class`, `regime`, `output_level`, `stratifier`, `matching_criterion`

Filters left unspecified are wildcards. If a filter combination matches multiple rows, the predicate is malformed and the evaluator fails loudly.

**Helper macros:**

- `ANY(feature_view IN {...}, predicate, N=k)` — evaluates `predicate` with the loop variable bound to each element; returns `True` iff the predicate holds for at least `k` elements.
- `AT_LEAST_K_OF(list, K)` — returns `True` iff at least `K` predicates in `list` evaluate to `True`.
- `MAX(expression for x in list)` — evaluates `expression` for each `x` and returns the maximum.
- `COUNT(DISTINCT stratifier WHERE predicate)` — counts distinct stratifier values matching the predicate.

**Named sets:**

- `MOE_NATIVE_VIEWS` = `{F1, F2, F3, F4, F5, F7, F9}` — routing / expert-path features. Excludes hidden-state views (`F6`, `F8`) per Phase 0 Plan §12 leakage caution, and excludes `F10` (likelihood/entropy is for coding-plausibility and OOD, not functional retrieval).
- `COMPOSITION_BASELINES` = `{BC1_gc, BC2_codon, BC3_kmer_tetranucleotide, BC4_aa_composition, BC5_length}` (excludes `BC0_random_label_frequency`, which is treated separately as the random baseline).
- `PRIMARY_VIEW` = `calibration.json.primary_feature_view` (single MoE feature view chosen by the calibration pipeline as the operational default).
- `PRIMARY_METRIC` = `calibration.json.primary_distance_metric`.
- `SELECTED_FAMILY_SUBSETS` = list of stratifier values in `calibration.json.selected_subsets` (calibration-selected per-family or per-category subsets qualifying as "selected Level 3 family-like neighborhoods" per Plan §23).
- `LEVEL_3_ACCEPTED` = `eligibility_class = level_3_accepted` — the subset of queries where the Level-3 calibrated gate fired.

`PRIMARY_VIEW` / `PRIMARY_METRIC` / `SELECTED_FAMILY_SUBSETS` are not resolved until calibration completes; gates that reference them are evaluated only after `calibration.json` exists.

## Pass gates (§23 Pass)

### G-PASS-01 · Two MoE views beat composition baselines

**Plan text:** "At least two MoE-native feature views beat GC/codon/k-mer/length baselines."

**Predicate:**
```sql
ANY(view IN MOE_NATIVE_VIEWS,
    METRIC(retrieval_at_10, method=moe, feature_view=view, distance_metric=PRIMARY_METRIC,
           output_level=None, atlas_id=A1, identity_setting=medium, split_policy=random,
           eligibility_class=atlas_eligible)
    > MAX(METRIC(retrieval_at_10, method=baseline, baseline_name=b, atlas_id=A1,
                 identity_setting=medium, split_policy=random, eligibility_class=atlas_eligible)
          for b in COMPOSITION_BASELINES),
    N=2)
```

**Threshold rationale:** "Beat" = point estimate strictly greater AND `ci_low(view) > max_baseline.ci_high` for at least one of the two MoE views (bootstrap-supported).

**Evidence:** `metric_family = retrieval`, `metric_name = retrieval_at_10`.

**Failure interpretation:** MoE features are not adding information beyond composition — Fail unless other gates rescue Partial.

---

### G-PASS-02 · Family retrieval above random

**Plan text:** "Family retrieval@10 is meaningfully above random expectation on atlas-eligible queries."

**Predicate:**
```sql
METRIC(retrieval_at_10, method=moe, feature_view=PRIMARY_VIEW, distance_metric=PRIMARY_METRIC,
       output_level=level_3_family, eligibility_class=atlas_eligible,
       identity_setting=medium, split_policy=random)
> 2.0 * METRIC(retrieval_at_10, method=random, output_level=level_3_family,
               eligibility_class=atlas_eligible, split_policy=random)
```

**Threshold rationale:** ≥ 2× random label-frequency baseline. Configurable — record chosen value in `phase0_gates.tsv`.

**Evidence:** `metric_family = retrieval`, `metric_name = retrieval_at_10`.

---

### G-PASS-03 · Level 2 broad precision-coverage target

**Plan text:** "Level 2 broad-function precision ≥ 0.85 at ≥ 20% coverage."

**Predicate:**
```sql
METRIC(broad_precision_at_coverage_20, method=moe, feature_view=PRIMARY_VIEW,
       distance_metric=PRIMARY_METRIC, output_level=level_2_broad,
       eligibility_class=all, identity_setting=medium, split_policy=random)
>= 0.85
AND ci_low >= 0.80    -- CI-supported per §22
```

**Evidence:** `metric_family = broad_function`, `metric_name = broad_precision_at_coverage_20`.

---

### G-PASS-04 · Selected Level 3 family precision-coverage

**Plan text:** "Selected Level 3 family-like precision ≥ 0.90 at 5-10% coverage."

**Predicate:**
```sql
ANY(subset IN SELECTED_FAMILY_SUBSETS,
    METRIC(level_3_family_precision_at_coverage_10, method=moe, feature_view=PRIMARY_VIEW,
           distance_metric=PRIMARY_METRIC, output_level=level_3_family, stratifier=subset,
           eligibility_class=subset, identity_setting=medium, split_policy=random)
    >= 0.90
    AND METRIC(coverage_at_level_3, method=moe, feature_view=PRIMARY_VIEW,
               distance_metric=PRIMARY_METRIC, stratifier=subset, eligibility_class=subset)
        BETWEEN 0.05 AND 0.10,
    N=1)
```

`SELECTED_FAMILY_SUBSETS` is populated by calibration and documented in [calibration.md](calibration.md) under `selected_subsets`.

---

### G-PASS-05 · Cross-genome retrieval works for multiple families

**Plan text:** "Cross-genome retrieval works for multiple families."

**Predicate:**
```sql
COUNT(DISTINCT stratifier WHERE
      stratifier LIKE 'family:%'
      AND METRIC(retrieval_at_10, method=moe, feature_view=PRIMARY_VIEW,
                 distance_metric=PRIMARY_METRIC, eligibility_class=E3,
                 split_policy=leave_genome, identity_setting=medium,
                 output_level=level_3_family, stratifier=stratifier)
          >= 2.0 * METRIC(retrieval_at_10, method=random, stratifier=stratifier,
                          eligibility_class=E3, split_policy=leave_genome))
>= 5   -- at least 5 families pass individually
```

Requires `metrics_dashboard.tsv` rows with `stratifier = family:{primary_family_label}` for each family.

---

### G-PASS-06 · Cross-genus retrieval nontrivial for selected families

**Plan text:** "Cross-genus retrieval is nontrivial for selected families."

Same shape as G-PASS-05 with `split_policy=leave_genus`, threshold `>= 1.5 * random`, and `>= 3` families passing.

---

### G-PASS-07 · Positive hard-negative margins on accepted L3 calls

**Plan text:** "Accepted Level 3 calls have positive hard-negative margins."

**Predicate:**
```sql
METRIC(hard_negative_margin_pass_rate, method=moe, feature_view=PRIMARY_VIEW,
       distance_metric=PRIMARY_METRIC, output_level=level_3_family,
       matching_criterion=aggregate, eligibility_class=level_3_accepted)
>= 0.95
```

**Evidence:** `metric_family = hard_negative`, `metric_name = hard_negative_margin_pass_rate`.

---

### G-PASS-08 · Bootstrap stability

**Plan text:** "Accepted calls are stable in at least 4 of 5 bootstrap atlases."

**Predicate:**
```sql
METRIC(bootstrap_stability_atlas_agreement_frac, method=moe, feature_view=PRIMARY_VIEW,
       distance_metric=PRIMARY_METRIC, output_level=level_3_family,
       eligibility_class=level_3_accepted)
>= 0.80
```

Denominator: fraction of L3-accepted queries whose accepted family agrees across ≥ 4 of 5 atlas subsamples.

---

### G-PASS-09 · Synonymous recoding invariance

**Plan text:** "Synonymous recoding does not destroy accepted calls."

**Predicate:**
```sql
METRIC(synonymous_recoding_agreement_frac, method=moe, feature_view=PRIMARY_VIEW,
       distance_metric=PRIMARY_METRIC, output_level=level_3_family,
       eligibility_class=level_3_accepted)
>= 0.80
```

Requires a `synonymous_recoding` stress subset in the query pool.

---

### G-PASS-10 · MoE added value in at least one traditional-tool-weak regime

**Plan text:** "MoE shows added value in at least one traditional-tool-weak regime."

**Predicate:**
```sql
ANY(r IN {remote_family, short_fragment_600bp, short_fragment_900bp,
          multi_domain, hypothetical_but_evidenced},
    ANY(l IN {level_2_broad, level_3_family},
        METRIC(moe_added_value_rate, method=moe, feature_view=PRIMARY_VIEW,
               distance_metric=PRIMARY_METRIC, output_level=l, regime=r)
        >= 0.05
        AND ci_low > 0.02,
        N=1),
    N=1)
```

**Evidence:** `metric_family = head_to_head`, `metric_name = moe_added_value_rate`.

---

### G-PASS-11 · Low unsafe-disagreement with strong traditional evidence

**Plan text:** "Unsafe disagreement with strong traditional evidence is low."

**Predicate:**
```sql
METRIC(moe_unsafe_disagreement_rate, method=moe, feature_view=PRIMARY_VIEW,
       distance_metric=PRIMARY_METRIC, output_level=level_3_family,
       tool=diamond, regime=easy_full_length)
<= 0.02
AND ci_high <= 0.05
```

**Threshold rationale:** ≤ 2 % by default, CI top ≤ 5 %. This is the safety bar per §22.

---

### Aggregate pass condition

```
PASS iff ALL of {G-PASS-01, G-PASS-02, G-PASS-03, G-PASS-04, G-PASS-05,
                 G-PASS-06, G-PASS-07, G-PASS-08, G-PASS-09, G-PASS-10, G-PASS-11}
```

## Partial gates (§23 Partial)

Any combination where the strong claim fails but there is still defensible signal. Rather than one aggregate expression, we enumerate discovery predicates. If one or more `PART-*` fire and the aggregate `PASS` fails, the outcome is Partial.

### G-PART-01 · Broad works, family doesn't
`G-PASS-03 passes` AND `G-PASS-04 fails`.

Action per plan: build conservative MVP with broad-function only.

### G-PART-02 · Only selected categories pass
`G-PASS-04 passes for 1 or 2 categories, but fewer than the plan's target`.

### G-PART-03 · Fragments work, full-length doesn't
`G-PASS-10 passes for short_fragment regime` AND `G-PASS-04 fails at full-length`.

### G-PART-04 · Weak-homology cases only
`G-PASS-10 passes for remote_family` AND `G-PASS-04 fails at medium identity for the general query pool`.

### G-PART-05 · Hidden works but leaks
`F6 or F8 shows better retrieval@10 than F2/F7` AND `leakage_report.per_view[F6].leakage_status == HIGH_TAXONOMY`.

### G-PART-06 · Router safe but low coverage
`F2 or F7 passes G-PASS-11 (safe)` AND `coverage at Level 3 < 0.05` (below plan target).

### G-PART-07 · Windows help only selected architectures
`F9 window-level retrieval@10 > whole-CDS F7 retrieval@10 for multi_domain regime` AND `no improvement in other regimes`.

## Fail gates (§23 Fail)

Any of the following triggers a Fail decision (independent of Partial signals).

### G-FAIL-01 · Composition baselines uncontested
`G-PASS-01 fails` — MoE features do not beat composition baselines under any view.

### G-FAIL-02 · Signal disappears after controls
```sql
METRIC(retrieval_at_10, method=moe, feature_view=PRIMARY_VIEW, distance_metric=PRIMARY_METRIC,
       split_policy=leave_genus, identity_setting=medium, eligibility_class=atlas_eligible)
< 0.5 * METRIC(retrieval_at_10, method=moe, feature_view=PRIMARY_VIEW,
               distance_metric=PRIMARY_METRIC, split_policy=random,
               identity_setting=medium, eligibility_class=atlas_eligible)
```
Retrieval halves under leave-genus-out.

Also fires if `leakage_report.per_view[PRIMARY_VIEW].topk_drop_after_excluding_same_genus > 0.30`.

### G-FAIL-03 · No traditional-weak niche
`G-PASS-10 fails across all regimes`.

### G-FAIL-04 · Negative hard-negative margins
`G-PASS-07 fails with margin_pass_rate < 0.50`.

### G-FAIL-05 · Bootstrap instability
`G-PASS-08 fails with bootstrap_stability_atlas_agreement_frac < 0.60`.

### G-FAIL-06 · Synonymous recoding breaks calls
`G-PASS-09 fails with synonymous_recoding_agreement_frac < 0.50`.

### G-FAIL-07 · Selective prediction unreachable
Neither Level-2 nor Level-3 calibration finds a threshold satisfying the target precision at any coverage ≥ 5% (`calibration.json.level_2_broad.chosen_threshold == null` AND same for L3).

### G-FAIL-08 · Retrieval follows taxonomy > function
`leakage_report.per_view[PRIMARY_VIEW].same_genus_wrong_family_rate_top10 > 2.0 * same_family_rate_top10`.

### Aggregate fail condition

```
FAIL iff ANY of {G-FAIL-01, G-FAIL-02, G-FAIL-03, G-FAIL-04,
                 G-FAIL-05, G-FAIL-06, G-FAIL-07, G-FAIL-08}
```

## Decision resolution

```
if any G-FAIL-* fires:
    outcome = "fail"
elif all G-PASS-* fire:
    outcome = "pass"
else:
    outcome = "partial"
    # phase0_gates.tsv records exactly which G-PART-* fired and which G-PASS-* failed
```

## Output artifact

The metrics aggregator writes `phase0_gates.tsv` with one row per gate:

| Column | Description |
|--------|-------------|
| `gate_id` | e.g. `G-PASS-03`. |
| `gate_status` | `pass` / `fail` / `not_evaluated`. |
| `predicate_text` | Rendered predicate with actual thresholds substituted. |
| `evidence_rows` | Comma-separated `metrics_dashboard.tsv` row identifiers that fed this gate. |
| `value_observed` | Numeric value that was evaluated against the threshold. |
| `ci_low`, `ci_high` | CI on the observed value, when available. |
| `threshold` | Threshold used. |
| `notes` | Free-text (e.g. missing evidence, calibration-defined value). |

`phase0_decision_memo.md` cites `phase0_gates.tsv` row-by-row so any reader can reconstruct the decision from the tables.

## Related

- [metrics_dashboard.md](metrics_dashboard.md) — table these predicates evaluate against.
- [head_to_head_comparison.md](head_to_head_comparison.md) — supplies added-value and unsafe-disagreement.
- [hard_negatives.md](hard_negatives.md) — supplies margin gate.
- [leakage_report.md](leakage_report.md) — supplies leakage gates.
- [calibration.md](calibration.md) — defines `PRIMARY_VIEW`, `SELECTED_FAMILY_SUBSETS`, and Level-3-accepted set.
- Final Phase 0 Plan §23; Final Plan §18.
