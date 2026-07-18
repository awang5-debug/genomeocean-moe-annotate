#!/bin/bash
#SBATCH --job-name=p0a_phase2_extract
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --time=8:00:00
#SBATCH --output=phase0/logs/p0a_phase2_extract_%j.out
#SBATCH --error=phase0/logs/p0a_phase2_extract_%j.err

# Phase 2 CDS extract on LRC (uses downloaded .fna.gz / .gff.gz).
#
# Required env (example):
#   export PHASE2_FASTA_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/genomes/phase2/fasta
#   export PHASE2_GFF_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/genomes/phase2/gff3
#   export PHASE2_CDS_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/cds_phase2
#
# Interactive:
#   bash submit/p0a/run_phase2_extract.sh
#   bash submit/p0a/run_phase2_extract.sh --smoke   # first 2 genomes only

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

PANEL="${PHASE2_PANEL:-${REPO_DIR}/phase0/data/phase2_panel_genomes.tsv}"
FASTA_DIR="${PHASE2_FASTA_DIR:?set PHASE2_FASTA_DIR}"
GFF_DIR="${PHASE2_GFF_DIR:?set PHASE2_GFF_DIR}"
CDS_DIR="${PHASE2_CDS_DIR:-${REPO_DIR}/phase0/cds_phase2}"
MANIFEST="${PHASE2_MANIFEST:-${REPO_DIR}/phase0/data/phase2_genomes_manifest.tsv}"
EXPECTED_SHA="${PHASE2_PANEL_SHA256:-0ee71c349a405025ac779bfa6733496887e115b245a5546e3944bda04b946449}"

mkdir -p phase0/logs "${CDS_DIR}"

echo "=== Phase 2 extract ==="
echo "REPO=${REPO_DIR}"
echo "PANEL=${PANEL}"
echo "FASTA_DIR=${FASTA_DIR}"
echo "GFF_DIR=${GFF_DIR}"
echo "CDS_DIR=${CDS_DIR}"

# Panel lock
got="$("${PYTHON}" -c "import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" "${PANEL}")"
if [[ "${got}" != "${EXPECTED_SHA}" ]]; then
  echo "ERROR: panel sha256 mismatch got=${got} want=${EXPECTED_SHA}" >&2
  exit 1
fi
echo "panel sha256 OK"

n_fa=$(find "${FASTA_DIR}" -name '*.fna.gz' -type f -size +0c | wc -l)
n_gff=$(find "${GFF_DIR}" -name '*.gff.gz' -type f -size +0c | wc -l)
echo "genome files: fasta=${n_fa} gff=${n_gff}"
if [[ "${n_fa}" -lt 150 || "${n_gff}" -lt 150 ]]; then
  echo "ERROR: need 150/150 genome files before extract" >&2
  exit 1
fi

"${PYTHON}" phase0/p0a/56_build_phase2_genomes_manifest.py \
  --panel "${PANEL}" \
  --fasta-dir "${FASTA_DIR}" \
  --gff-dir "${GFF_DIR}" \
  --output "${MANIFEST}"

EXTRACT_MANIFEST="${MANIFEST}"
if [[ "${SMOKE}" -eq 1 ]]; then
  SMOKE_MANIFEST="${CDS_DIR}/phase2_genomes_manifest_smoke2.tsv"
  "${PYTHON}" - <<PY
import csv
from pathlib import Path
src = Path("${MANIFEST}")
dst = Path("${SMOKE_MANIFEST}")
rows = list(csv.DictReader(open(src), delimiter="\t"))[:2]
with open(dst, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=rows[0].keys(), delimiter="\t")
    w.writeheader()
    w.writerows(rows)
print("smoke manifest", dst, "n=", len(rows))
PY
  EXTRACT_MANIFEST="${SMOKE_MANIFEST}"
  CDS_DIR="${CDS_DIR}_smoke2"
  mkdir -p "${CDS_DIR}"
  echo "SMOKE: extracting 2 genomes → ${CDS_DIR}"
fi

"${PYTHON}" phase0/p0a/01_extract_cds.py \
  --manifest "${EXTRACT_MANIFEST}" \
  --fasta_dir "${FASTA_DIR}" \
  --gff_dir "${GFF_DIR}" \
  --output_dir "${CDS_DIR}" \
  --seed 20260717

echo "=== extract done ==="
ls -lh "${CDS_DIR}/cds_metadata.tsv" "${CDS_DIR}/cds_sequences.fna" "${CDS_DIR}/protein_sequences.faa"
"${PYTHON}" - <<PY
import csv
from pathlib import Path
p = Path("${CDS_DIR}/cds_metadata.tsv")
rows = list(csv.DictReader(open(p), delimiter="\t"))
elig = sum(1 for r in rows if r.get("eligible") in {"True", "true", "1"})
gens = len({r["genome_id"] for r in rows})
print(f"cds_rows={len(rows)} eligible={elig} genomes={gens}")
PY
