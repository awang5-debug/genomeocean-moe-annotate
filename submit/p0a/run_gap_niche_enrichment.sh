#!/bin/bash
#SBATCH --job-name=p0a_gap_niche
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=64G
#SBATCH --time=02:00:00
#SBATCH --output=phase0/logs/p0a_gap_niche_%j.out
#SBATCH --error=phase0/logs/p0a_gap_niche_%j.err

# Workstream A: MoE gap-niche enrichment (MoE-only vs Neither + Q1–Q5).
# CPU only — loads Phase 2 metadata / optional F5 + DIAMOND phenotypes.
#
#   sbatch submit/p0a/run_gap_niche_enrichment.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
mkdir -p "${REPO_DIR}/phase0/logs" "${REPO_DIR}/phase0/reports"
source "${REPO_DIR}/phase0/p0a/env.sh"

PRED="${GAP_PRED:-${REPO_DIR}/phase0/retrieval_phase2/gap_confirm/gap_moe_vs_bc3_predictions.tsv}"
META="${GAP_META:-${REPO_DIR}/phase0/cds_phase2/cds_metadata.tsv}"
F5="${GAP_F5:-${REPO_DIR}/phase0/features_phase2/F5.npy}"
CDS_IDS="${GAP_CDS_IDS:-${REPO_DIR}/phase0/cds_phase2/cds_metadata.tsv}"
DIAMOND="${GAP_DIAMOND:-${REPO_DIR}/phase0/diamond_phase2/confirm/diamond_per_query.tsv}"
PANEL="${GAP_PANEL:-${REPO_DIR}/phase0/data/phase2_panel_genomes.tsv}"
OUT_JSON="${GAP_OUT_JSON:-${REPO_DIR}/phase0/reports/gap_niche_enrichment.json}"
OUT_MD="${GAP_OUT_MD:-${REPO_DIR}/phase0/reports/gap_niche_enrichment.md}"

for f in "${PRED}" "${META}" "${DIAMOND}" "${PANEL}"; do
    if [ ! -f "${f}" ]; then
        echo "ERROR: missing ${f}" >&2
        exit 1
    fi
done

echo "host=$(hostname) job=${SLURM_JOB_ID:-local} python=${PYTHON}"
echo "predictions=${PRED}"
echo "metadata=${META}"
echo "f5=${F5} (optional if missing)"
echo "diamond=${DIAMOND}"
echo "panel=${PANEL}"

ARGS=(
    --predictions "${PRED}"
    --metadata "${META}"
    --cds-ids "${CDS_IDS}"
    --diamond-per-query "${DIAMOND}"
    --panel "${PANEL}"
    --out-json "${OUT_JSON}"
    --out-md "${OUT_MD}"
)
if [ -f "${F5}" ]; then
    ARGS+=(--f5 "${F5}")
else
    echo "WARN: F5 missing at ${F5}; Q1 will use metadata entropy fallback if present"
    ARGS+=(--f5 "")
fi

"${PYTHON}" -u "${REPO_DIR}/phase0/p0a/56_gap_niche_enrichment.py" "${ARGS[@]}"
echo "done decision=$(${PYTHON} -c "import json; print(json.load(open('${OUT_JSON}'))['decision']['decision'])")"
echo "pursue_entropy_weighted_arm=$(${PYTHON} -c "import json; print(json.load(open('${OUT_JSON}'))['decision'].get('pursue_entropy_weighted_arm'))")"
