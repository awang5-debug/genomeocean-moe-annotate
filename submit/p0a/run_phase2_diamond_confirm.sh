#!/bin/bash
#SBATCH --job-name=p0a_phase2_diamond_confirm
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --mem=128G
#SBATCH --time=24:00:00
#SBATCH --output=phase0/logs/p0a_phase2_diamond_confirm_%j.out
#SBATCH --error=phase0/logs/p0a_phase2_diamond_confirm_%j.err

# Phase 2 DIAMOND-confirm (confirmation queries; atlas = all development).
# Does NOT retune calibration — bind/evaluate later with locked development JSON.
#
#   export PHASE2_CDS_DIR=.../phase0/cds_phase2
#   sbatch submit/p0a/run_phase2_diamond_confirm.sh
#   bash submit/p0a/run_phase2_diamond_confirm.sh --smoke   # 2 confirmation genomes

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
  REPO_DIR="${SLURM_SUBMIT_DIR}"
else
  REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
# shellcheck source=/dev/null
source "${REPO_DIR}/phase0/p0a/env.sh"

SMOKE=0
[[ "${1:-}" == "--smoke" ]] && SMOKE=1

CDS_DIR="${PHASE2_CDS_DIR:-${REPO_DIR}/phase0/cds_phase2}"
PANEL="${PHASE2_PANEL:-${REPO_DIR}/phase0/data/phase2_panel_genomes.tsv}"
EXPECTED_SHA="${PHASE2_PANEL_SHA256:-0ee71c349a405025ac779bfa6733496887e115b245a5546e3944bda04b946449}"
WORKDIR="${PHASE2_DIAMOND_WORKDIR:-${REPO_DIR}/phase0/diamond_phase2/confirm}"
THREADS="${PHASE0_THREADS:-${SLURM_CPUS_PER_TASK:-32}}"

META="${CDS_DIR}/cds_metadata.tsv"
FAA="${CDS_DIR}/protein_sequences.faa"

mkdir -p phase0/logs "${WORKDIR}"

echo "=== Phase 2 diamond-confirm ==="
echo "REPO=${REPO_DIR}"
echo "CDS_DIR=${CDS_DIR}"
echo "PANEL=${PANEL}"
echo "WORKDIR=${WORKDIR}"
echo "THREADS=${THREADS}"
echo "SMOKE=${SMOKE}"

for f in "${META}" "${FAA}" "${PANEL}"; do
  [[ -f "${f}" ]] || { echo "ERROR: missing ${f}" >&2; exit 1; }
done

if ! command -v diamond >/dev/null 2>&1 && [[ ! -x "${HOME}/bin/diamond" ]]; then
  echo "ERROR: diamond not in PATH or ~/bin/diamond" >&2
  exit 1
fi

# Require cluster_70 populated
"${PYTHON}" - <<PY
import csv
from pathlib import Path
rows = list(csv.DictReader(open("${META}"), delimiter="\t"))
elig = [r for r in rows if r.get("eligible") == "True"]
has70 = sum(1 for r in elig if (r.get("cluster_70") or "").strip())
broad = sum(1 for r in elig if (r.get("broad_label") or "").strip())
print(f"preflight eligible={len(elig)} with_cluster_70={has70} with_broad={broad}")
if has70 < len(elig):
    raise SystemExit("ERROR: cluster_70 incomplete — rerun labels/identity")
PY

SMOKE_ARGS=()
OUT_DIR="${WORKDIR}"
if [[ "${SMOKE}" -eq 1 ]]; then
  OUT_DIR="${WORKDIR}_smoke2"
  mkdir -p "${OUT_DIR}"
  SMOKE_ARGS=(--smoke-n-genomes 2)
  echo "SMOKE: 2 confirmation genomes (+ full development atlas) → ${OUT_DIR}"
fi

"${PYTHON}" phase0/p0a/57_run_phase2_diamond.py \
  --metadata "${META}" \
  --protein-faa "${FAA}" \
  --panel "${PANEL}" \
  --role confirmation \
  --identity hard \
  --threads "${THREADS}" \
  --workdir "${OUT_DIR}" \
  --per-query-output "${OUT_DIR}/diamond_per_query.tsv" \
  --predictions-output "${OUT_DIR}/diamond_predictions.tsv" \
  --expected-panel-sha256 "${EXPECTED_SHA}" \
  "${SMOKE_ARGS[@]}"

echo "=== diamond-confirm done ==="
ls -lh "${OUT_DIR}/diamond_per_query.tsv" "${OUT_DIR}/diamond_predictions.tsv"
"${PYTHON}" - <<PY
import csv, json
from pathlib import Path
pq = Path("${OUT_DIR}/diamond_per_query.tsv")
rows = list(csv.DictReader(open(pq), delimiter="\t"))
n_gap = sum(1 for r in rows if r.get("is_gap") == "1")
n_abs = sum(1 for r in rows if r.get("abstain") == "1")
n_short = sum(1 for r in rows if int(float(r.get("n_postmask_neighbors") or 0)) < 10)
print(f"queries={len(rows)} gap≈{n_gap} abstain={n_abs} postmask_shortfall={n_short}")
prov = pq.with_suffix(".provenance.json")
if prov.is_file():
    print("provenance", json.load(open(prov)).get("n_atlas"), "atlas",
          "role", json.load(open(prov)).get("role"))
PY

# Optional coverage diagnostics
"${PYTHON}" phase0/p0a/45_diamond_coverage_diagnostics.py \
  --diamond-per-query "${OUT_DIR}/diamond_per_query.tsv" \
  --metadata "${META}" \
  --output "${OUT_DIR}/diamond_coverage_diagnostics.md" || true
