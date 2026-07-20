#!/bin/bash
#SBATCH --job-name=p0a_phase2_moe_gap
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=128G
#SBATCH --time=12:00:00
#SBATCH --output=phase0/logs/p0a_phase2_moe_gap_%j.out
#SBATCH --error=phase0/logs/p0a_phase2_moe_gap_%j.err

# Phase 2 MoE-vs-BC3 on formal DIAMOND gaps (development by default).
#
# Prereqs:
#   - features_phase2/F7_pca20.npy (+ F2) from run_phase2_f7_pca20.sh
#   - cds_phase2/cds_vectors.npz
#   - diamond_phase2/{dev|confirm}/diamond_per_query.tsv
#
#   export PHASE2_GAP_ROLE=development   # or confirmation
#   sbatch submit/p0a/run_phase2_moe_gap_retrieval.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
  REPO_DIR="${SLURM_SUBMIT_DIR}"
else
  REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
source "${REPO_DIR}/phase0/p0a/env.sh"

ROLE="${PHASE2_GAP_ROLE:-development}"
CDS_DIR="${PHASE2_CDS_DIR:-${REPO_DIR}/phase0/cds_phase2}"
META="${CDS_DIR}/cds_metadata.tsv"
VEC="${CDS_DIR}/cds_vectors.npz"
PANEL="${PHASE2_PANEL:-${REPO_DIR}/phase0/data/phase2_panel_genomes.tsv}"
FEATURES="${PHASE2_FEATURES_DIR:-${REPO_DIR}/phase0/features_phase2}"
ATLAS="${PHASE2_ATLAS_MEMBERS:-${REPO_DIR}/phase0/atlas/phase2_development_atlas_members.tsv}"

if [[ "${ROLE}" == "confirmation" ]]; then
  DIAMOND_DIR="${REPO_DIR}/phase0/diamond_phase2/confirm"
  OUT_DIR="${REPO_DIR}/phase0/retrieval_phase2/gap_confirm"
  EVAL_ROLE=confirmation
else
  DIAMOND_DIR="${REPO_DIR}/phase0/diamond_phase2/dev"
  OUT_DIR="${REPO_DIR}/phase0/retrieval_phase2/gap_dev"
  EVAL_ROLE=development
fi

GAP_IDS="${DIAMOND_DIR}/gap_query_ids.tsv"
PQ_DIAMOND="${DIAMOND_DIR}/diamond_per_query.tsv"
mkdir -p phase0/logs "${OUT_DIR}" phase0/atlas phase0/reports

echo "=== Phase 2 MoE gap retrieval (${ROLE}) ==="
echo "FEATURES=${FEATURES}"
echo "OUT_DIR=${OUT_DIR}"

for f in "${META}" "${VEC}" "${PANEL}" "${FEATURES}/F2.npy" "${FEATURES}/F7_pca20.npy" "${PQ_DIAMOND}"; do
  [[ -f "${f}" ]] || { echo "ERROR: missing ${f}" >&2; exit 1; }
done

if [[ ! -f "${ATLAS}" ]]; then
  echo ">>> build development atlas members"
  "${PYTHON}" phase0/p0a/60_build_phase2_atlas_members.py \
    --panel "${PANEL}" --metadata "${META}" --role development --output "${ATLAS}"
fi

if [[ ! -f "${GAP_IDS}" ]]; then
  echo ">>> export gap query ids"
  "${PYTHON}" phase0/p0a/59_export_diamond_gap_queries.py \
    --diamond-per-query "${PQ_DIAMOND}" \
    --output "${GAP_IDS}"
fi

run_view() {
  local VIEW="$1"
  local TAG="$2"
  local PQ="${OUT_DIR}/${TAG}_per_query.tsv"
  local PRED="${OUT_DIR}/${TAG}_predictions.tsv"
  echo ">>> retrieval view=${VIEW}"
  "${PYTHON}" phase0/p0a/08_retrieval.py \
    --metadata "${META}" \
    --vectors "${VEC}" \
    --f2 "${FEATURES}/F2.npy" \
    --features-dir "${FEATURES}" \
    --atlas-members "${ATLAS}" \
    --split-policy leave_genus \
    --query-split query \
    --identity hard \
    --label-field broad \
    --views "${VIEW}" \
    --query-ids-file "${GAP_IDS}" \
    --export-topk-neighbors \
    --fresh \
    --paired-common-pool \
    --output "${OUT_DIR}/${TAG}_metrics.tsv" \
    --per-query-output "${PQ}"

  echo ">>> neighbors → predictions method=${TAG}"
  "${PYTHON}" phase0/p0a/61_gap_neighbors_to_predictions.py \
    --per-query "${PQ}" \
    --metadata "${META}" \
    --method "${TAG}" \
    --feature-view "${VIEW}" \
    --output "${PRED}"
}

run_view F7_pca20 MoE_gap
run_view BC3_aa BC3_aa

COMBINED="${OUT_DIR}/gap_moe_vs_bc3_predictions.tsv"
echo ">>> combine predictions → ${COMBINED}"
"${PYTHON}" - <<PY
import csv
from pathlib import Path
paths = [
    Path("${OUT_DIR}/MoE_gap_predictions.tsv"),
    Path("${OUT_DIR}/BC3_aa_predictions.tsv"),
]
rows = []
fields = None
for p in paths:
    with open(p) as f:
        r = csv.DictReader(f, delimiter="\t")
        if fields is None:
            fields = r.fieldnames
        rows.extend(list(r))
out = Path("${COMBINED}")
with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
    w.writeheader()
    w.writerows(rows)
print(f"combined_rows={len(rows)}")
PY

EVAL_JSON="${OUT_DIR}/gap_moe_vs_bc3_eval.json"
echo '{"role":"'"${EVAL_ROLE}"'","methods":{},"note":"stub for attach_gap_gate"}' > "${EVAL_JSON}"

echo ">>> attach gap_gate (MoE_gap vs BC3_aa)"
"${PYTHON}" phase0/p0a/54_attach_gap_gate.py \
  --eval-json "${EVAL_JSON}" \
  --predictions "${COMBINED}" \
  --candidate-methods MoE_gap \
  --control-method BC3_aa \
  --output "${OUT_DIR}/gap_moe_vs_bc3_eval.json"

echo "=== MoE gap arm summary ==="
"${PYTHON}" - <<PY
import json
d = json.load(open("${OUT_DIR}/gap_moe_vs_bc3_eval.json"))
g = (d.get("methods") or {}).get("MoE_gap", {}).get("gap_gate") or {}
print("beats_bc3=", g.get("beats_bc3"))
print("delta_mean=", g.get("delta_mean"))
print("ci_lo=", g.get("ci_lo"), "ci_hi=", g.get("ci_hi"))
print("n_gap=", g.get("n_gap"), "n_genomes=", g.get("n_genomes"))
print("status=", g.get("status"))
PY

ls -lh "${COMBINED}" "${OUT_DIR}/gap_moe_vs_bc3_eval.json"
echo "=== done ==="
