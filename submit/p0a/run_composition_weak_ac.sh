#!/bin/bash
#SBATCH --job-name=p0a_cw_ac
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=08:00:00
#SBATCH --output=phase0/logs/p0a_composition_weak_ac_%j.out
#SBATCH --error=phase0/logs/p0a_composition_weak_ac_%j.err

# Phase 1B Regimes A (remote_family) + C (hypothetical_but_evidenced).
# CPU: MMseqs easy-search + F7/BC3 retrieval on query slices.
#
#   sbatch submit/p0a/run_composition_weak_ac.sh
#
# AC uses --max-seqs 1000 but does NOT pass --require-observed-pident.
# Remote QC from this path is descriptive. Confirmatory cleaner A:
#   sbatch submit/p0a/run_composition_weak_rebuild_a.sh
#
# Prereg: phase0/reports/phase1b_composition_weak_preregistration.md

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
source "${REPO_DIR}/phase0/p0a/env.sh"

ATLAS="${REPO_DIR}/phase0/atlas/atlas_A1_leave_genus_members.tsv"
FAM="${REPO_DIR}/phase0/labels/family_labels_hmmer.tsv"
FAA="${REPO_DIR}/phase0/cds/protein_sequences.faa"

for req in "${ATLAS}" "${FAM}" "${FAA}" \
    "${REPO_DIR}/phase0/features/F2.npy" \
    "${REPO_DIR}/phase0/features/F7.npy" \
    "${REPO_DIR}/phase0/cds/cds_vectors.npz"; do
    if [ ! -f "${req}" ]; then
        echo "ERROR: missing ${req}" >&2
        exit 1
    fi
done

echo ">>> Regime A: remote family slice"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/30_build_remote_family_slice.py" \
    --atlas-members "${ATLAS}" \
    --family-labels "${FAM}" \
    --protein-faa "${FAA}" \
    --threads "${SLURM_CPUS_PER_TASK:-8}" \
    --max-pident 40 \
    --max-seqs 1000 \
    --output "${REPO_DIR}/phase0/reports/remote_family_query_slice.tsv"

echo ">>> remote slice QC"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/35_remote_family_slice_qc.py" \
    --output "${REPO_DIR}/phase0/reports/remote_family_slice_qc.md"

SLICE_A="${REPO_DIR}/phase0/reports/remote_family_query_slice.tsv"
N_A=$("${PYTHON}" -c "print(sum(1 for _ in open('${SLICE_A}'))-1)")
echo "remote_family slice n=${N_A}"
if [ "${N_A}" -lt 50 ]; then
    echo "ERROR: remote slice too small (n=${N_A})" >&2
    exit 1
fi

echo ">>> Regime A retrieval F7 vs BC3_aa"
MET_A="${REPO_DIR}/phase0/retrieval/remote_family_metrics.tsv"
PQ_A="${REPO_DIR}/phase0/retrieval/remote_family_per_query.tsv"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/08_retrieval.py" \
    --fresh \
    --views F7,BC3_aa \
    --atlas-members "${ATLAS}" \
    --split-policy leave_genus \
    --query-split query \
    --identity hard \
    --label-field family \
    --family-labels "${FAM}" \
    --query-ids-file "${SLICE_A}" \
    --regime remote_family \
    --output "${MET_A}" \
    --per-query-output "${PQ_A}"

"${PYTHON}" "${REPO_DIR}/phase0/p0a/33_composition_weak_eval_summary.py" \
    --per-query "${PQ_A}" \
    --regime remote_family \
    --slice-tsv "${SLICE_A}" \
    --output "${REPO_DIR}/phase0/reports/remote_family_eval_summary.md"

echo ">>> Regime C: hypo-evidenced slice"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/31_build_hypo_evidenced_slice.py" \
    --atlas-members "${ATLAS}" \
    --family-labels "${FAM}" \
    --output "${REPO_DIR}/phase0/reports/hypothetical_evidenced_query_slice.tsv"

SLICE_C="${REPO_DIR}/phase0/reports/hypothetical_evidenced_query_slice.tsv"
N_C=$("${PYTHON}" -c "print(sum(1 for _ in open('${SLICE_C}'))-1)")
echo "hypo_evidenced slice n=${N_C}"

if [ "${N_C}" -ge 50 ]; then
    MET_C="${REPO_DIR}/phase0/retrieval/hypothetical_evidenced_metrics.tsv"
    PQ_C="${REPO_DIR}/phase0/retrieval/hypothetical_evidenced_per_query.tsv"
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/08_retrieval.py" \
        --fresh \
        --views F7,BC3_aa \
        --atlas-members "${ATLAS}" \
        --split-policy leave_genus \
        --query-split query \
        --identity hard \
        --label-field family \
        --family-labels "${FAM}" \
        --query-ids-file "${SLICE_C}" \
        --regime hypothetical_but_evidenced \
        --output "${MET_C}" \
        --per-query-output "${PQ_C}"

    "${PYTHON}" "${REPO_DIR}/phase0/p0a/33_composition_weak_eval_summary.py" \
        --per-query "${PQ_C}" \
        --regime hypothetical_but_evidenced \
        --slice-tsv "${SLICE_C}" \
        --output "${REPO_DIR}/phase0/reports/hypothetical_evidenced_eval_summary.md"
else
    echo "WARNING: Regime C slice n=${N_C} < 50 — skipping retrieval"
fi

echo ">>> decision draft (A±C; B may be missing)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/34_composition_weak_decision.py" \
    --output "${REPO_DIR}/phase0/reports/composition_weak_decision.md"

echo "Done."
echo "  ${REPO_DIR}/phase0/reports/remote_family_eval_summary.md"
echo "  ${REPO_DIR}/phase0/reports/hypothetical_evidenced_eval_summary.md"
echo "  ${REPO_DIR}/phase0/reports/composition_weak_decision.md"
