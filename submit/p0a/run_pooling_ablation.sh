#!/bin/bash
#SBATCH --job-name=p0a_pool_abl
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=02:00:00
#SBATCH --output=phase0/logs/p0a_pooling_ablation_%j.out
#SBATCH --error=phase0/logs/p0a_pooling_ablation_%j.err

# Pooling ablation eval (CPU): F7, F7_max, F7_meanmax, F7_tertile, F7_slide_max vs BC3_aa.
#
# Prerequisite: GPU re-extract + merge with pooling keys (run_moe_merge_features.sh).
#
#   sbatch submit/p0a/run_pooling_ablation.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
source "${REPO_DIR}/phase0/p0a/env.sh"

ATLAS="${REPO_DIR}/phase0/atlas/atlas_A1_leave_genus_members.tsv"
if [ ! -f "${ATLAS}" ]; then
    echo "ERROR: missing ${ATLAS} — rebuild leave_genus atlas first" >&2
    exit 1
fi

METRICS="${REPO_DIR}/phase0/retrieval/pooling_ablation_metrics.tsv"
PER_QUERY="${REPO_DIR}/phase0/retrieval/pooling_ablation_per_query.tsv"
VIEWS="F7,F7_max,F7_meanmax,F7_tertile,F7_slide_max,BC3_aa"

POOLING_VIEWS=(F7_max F7_meanmax F7_tertile F7_slide_max)
MISSING=0
for v in F7 "${POOLING_VIEWS[@]}" ; do
    if [ ! -f "${REPO_DIR}/phase0/features/${v}.npy" ]; then
        echo "ERROR: missing ${REPO_DIR}/phase0/features/${v}.npy — run merge_features first" >&2
        MISSING=1
    fi
done
if [ ! -f "${REPO_DIR}/phase0/cds/cds_vectors.npz" ]; then
    echo "ERROR: missing cds_vectors.npz (needed for BC3_aa)" >&2
    MISSING=1
fi
if [ "${MISSING}" -ne 0 ]; then
    exit 1
fi

echo ">>> retrieval eval (leave_genus, hard+very_hard)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/08_retrieval.py" \
    --fresh \
    --views "${VIEWS}" \
    --atlas-members "${ATLAS}" \
    --split-policy leave_genus \
    --query-split query \
    --identity hard \
    --identity very_hard \
    --label-field broad \
    --output "${METRICS}" \
    --per-query-output "${PER_QUERY}"

echo ">>> select best MoE pooling view by aggregate leave_genus|hard broad@10"
BEST=$("${PYTHON}" - <<'PY'
import csv
from pathlib import Path
metrics = Path("phase0/retrieval/pooling_ablation_metrics.tsv")
moe = []
with open(metrics) as f:
    for r in csv.DictReader(f, delimiter="\t"):
        if r.get("split_policy") != "leave_genus":
            continue
        if r.get("identity_setting") != "hard":
            continue
        if r.get("metric_name") != "retrieval_at_10_broad":
            continue
        v = r.get("feature_view") or ""
        if not v.startswith("F7"):
            continue
        moe.append((float(r["value"]), v))
if not moe:
    print("F7")
else:
    print(max(moe)[1])
PY
)
echo "BEST MoE view for paired diagnostics: ${BEST}"

"${PYTHON}" "${REPO_DIR}/phase0/p0a/20_f9_reviewer_diagnostics.py" \
    --metrics "${METRICS}" \
    --per-query "${PER_QUERY}" \
    --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv" \
    --focus-view "${BEST}" \
    --control-view BC3_aa \
    --secondary-view F7 \
    --title "Pooling ablation diagnostics" \
    --fail-on-empty \
    --output "${REPO_DIR}/phase0/reports/pooling_ablation_diagnostics.md"

"${PYTHON}" "${REPO_DIR}/phase0/p0a/25_pooling_ablation_summary.py" \
    --metrics "${METRICS}" \
    --diag-md "${REPO_DIR}/phase0/reports/pooling_ablation_diagnostics.md"

echo "Done: ${METRICS}"
