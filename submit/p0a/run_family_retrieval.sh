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

# Family-level retrieval: F7 vs BC3_aa on leave_genus|hard.
#
# Prefers HMMER Pfam labels (GFF Dbxref Pfam is often empty on this panel).
#
#   sbatch submit/p0a/run_family_retrieval.sh
#   # after HMMER: FAMILY_LABELS=phase0/labels/family_labels_hmmer.tsv sbatch ...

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

HMMER_LABELS="${REPO_DIR}/phase0/labels/family_labels_hmmer.tsv"
GFF_LABELS="${REPO_DIR}/phase0/labels/family_labels.tsv"
FAMILY_LABELS="${FAMILY_LABELS:-}"

if [ -z "${FAMILY_LABELS}" ]; then
    if [ -f "${HMMER_LABELS}" ]; then
        FAMILY_LABELS="${HMMER_LABELS}"
    else
        FAMILY_LABELS="${GFF_LABELS}"
        echo ">>> assigning GFF Pfam family labels (fallback)"
        "${PYTHON}" "${REPO_DIR}/phase0/p0a/04_assign_family_labels.py" \
            --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv"
    fi
fi

if [ ! -f "${FAMILY_LABELS}" ]; then
    echo "ERROR: missing ${FAMILY_LABELS}" >&2
    echo "  Wait for HMMER (02_traditional_labels) or set FAMILY_LABELS=..." >&2
    exit 1
fi

N_FAM=$("${PYTHON}" - <<PY
import csv
from pathlib import Path
p = Path("${FAMILY_LABELS}")
n = 0
with open(p) as f:
    for r in csv.DictReader(f, delimiter="\t"):
        if r.get("primary_family_label"):
            n += 1
print(n)
PY
)
if [ "${N_FAM}" -lt 100 ]; then
    echo "ERROR: only ${N_FAM} Pfam-labeled CDS in ${FAMILY_LABELS}" >&2
    echo "  GFF pfam_ids are empty on this panel — use HMMER family_labels_hmmer.tsv" >&2
    exit 1
fi
echo "family labels: ${N_FAM} labeled CDS from ${FAMILY_LABELS}"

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
    --family-labels "${FAMILY_LABELS}" \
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
