#!/bin/bash
#SBATCH --job-name=p0a_phase2_hmmer
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=48G
#SBATCH --time=48:00:00
#SBATCH --output=phase0/logs/p0a_phase2_traditional_labels_%j.out
#SBATCH --error=phase0/logs/p0a_phase2_traditional_labels_%j.err

# Phase2 HMMER Pfam → labels_phase2 + merge into cds_phase2 metadata.
# Unblocks Workstream A family_mv_k10 and Q2 multidomain.
#
#   sbatch submit/p0a/run_phase2_traditional_labels.sh

export PATH="${HOME}/bin:${PATH}"
set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
  REPO_DIR="${SLURM_SUBMIT_DIR}"
else
  REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
# shellcheck source=/dev/null
source "${REPO_DIR}/phase0/p0a/env.sh"

CDS_DIR="${PHASE2_CDS_DIR:-${REPO_DIR}/phase0/cds_phase2}"
META="${CDS_DIR}/cds_metadata.tsv"
FAA="${CDS_DIR}/protein_sequences.faa"
OUT_DIR="${REPO_DIR}/phase0/labels_phase2"
PFAM="${PFAM_HMM:-${REPO_DIR}/phase0/data/pfam/Pfam-A.hmm}"
THREADS="${PHASE0_THREADS:-${SLURM_CPUS_PER_TASK:-16}}"

mkdir -p phase0/logs "${OUT_DIR}"

for f in "${META}" "${FAA}" "${PFAM}"; do
  [[ -f "${f}" ]] || { echo "ERROR: missing ${f}" >&2; exit 1; }
done
command -v hmmscan >/dev/null 2>&1 || { echo "ERROR: hmmscan not in PATH" >&2; exit 1; }

echo "=== Phase2 traditional labels (HMMER) ==="
echo "CDS_DIR=${CDS_DIR}"
echo "OUT_DIR=${OUT_DIR}"
echo "THREADS=${THREADS}"

"${PYTHON}" "${REPO_DIR}/phase0/p0a/02_traditional_labels.py" \
  --metadata "${META}" \
  --protein-faa "${FAA}" \
  --pfam-hmm "${PFAM}" \
  --cpus "${THREADS}" \
  --architecture-scope eligible \
  --family-scope eligible \
  --scratch-dir "${REPO_DIR}/phase0/.scratch/hmmer_phase2" \
  --architecture-output "${OUT_DIR}/domain_architecture.tsv" \
  --output "${OUT_DIR}/family_labels_hmmer.tsv"

echo "=== merge family/domain into cds_phase2 metadata ==="
META_BAK="${META}.pre_family_merge.bak.tsv"
cp -f "${META}" "${META_BAK}"
echo "metadata_backup=${META_BAK}"
echo "metadata_pre_merge_sha256=$(${PYTHON} -c "from pathlib import Path; import hashlib; p=Path('${META_BAK}'); print(hashlib.sha256(p.read_bytes()).hexdigest())")"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/70_merge_phase2_family_into_metadata.py" \
  --metadata "${META}" \
  --family-labels "${OUT_DIR}/family_labels_hmmer.tsv" \
  --domain-architecture "${OUT_DIR}/domain_architecture.tsv" \
  --output "${META}" \
  --min-eligible-fill-rate "${MIN_FAMILY_FILL_RATE:-0.50}"

ls -lh "${OUT_DIR}/family_labels_hmmer.tsv" "${OUT_DIR}/domain_architecture.tsv" "${META_BAK}"
echo "BANNER: Phase2 HMMER labels ready → run_gap_family_retrieval_confirm.sh"
