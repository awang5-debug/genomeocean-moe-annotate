# DIAMOND family sequence-search reference (Phase 1C G3)

**Generated:** 2026-07-17T20:45:08Z
**Shared query IDs:** `phase0/diamond/reference_g3/shared_query_ids.tsv`
**Setting:** leave_genus · hard · family · top-10

G3 is descriptive; DIAMOND is a reference, not a ceiling.

| method | n | hit@10 | precision@10 | MRR@10 |
|--------|--:|-------:|-------------:|----:|
| `DIAMOND_blastp` | 7597 | 0.9177 | 0.6782 | 0.8816 |
| `F7` | 7597 | 0.0477 | 0.0059 | 0.0176 |
| `BC3_aa` | 7597 | 0.3084 | 0.0621 | 0.1614 |

- Queries with <10 post-mask neighbors: **3072/7597**
- Over-fetch: **1000** targets/query
- Status: **incomplete_postmask_shortfall**
- Per-query diagnostics: `phase0/diamond/reference_g3/diamond_per_query.tsv`

Rates are observed descriptive values. Paired CIs are supplied in the JSON sidecar and should be used before comparative wording such as “outperforms.”

