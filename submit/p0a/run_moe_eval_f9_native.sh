#!/bin/bash
#SBATCH --job-name=p0a_f9_native
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=10:00:00
#SBATCH --output=phase0/logs/p0a_f9_native_%j.out
#SBATCH --error=phase0/logs/p0a_f9_native_%j.err

# MoE-native matrix including F9 window views when present.
# Soft-degrades if F9.npy is missing (warns and falls back to F1–F7).

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"

source "${REPO_DIR}/phase0/p0a/env.sh"
mkdir -p phase0/logs phase0/atlas phase0/retrieval phase0/reports

METADATA="${REPO_DIR}/phase0/cds/cds_metadata.tsv"
VECTORS="${REPO_DIR}/phase0/cds/cds_vectors.npz"
FEATURES="${REPO_DIR}/phase0/features"
F2="${FEATURES}/F2.npy"
OUT="${REPO_DIR}/phase0/retrieval/f9_native_metrics.tsv"
PER_Q="${REPO_DIR}/phase0/retrieval/f9_native_per_query.tsv"

for f in "${METADATA}" "${VECTORS}" "${F2}"; do
    [ -f "${f}" ] || { echo "ERROR: missing ${f}" >&2; exit 1; }
done

# Prefer F9 views when present; otherwise fall back to F1–F7 (still useful).
F9_VIEWS=""
for v in F9 F9_300 F9_600 F9_900; do
    if [ -f "${FEATURES}/${v}.npy" ]; then
        F9_VIEWS="${F9_VIEWS}${F9_VIEWS:+,}${v}"
    fi
done
BASE_VIEWS="F7,F2,F5,F4,F3,F1"
if [ -n "${F9_VIEWS}" ]; then
    VIEWS="${F9_VIEWS},${BASE_VIEWS}"
    echo "INFO: F9 features present — evaluating ${VIEWS}"
else
    VIEWS="${BASE_VIEWS}"
    echo "WARN: F9.npy / F9_* missing — evaluating F1–F7 only." >&2
    echo "WARN: Run GPU extract+merge (submit/p0a/run_moe_overnight_f9.sh) before claiming F9 results." >&2
fi

run_eval() {
    local split_policy="$1"
    local label_field="$2"
    local fresh_flag="$3"
    shift 3
    local identities=("$@")
    local atlas="${REPO_DIR}/phase0/atlas/atlas_A1_${split_policy}_members.tsv"
    local extra=()
    [ "${fresh_flag}" = "fresh" ] && extra+=(--fresh)

    "${PYTHON}" "${REPO_DIR}/phase0/p0a/06_atlas_build.py" \
        --metadata "${METADATA}" \
        --features "${F2}" \
        --atlas-id A1 \
        --split-policy "${split_policy}" \
        --output-dir "${REPO_DIR}/phase0/atlas"

    local id_args=()
    for id in "${identities[@]}"; do
        id_args+=(--identity "${id}")
    done

    "${PYTHON}" "${REPO_DIR}/phase0/p0a/08_retrieval.py" \
        --metadata "${METADATA}" \
        --vectors "${VECTORS}" \
        --f2 "${F2}" \
        --features-dir "${FEATURES}" \
        --atlas-members "${atlas}" \
        --split-policy "${split_policy}" \
        --query-split query \
        --label-field "${label_field}" \
        "${id_args[@]}" \
        --ks 1,5,10 \
        --views "${VIEWS}" \
        --per-query-output "${PER_Q}" \
        --output "${OUT}" \
        "${extra[@]}"
}

run_eval random broad fresh medium hard very_hard
run_eval random genus append medium hard very_hard
run_eval leave_genus broad append medium hard very_hard
run_eval leave_genus genus append medium

echo "Done: ${OUT}"
