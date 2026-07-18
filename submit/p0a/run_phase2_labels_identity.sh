#!/bin/bash
#SBATCH --job-name=p0a_phase2_labels_id
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --mem=128G
#SBATCH --time=12:00:00
#SBATCH --output=phase0/logs/p0a_phase2_labels_id_%j.out
#SBATCH --error=phase0/logs/p0a_phase2_labels_id_%j.err

# Phase 2 broad labels + MMseqs identity + attach cluster_* on cds_phase2.
#
# Required env (example):
#   export PHASE2_CDS_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/cds_phase2
#
# Interactive / sbatch:
#   bash submit/p0a/run_phase2_labels_identity.sh
#   sbatch submit/p0a/run_phase2_labels_identity.sh
#   PHASE2_STEPS=labels bash submit/p0a/run_phase2_labels_identity.sh
#   PHASE2_STEPS=identity,splits bash submit/p0a/run_phase2_labels_identity.sh
#
# Note: Phase 2 development/confirmation roles stay in
# phase0/data/phase2_panel_genomes.tsv (phase2_role). split_* from 05_splits
# are secondary; cluster_* are required for identity masking.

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
LABELS_DIR="${PHASE2_LABELS_DIR:-${REPO_DIR}/phase0/labels_phase2}"
IDENTITY_DIR="${PHASE2_IDENTITY_DIR:-${REPO_DIR}/phase0/identity_phase2}"
SPLITS_DIR="${PHASE2_SPLITS_DIR:-${REPO_DIR}/phase0/splits_phase2}"
STEPS="${PHASE2_STEPS:-labels,identity,splits}"
SEED="${PHASE2_SEED:-20260717}"
THREADS="${PHASE0_THREADS:-${SLURM_CPUS_PER_TASK:-32}}"
MIN_GENOMES="${PHASE2_MIN_GENOMES:-150}"

mkdir -p phase0/logs "${LABELS_DIR}" "${IDENTITY_DIR}" "${SPLITS_DIR}"

META="${CDS_DIR}/cds_metadata.tsv"
FAA="${CDS_DIR}/protein_sequences.faa"

echo "=== Phase 2 labels + identity ==="
echo "REPO=${REPO_DIR}"
echo "CDS_DIR=${CDS_DIR}"
echo "LABELS_DIR=${LABELS_DIR}"
echo "IDENTITY_DIR=${IDENTITY_DIR}"
echo "SPLITS_DIR=${SPLITS_DIR}"
echo "STEPS=${STEPS}"
echo "THREADS=${THREADS}"
echo "MIN_GENOMES=${MIN_GENOMES}"

if [[ ! -f "${META}" || ! -f "${FAA}" ]]; then
  echo "ERROR: need ${META} and ${FAA} (run extract first)" >&2
  exit 1
fi

"${PYTHON}" - <<PY
import csv
from pathlib import Path
p = Path("${META}")
rows = list(csv.DictReader(open(p), delimiter="\t"))
gens = {r["genome_id"] for r in rows}
elig = sum(1 for r in rows if r.get("eligible") in {"True", "true", "1"})
print(f"preflight cds_rows={len(rows)} eligible={elig} genomes={len(gens)}")
min_g = int("${MIN_GENOMES}")
if len(gens) < min_g:
    raise SystemExit(f"ERROR: expected >={min_g} genomes, got {len(gens)}")
PY

step_enabled() {
  echo ",${STEPS}," | grep -q ",${1},"
}

if step_enabled labels; then
  echo ">>> broad labels"
  "${PYTHON}" phase0/p0a/03_assign_broad_labels.py \
    --metadata "${META}" \
    --rules phase0/data/broad_label_rules.yaml \
    --output-labels "${LABELS_DIR}/broad_labels.tsv" \
    --provenance "${LABELS_DIR}/broad_label_rules.provenance.json"
fi

if step_enabled identity; then
  if ! command -v mmseqs >/dev/null 2>&1; then
    echo "ERROR: mmseqs not in PATH" >&2
    exit 1
  fi
  echo ">>> identity clusters (mmseqs=$(command -v mmseqs))"
  "${PYTHON}" phase0/p0a/04_identity_clusters.py \
    --metadata "${META}" \
    --protein_faa "${FAA}" \
    --output_dir "${IDENTITY_DIR}" \
    --threads "${THREADS}" \
    --seed "${SEED}"
fi

if step_enabled splits; then
  echo ">>> attach cluster_* (+ secondary split_* )"
  "${PYTHON}" phase0/p0a/05_splits.py \
    --metadata "${META}" \
    --output_dir "${SPLITS_DIR}" \
    --identity_dir "${IDENTITY_DIR}" \
    --phase P0-A \
    --seed "${SEED}"
fi

echo "=== labels/identity done ==="
ls -lh "${LABELS_DIR}/broad_labels.tsv" 2>/dev/null || true
ls -lh "${IDENTITY_DIR}"/identity_clusters_{90,70,50}.tsv 2>/dev/null || true
"${PYTHON}" - <<PY
import csv
from pathlib import Path
meta = Path("${META}")
rows = list(csv.DictReader(open(meta), delimiter="\t"))
n = len(rows)
has70 = sum(1 for r in rows if (r.get("cluster_70") or "").strip())
has_broad = sum(1 for r in rows if (r.get("broad_label") or "").strip())
elig = sum(1 for r in rows if r.get("eligible") in {"True", "true", "1"})
print(f"cds_rows={n} eligible={elig} with_broad_label={has_broad} with_cluster_70={has70}")
PY
