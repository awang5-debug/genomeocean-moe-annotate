#!/bin/bash
#SBATCH --job-name=p0a_blast_gap
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --mem=128G
#SBATCH --time=48:00:00
#SBATCH --output=phase0/logs/p0a_blast_gap_ceiling_%j.out
#SBATCH --error=phase0/logs/p0a_blast_gap_ceiling_%j.err

# Workstream C: BLAST + DIAMOND-ultra ceiling on DIAMOND gaps vs MoE/BC3.
# Primary cohort: no_raw_alignment. Does NOT block overnight A/E.
# Does NOT authorize MoE Pass.
#
# Prerequisites (LRC):
#   blastp + makeblastdb on PATH
#   diamond on PATH
#   confirmation gap IDs + diamond per-query + sealed MoE/BC3 gap preds
#
#   sbatch submit/p0a/run_blast_gap_ceiling.sh
#   COHORT=all_gaps sbatch --export=ALL submit/p0a/run_blast_gap_ceiling.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
  REPO_DIR="${SLURM_SUBMIT_DIR}"
else
  REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
# shellcheck source=/dev/null
source "${REPO_DIR}/phase0/p0a/env.sh"

mkdir -p phase0/logs phase0/reports team_reviews/artifacts \
  phase0/retrieval_phase2/gap_ceiling phase0/.scratch/blast_gap_ceiling

CDS_DIR="${PHASE2_CDS_DIR:-${REPO_DIR}/phase0/cds_phase2}"
META="${CDS_DIR}/cds_metadata.tsv"
FAA="${CDS_DIR}/protein_sequences.faa"
PANEL="${PHASE2_PANEL:-${REPO_DIR}/phase0/data/phase2_panel_genomes.tsv}"
GAP_IDS="${REPO_DIR}/phase0/diamond_phase2/confirm/gap_query_ids.tsv"
DIAMOND_PQ="${REPO_DIR}/phase0/diamond_phase2/confirm/diamond_per_query.tsv"
ATLAS="${PHASE2_ATLAS_MEMBERS:-${REPO_DIR}/phase0/atlas/phase2_development_atlas_members.tsv}"
OUT_DIR="${REPO_DIR}/phase0/retrieval_phase2/gap_ceiling"
WORK="${REPO_DIR}/phase0/.scratch/blast_gap_ceiling"
COHORT="${COHORT:-primary}"
THREADS="${PHASE0_THREADS:-${SLURM_CPUS_PER_TASK:-32}}"

MOE_PRED="${PHASE2_MOE_GAP_PREDICTIONS:-${REPO_DIR}/phase0/retrieval_phase2/gap_confirm/MoE_gap_predictions.tsv}"
BC3_PRED="${PHASE2_BC3_GAP_PREDICTIONS:-${REPO_DIR}/phase0/retrieval_phase2/gap_confirm/BC3_aa_predictions.tsv}"
# Fallback: combined sealed file
SEALED="${REPO_DIR}/phase0/retrieval_phase2/gap_confirm/gap_moe_vs_bc3_predictions.tsv"

require_file() { [ -f "$1" ] || { echo "ERROR: missing $1" >&2; exit 1; }; }

echo "=== Workstream C BLAST gap ceiling ==="
echo "REPO=${REPO_DIR}"
echo "COHORT=${COHORT}"
echo "code_commit=$(git rev-parse HEAD 2>/dev/null || echo unknown)"

require_file "${META}"
require_file "${FAA}"
require_file "${PANEL}"
require_file "${GAP_IDS}"
require_file "${DIAMOND_PQ}"

if ! command -v blastp >/dev/null 2>&1; then
  echo "ERROR: blastp not on PATH — install NCBI BLAST+ before this arm" >&2
  exit 1
fi
if ! command -v makeblastdb >/dev/null 2>&1; then
  echo "ERROR: makeblastdb not on PATH" >&2
  exit 1
fi
command -v diamond >/dev/null 2>&1 || {
  echo "ERROR: diamond not on PATH (needed for ultra-sensitive control)" >&2
  exit 1
}

ATLAS_ARGS=()
# B1: default atlas = 57 confirmation (all eligible development via 71.build_development_atlas).
# Do NOT pass phase2_development_atlas_members.tsv (60) — that is label-filtered and
# incomparable to the DIAMOND gap definition. Opt-in only for non-primary checks:
#   FORCE_RETRIEVAL_ATLAS=1 sbatch --export=ALL submit/p0a/run_blast_gap_ceiling.sh
if [ "${FORCE_RETRIEVAL_ATLAS:-0}" = "1" ]; then
  if [ -f "${ATLAS}" ]; then
    echo "WARN: FORCE_RETRIEVAL_ATLAS=1 — using label-filtered 60 members (non-primary)"
    ATLAS_ARGS=(--atlas-members "${ATLAS}")
  else
    echo "ERROR: FORCE_RETRIEVAL_ATLAS=1 but missing ${ATLAS}" >&2
    exit 1
  fi
else
  echo "atlas_policy=57_eligible_development (omit --atlas-members)"
fi

echo "=== 71 search (BLAST + DIAMOND-ultra) ==="
"${PYTHON}" phase0/p0a/71_blast_gap_ceiling.py \
  --gap-ids "${GAP_IDS}" \
  --diamond-per-query "${DIAMOND_PQ}" \
  --metadata "${META}" \
  --protein-faa "${FAA}" \
  --panel "${PANEL}" \
  "${ATLAS_ARGS[@]}" \
  --workdir "${WORK}" \
  --out-dir "${OUT_DIR}" \
  --cohort "${COHORT}" \
  --threads "${THREADS}" \
  --run-blast \
  --run-diamond-ultra

# MoE/BC3 sources
MOE_ARGS=()
BC3_ARGS=()
if [ -f "${MOE_PRED}" ] && [ -f "${BC3_PRED}" ]; then
  MOE_ARGS=("${MOE_PRED}")
  BC3_ARGS=("${BC3_PRED}")
elif [ -f "${SEALED}" ]; then
  echo "using sealed combined preds ${SEALED}"
  MOE_ARGS=("${SEALED}")
  BC3_ARGS=("${SEALED}")
else
  echo "ERROR: missing MoE/BC3 gap predictions" >&2
  exit 1
fi

echo "=== 72 compare ==="
"${PYTHON}" phase0/p0a/72_compare_blast_moe_on_gaps.py \
  --cohort-ids "${OUT_DIR}/cohort_query_ids.tsv" \
  --cohort-phenotypes "${OUT_DIR}/cohort_phenotypes.tsv" \
  --blast-predictions "${OUT_DIR}/BLAST_gap_predictions.tsv" \
  --diamond-ultra-predictions "${OUT_DIR}/DIAMOND_ultra_gap_predictions.tsv" \
  --moe-predictions "${MOE_ARGS[0]}" \
  --bc3-predictions "${BC3_ARGS[0]}" \
  --ceiling-provenance "${OUT_DIR}/blast_gap_ceiling.provenance.json" \
  --output phase0/reports/blast_gap_ceiling.md \
  --team-reviews-copy team_reviews/artifacts/blast_gap_ceiling.md

"${PYTHON}" - <<PY
import json
from pathlib import Path
pkg = json.loads(Path("phase0/reports/blast_gap_ceiling.json").read_text())
pi = pkg.get("primary_interpretation") or {}
print("primary_decision", pi.get("decision"))
print("n_cohort", pkg.get("n_cohort"))
print("phenotype_counts", pkg.get("phenotype_counts"))
print("product_pass_authorized", pkg.get("product_pass_authorized"))
PY

ls -lh "${OUT_DIR}"/BLAST_gap_predictions.tsv \
  "${OUT_DIR}"/DIAMOND_ultra_gap_predictions.tsv \
  phase0/reports/blast_gap_ceiling.{md,json} \
  team_reviews/artifacts/blast_gap_ceiling.{md,json}
echo "BANNER: Workstream C BLAST gap ceiling complete (non-product)"
