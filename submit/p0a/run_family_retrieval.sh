#!/bin/bash
#SBATCH --job-name=p0a_fam_eval
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=02:00:00
#SBATCH --output=phase0/logs/p0a_family_retrieval_%j.out
#SBATCH --error=phase0/logs/p0a_family_retrieval_%j.err

# Family-level retrieval (GFF Pfam tier-1): F7 vs BC3_aa on leave_genus|hard.
#
#   sbatch submit/p0a/run_family_retrieval.sh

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

"${PYTHON}" "${REPO_DIR}/phase0/p0a/04_assign_family_labels.py"

# Fail fast if GFF has no Pfam (family eval would be empty).
N_FAM=$("${PYTHON}" - <<'PY'
import csv
from pathlib import Path
p = Path("phase0/labels/family_labels.tsv")
n = 0
with open(p) as f:
    for r in csv.DictReader(f, delimiter="\t"):
        if r.get("primary_family_label"):
            n += 1
print(n)
PY
)
if [ "${N_FAM}" -lt 100 ]; then
    echo "ERROR: only ${N_FAM} Pfam-labeled CDS in family_labels.tsv — check cds_metadata.pfam_ids" >&2
    exit 1
fi
echo "family labels: ${N_FAM} Pfam-labeled CDS"

METRICS="${REPO_DIR}/phase0/retrieval/family_identity_metrics.tsv"
PQ="${REPO_DIR}/phase0/retrieval/family_identity_per_query.tsv"

"${PYTHON}" "${REPO_DIR}/phase0/p0a/08_retrieval.py" \
    --fresh \
    --views "F7,BC3_aa" \
    --atlas-members "${ATLAS}" \
    --split-policy leave_genus \
    --query-split query \
    --identity hard \
    --identity very_hard \
    --label-field family \
    --min-family-atlas 5 \
    --output "${METRICS}" \
    --per-query-output "${PQ}"

"${PYTHON}" "${REPO_DIR}/phase0/p0a/20_f9_reviewer_diagnostics.py" \
    --metrics "${METRICS}" \
    --per-query "${PQ}" \
    --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv" \
    --focus-view F7 \
    --control-view BC3_aa \
    --title "Family-level F7 vs BC3_aa" \
    --fail-on-empty \
    --output "${REPO_DIR}/phase0/reports/family_retrieval_diagnostics.md"

echo "Done: ${METRICS}"
