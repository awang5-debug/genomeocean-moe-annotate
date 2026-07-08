# F9 Reviewer Diagnostics

## 1) Primary endpoint snapshot (`retrieval_at_10_broad`)

| split | identity | view | retrieval@10 | n_scored |
|------|----------|------|-------------:|---------:|

## 2) Paired F9 vs BC3_aa checks (query-level hit@10)

| split | identity | n | delta(F9-BC3) | 95% CI | wins/losses/ties | p(sign) |
|------|----------|--:|---------------:|--------|------------------:|--------:|

## 3) Length-bin sensitivity (F9 vs BC3_aa)

| split | identity | bp_bin | n | F9@10 | BC3@10 | delta |
|------|----------|--------|--:|------:|-------:|------:|

## 4) Query class coverage (top broad labels in random-query split)

| broad_label | n_queries |
|-------------|----------:|
|  | 13727 |

## 5) Alternative explanations explicitly checked

- Length confounding: inspected via bp bins above.
- Taxonomy leakage: compare broad vs genus runs and `leave_genus` behavior.
- Near-duplicate leakage: emphasize hard/very_hard deltas and CIs.
- Coverage bias: tracked via `n_scored` and class-frequency table.
