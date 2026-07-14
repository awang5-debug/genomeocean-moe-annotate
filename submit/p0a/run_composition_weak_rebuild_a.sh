#!/bin/bash
#SBATCH --job-name=p0a_cw_rebA
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=08:00:00
#SBATCH --output=phase0/logs/p0a_composition_weak_rebuild_a_%j.out
#SBATCH --error=phase0/logs/p0a_composition_weak_rebuild_a_%j.err

# Confirmatory Regime A rebuild (audit nit): AC-sized envelope for MMseqs + kNN.
# Always passes --require-observed-pident (cleaner slice). Default always re-searches
# unless you pass PIDENT_M8=/path/to.m8 into the env (maps to --pident-m8).
#
#   sbatch submit/p0a/run_composition_weak_rebuild_a.sh
#
# Does not reopen P0-B. Science Fail on prior A stands unless rebuilt paired CI flips.

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
source "${REPO_DIR}/phase0/p0a/env.sh"

ATLAS="${REPO_DIR}/phase0/atlas/atlas_A1_leave_genus_members.tsv"
HMMER="${REPO_DIR}/phase0/labels/family_labels_hmmer.tsv"
FAA="${REPO_DIR}/phase0/cds/protein_sequences.faa"

echo ">>> rebuild remote slice (max-seqs=1000, require observed pident)"
M8_ARGS=()
if [ -n "${PIDENT_M8:-}" ]; then
    M8_ARGS=(--pident-m8 "${PIDENT_M8}")
    echo "reusing m8: ${PIDENT_M8}"
fi
"${PYTHON}" "${REPO_DIR}/phase0/p0a/30_build_remote_family_slice.py" \
    --atlas-members "${ATLAS}" \
    --family-labels "${HMMER}" \
    --protein-faa "${FAA}" \
    --threads "${SLURM_CPUS_PER_TASK:-8}" \
    --max-seqs 1000 \
    --require-observed-pident \
    "${M8_ARGS[@]}" \
    --output "${REPO_DIR}/phase0/reports/remote_family_query_slice.tsv"

"${PYTHON}" "${REPO_DIR}/phase0/p0a/35_remote_family_slice_qc.py" \
    --output "${REPO_DIR}/phase0/reports/remote_family_slice_qc.md"

SLICE_A="${REPO_DIR}/phase0/reports/remote_family_query_slice.tsv"
N_A=$("${PYTHON}" -c "print(sum(1 for _ in open('${SLICE_A}'))-1)")
echo "remote_family slice n=${N_A}"
if [ "${N_A}" -lt 50 ]; then
    echo "ERROR: remote slice too small (n=${N_A})" >&2
    exit 1
fi

echo ">>> re-eval Regime A on rebuilt slice"
PQ="${REPO_DIR}/phase0/retrieval/remote_family_per_query.tsv"
MET="${REPO_DIR}/phase0/retrieval/remote_family_metrics.tsv"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/08_retrieval.py" \
    --fresh \
    --views F7,BC3_aa \
    --atlas-members "${ATLAS}" \
    --split-policy leave_genus \
    --query-split query \
    --identity hard \
    --label-field family \
    --family-labels "${HMMER}" \
    --query-ids-file "${SLICE_A}" \
    --regime remote_family \
    --output "${MET}" \
    --per-query-output "${PQ}"

"${PYTHON}" "${REPO_DIR}/phase0/p0a/33_composition_weak_eval_summary.py" \
    --per-query "${PQ}" \
    --regime remote_family \
    --slice-tsv "${SLICE_A}" \
    --output "${REPO_DIR}/phase0/reports/remote_family_eval_summary.md"

echo ">>> refresh decision"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/34_composition_weak_decision.py" \
    --output "${REPO_DIR}/phase0/reports/composition_weak_decision.md"

echo "Done rebuild A."
echo "  phase0/reports/remote_family_slice_qc.md"
echo "  phase0/reports/remote_family_eval_summary.md"
echo "  phase0/reports/composition_weak_decision.md"
