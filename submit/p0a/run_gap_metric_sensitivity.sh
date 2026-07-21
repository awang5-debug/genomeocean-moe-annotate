#!/bin/bash
#SBATCH --job-name=p0a_gap_metric_sens
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=04:00:00
#SBATCH --output=phase0/logs/p0a_gap_metric_sens_%j.out
#SBATCH --error=phase0/logs/p0a_gap_metric_sens_%j.err

# Workstream A — gap metric/label sensitivity (CPU only; no GPU).
# Requires tipped P0 addendum (B1–B5). Default family mode = (b) family retrieval.
#
#   export FAMILY_MODE=family_retrieval   # or on_broad_neighbors
#   sbatch submit/p0a/run_gap_metric_sensitivity.sh
#
# Optional: pre-build family per-query under gap_confirm/family/ via
#   08_retrieval --label-field family --min-family-atlas 5

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
mkdir -p "${REPO_DIR}/phase0/logs" "${REPO_DIR}/phase0/reports" \
  "${REPO_DIR}/team_reviews/artifacts" \
  "${REPO_DIR}/phase0/retrieval_phase2/gap_confirm/family"
source "${REPO_DIR}/phase0/p0a/env.sh"

FAMILY_MODE="${FAMILY_MODE:-family_retrieval}"
GAP_IDS="${REPO_DIR}/phase0/diamond_phase2/confirm/gap_query_ids.tsv"
SEALED="${REPO_DIR}/phase0/retrieval_phase2/gap_confirm/gap_moe_vs_bc3_predictions.tsv"
MOE_PQ="${REPO_DIR}/phase0/retrieval_phase2/gap_confirm/MoE_gap_per_query.tsv"
BC3_PQ="${REPO_DIR}/phase0/retrieval_phase2/gap_confirm/BC3_aa_per_query.tsv"
META="${REPO_DIR}/phase0/cds_phase2/cds_metadata.tsv"
FAM_DIR="${REPO_DIR}/phase0/retrieval_phase2/gap_confirm/family"
MOE_FAM_PQ="${FAM_DIR}/MoE_gap_family_per_query.tsv"
BC3_FAM_PQ="${FAM_DIR}/BC3_aa_family_per_query.tsv"

echo "host=$(hostname) job=${SLURM_JOB_ID:-local} FAMILY_MODE=${FAMILY_MODE}"

# --- hard path preflight ---
for f in "${GAP_IDS}" "${SEALED}" "${MOE_PQ}" "${BC3_PQ}" "${META}"; do
    if [ ! -f "${f}" ]; then
        echo "ERROR: missing ${f}" >&2
        exit 1
    fi
done

# --- column preflight (broad hit / precision / neighbors) ---
"${PYTHON}" - <<'PY'
import csv, sys
from pathlib import Path
moe = Path("phase0/retrieval_phase2/gap_confirm/MoE_gap_per_query.tsv")
with open(moe) as f:
    row = next(csv.DictReader(f, delimiter="\t"))
hit_cols = ("hit_at_10", "hit_at_10_broad", "retrieval_at_10", "retrieval_at_10_broad")
prec_cols = ("precision_at_10", "precision_at_10_broad")
if not any(c in row and row[c] not in (None, "") for c in hit_cols):
    print("ERROR: MoE per-query missing broad hit@10 / retrieval_at_10 column", file=sys.stderr)
    sys.exit(1)
if not any(c in row and row[c] not in (None, "") for c in prec_cols):
    # column may exist with values; require header present
    if not any(c in row for c in prec_cols):
        print("ERROR: MoE per-query missing precision_at_10 (broad) column", file=sys.stderr)
        sys.exit(1)
if "topk_neighbor_cds_ids" not in row:
    print("ERROR: MoE per-query missing topk_neighbor_cds_ids", file=sys.stderr)
    sys.exit(1)
print("column_preflight_ok")
PY

FAM_ARGS=()
if [[ "${FAMILY_MODE}" == "family_retrieval" ]]; then
    if [[ ! -f "${MOE_FAM_PQ}" || ! -f "${BC3_FAM_PQ}" ]]; then
        echo "WARN: family per-query missing under ${FAM_DIR}/"
        echo "WARN: 63 will emit status=incomplete (cannot strengthen Fail)."
        echo "WARN: To complete mode (b), run CPU family retrieval first:"
        echo "  08_retrieval --label-field family --min-family-atlas 5 ..."
    else
        FAM_ARGS=(
            --moe-family-per-query "${MOE_FAM_PQ}"
            --bc3-family-per-query "${BC3_FAM_PQ}"
        )
    fi
fi

"${PYTHON}" -u "${REPO_DIR}/phase0/p0a/63_gap_metric_label_sensitivity.py" \
  --gap-ids "${GAP_IDS}" \
  --sealed-broad-predictions "${SEALED}" \
  --moe-per-query "${MOE_PQ}" \
  --bc3-per-query "${BC3_PQ}" \
  --metadata "${META}" \
  --family-mode "${FAMILY_MODE}" \
  "${FAM_ARGS[@]}" \
  --out-json "${REPO_DIR}/phase0/reports/gap_metric_sensitivity.json" \
  --out-md "${REPO_DIR}/phase0/reports/gap_metric_sensitivity.md" \
  --sync-team-reviews "${REPO_DIR}/team_reviews/artifacts"

echo "wrote phase0/reports/gap_metric_sensitivity.{json,md}"
echo "synced team_reviews/artifacts/gap_metric_sensitivity.*"
