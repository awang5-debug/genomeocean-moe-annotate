#!/bin/bash
#SBATCH --job-name=p0a_cw_hyg
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=01:30:00
#SBATCH --output=phase0/logs/p0a_composition_weak_hygiene_%j.out
#SBATCH --error=phase0/logs/p0a_composition_weak_hygiene_%j.err

# Post-LRC hygiene from 2026-07-14 results review:
#   1) QC existing remote_family slice (zero-id fraction) — descriptive
#   2) Re-run MoE annotator v2 with HMMER family labels (fixes L3 n_called=0)
#   3) Refresh Phase 1C report + composition_weak decision wording
#
# Does NOT reopen MoE vs BC3 retrieval (no REBUILD here).
# Confirmatory cleaner Regime A rebuild = separate job with AC-sized resources:
#   sbatch submit/p0a/run_composition_weak_rebuild_a.sh
#
#   sbatch submit/p0a/run_composition_weak_hygiene.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
source "${REPO_DIR}/phase0/p0a/env.sh"

HMMER="${REPO_DIR}/phase0/labels/family_labels_hmmer.tsv"

if [ "${REBUILD_REMOTE:-0}" = "1" ]; then
    echo "ERROR: REBUILD_REMOTE=1 is no longer supported on this light hygiene job." >&2
    echo "Use: sbatch submit/p0a/run_composition_weak_rebuild_a.sh" >&2
    exit 1
fi

echo ">>> remote slice QC (existing artifact; descriptive — no --require-observed-pident)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/35_remote_family_slice_qc.py" \
    --slice "${REPO_DIR}/phase0/reports/remote_family_query_slice.tsv" \
    --histogram "${REPO_DIR}/phase0/reports/remote_family_id_histogram.tsv" \
    --output "${REPO_DIR}/phase0/reports/remote_family_slice_qc.md"

echo ">>> re-annotate MoE v2 with HMMER family labels"
FAMILY_LABELS="${HMMER}" MOE_VIEW=F7 bash "${REPO_DIR}/submit/p0a/run_annotate_moe_v2.sh"

echo ">>> Phase 1C report"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/28_annotator_phase1c_report.py" \
    --annotations-dir "${REPO_DIR}/phase0/annotations" \
    --output "${REPO_DIR}/phase0/reports/annotator_phase1c_report.md"

echo ">>> refresh decision"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/34_composition_weak_decision.py" \
    --output "${REPO_DIR}/phase0/reports/composition_weak_decision.md"

echo "Done hygiene."
echo "  phase0/reports/remote_family_slice_qc.md"
echo "  phase0/reports/annotator_phase1c_report.md"
echo "  phase0/reports/composition_weak_decision.md"
echo "For confirmatory Regime A rebuild: sbatch submit/p0a/run_composition_weak_rebuild_a.sh"
