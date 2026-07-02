# `identity_clusters_{90,70,50}.tsv` schema

**Version:** 0.1 (draft).
**Aligned to:** Final Phase 0 Plan §11 (Sequence identity controls).
**Purpose:** MMseqs2 easy-cluster output at 90 %, 70 %, and 50 % amino-acid identity. Enables the four Plan §11 identity settings (Easy / Medium / Hard / Very hard) by removing atlas members that share a cluster with the query.

Three files, identical schema: `identity_clusters_90.tsv`, `identity_clusters_70.tsv`, `identity_clusters_50.tsv`.

## Columns

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `cds_id` | str | no | Primary key. Foreign key to `cds_metadata.tsv`. Exactly one row per eligible CDS. |
| `cluster_id` | str | no | Cluster representative's `cds_id`. All members of the same cluster share the same `cluster_id`. |
| `is_representative` | bool | no | `True` iff `cds_id == cluster_id`. Downstream retrieval consumers may filter on `is_representative` when they need one row per cluster. |
| `cluster_size` | int64 | no | Number of CDSs in the cluster. |
| `seq_identity_pct` | float32 | no | The nominal identity threshold this file was built at (90.0 / 70.0 / 50.0). Constant per file; kept in the row to make joined tables self-describing. |

## Build parameters (recorded in provenance sidecar)

Each identity file ships with `identity_clusters_XX.provenance.json`:

- `code_commit`, `seed`
- `mmseqs2_version`
- Command used: `mmseqs easy-cluster protein_sequences.faa clusterRes tmp --min-seq-id 0.9 -c 0.8 --cov-mode 0`
- Coverage threshold (`-c`) and coverage mode (`--cov-mode`) — default `0.8` and `0`; recorded explicitly so tightening coverage later is a schema-visible change.
- Alphabet (default 21-aa; if any non-standard, recorded).
- Row count and cluster count.

## Usage patterns

- **Atlas removal at Medium (§11):** for each query, `atlas WHERE cluster_id_90 != query.cluster_id_90`. This is a fast in-memory anti-join because `cluster_id_90` is denormalized onto every `cds_metadata.tsv` row (as `cluster_90`).
- **Hard setting:** same idea with `cluster_id_70`.
- **Easy setting:** exact self-hit removal only — implemented as `atlas WHERE cds_id != query.cds_id`, no cluster file needed.
- **Very hard setting:** `cluster_id_50` — stress test only, not used for the primary pass/fail.

## Related

- [cds_metadata.md](cds_metadata.md) — the `cluster_90` / `cluster_70` / `cluster_50` columns duplicate `cluster_id` here for join-free access.
- [atlas_manifest.md](atlas_manifest.md) — records which identity setting each atlas run used.
- Final Phase 0 Plan §11.
