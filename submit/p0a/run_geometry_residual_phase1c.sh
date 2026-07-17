#!/bin/bash
#SBATCH --job-name=p0a_geom1c
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --time=12:00:00
#SBATCH --output=phase0/logs/p0a_geometry_residual_phase1c_%j.out
#SBATCH --error=phase0/logs/p0a_geometry_residual_phase1c_%j.err

# Phase 1C: G1 geometry, G2 residual probe, RQ-D diagnostic, G3 DIAMOND reference.
# Rerun selected stages with, for example:
#   PHASE1C_STAGES=views,g1 sbatch submit/p0a/run_geometry_residual_phase1c.sh
#   PHASE1C_STAGES=g2-smoke sbatch submit/p0a/run_geometry_residual_phase1c.sh
#   PHASE1C_STAGES=g2 sbatch submit/p0a/run_geometry_residual_phase1c.sh
# Stages: views,g1,g2-smoke,g2,diagnostic,g3,decision.
# Safe default: views,g1. Run the remaining stages explicitly after inspection.

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
source "${REPO_DIR}/phase0/p0a/env.sh"

STAGES=",${PHASE1C_STAGES:-views,g1},"
has_stage() { [[ "${STAGES}" == *",$1,"* ]]; }

ATLAS="${REPO_DIR}/phase0/atlas/atlas_A1_leave_genus_members.tsv"
FAM="${REPO_DIR}/phase0/labels/family_labels_hmmer.tsv"
FAA="${REPO_DIR}/phase0/cds/protein_sequences.faa"
FEAT="${REPO_DIR}/phase0/features"
META="${REPO_DIR}/phase0/cds/cds_metadata.tsv"
VEC="${REPO_DIR}/phase0/cds/cds_vectors.npz"
DIAMOND_BIN="${DIAMOND_BIN:-${HOME}/bin/diamond}"
THREADS="${SLURM_CPUS_PER_TASK:-8}"
PQ_BROAD="${REPO_DIR}/phase0/retrieval/geometry_g1_broad_per_query.tsv"
PQ_FAM="${REPO_DIR}/phase0/retrieval/geometry_g1_family_per_query.tsv"

mkdir -p phase0/logs phase0/retrieval phase0/reports

echo "=== preflight ==="
for req in "${ATLAS}" "${FAM}" "${FAA}" "${META}" "${VEC}" \
    "${FEAT}/F2.npy" "${FEAT}/F5.npy" "${FEAT}/F7.npy"; do
    [ -f "${req}" ] || { echo "ERROR: missing ${req}" >&2; exit 1; }
done
"${PYTHON}" - "${META}" "${FEAT}" "${VEC}" <<'PY'
import csv, sys
from pathlib import Path
import numpy as np
meta, feat, vec = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
rows = list(csv.DictReader(open(meta), delimiter="\t"))
n = len(rows)
for name, dim in (("F2", 96), ("F5", 716), ("F7", 812)):
    a = np.load(feat / f"{name}.npy", mmap_mode="r")
    assert a.shape == (n, dim), (name, a.shape, (n, dim))
b = np.load(vec, mmap_mode="r")["aa_composition"]
assert b.shape == (n, 20), ("BC3_aa", b.shape, (n, 20))
genomes = {r["genome_id"] for r in rows if r.get("eligible") == "True"}
assert len(genomes) == 20, f"locked panel expected 20 eligible genomes, got {len(genomes)}"
print(f"preflight shapes OK: rows={n}, eligible_genomes={len(genomes)}")
PY
if has_stage g2 || has_stage g2-smoke; then
    "${PYTHON}" -c "import sklearn; print('sklearn', sklearn.__version__)"
fi
if has_stage diagnostic; then
    "${PYTHON}" -c "import umap, sklearn, igraph, leidenalg, matplotlib; print('RQ-D dependencies OK')"
fi
if has_stage g3; then
    if [ ! -x "${DIAMOND_BIN}" ] && [ ! -f "${DIAMOND_BIN}" ]; then
        DIAMOND_BIN="$(command -v diamond || true)"
    fi
    [ -n "${DIAMOND_BIN}" ] || { echo "ERROR: DIAMOND not found" >&2; exit 1; }
    "${DIAMOND_BIN}" version
fi

if has_stage views; then
    echo "=== views: atlas-fit PCA and locked ablations ==="
    "${PYTHON}" phase0/p0a/36_build_reduced_views.py \
        --features-dir "${FEAT}" --metadata "${META}" --ranks 20,50,96
    "${PYTHON}" phase0/p0a/37_build_ablated_views.py \
        --features-dir "${FEAT}" --metadata "${META}"
fi

if has_stage g1; then
    echo "=== G1: broad/family retrieval ==="
    VIEWS="F7_pca20,F7_pca50,F7_pca96,F2_pca20,F7,F7_no_F5,F7_no_F2,F7_drop_F2_L0toL3,F7_drop_F2_L8toL11,BC3_aa"
    "${PYTHON}" phase0/p0a/08_retrieval.py \
        --fresh --views "${VIEWS}" --atlas-members "${ATLAS}" \
        --split-policy leave_genus --query-split query --identity hard \
        --label-field broad \
        --output phase0/retrieval/geometry_g1_broad_metrics.tsv \
        --per-query-output "${PQ_BROAD}"
    "${PYTHON}" phase0/p0a/08_retrieval.py \
        --fresh --views "${VIEWS}" --atlas-members "${ATLAS}" \
        --split-policy leave_genus --query-split query --identity hard \
        --label-field family --family-labels "${FAM}" \
        --output phase0/retrieval/geometry_g1_family_metrics.tsv \
        --per-query-output "${PQ_FAM}"
    "${PYTHON}" phase0/p0a/38_geometry_retrieval_summary.py \
        --per-query "${PQ_BROAD}" --per-query "${PQ_FAM}" \
        --primary-focus F7_pca20 --control-view BC3_aa \
        --output phase0/reports/geometry_retrieval_summary.md
fi

if has_stage g2-smoke; then
    echo "=== G2 smoke: one-fold runtime and convergence benchmark ==="
    "${PYTHON}" phase0/p0a/39_probe_beyond_bc3.py \
        --metadata "${META}" --vectors "${VEC}" --features-dir "${FEAT}" \
        --benchmark-fold first \
        --benchmark-output phase0/reports/probe_beyond_bc3_benchmark.json
fi

if has_stage g2; then
    echo "=== G2: strict leave-one-genome residual probe ==="
    BENCHMARK="phase0/reports/probe_beyond_bc3_benchmark.json"
    [ -f "${BENCHMARK}" ] || {
        echo "ERROR: run PHASE1C_STAGES=g2-smoke first; missing ${BENCHMARK}" >&2
        exit 1
    }
    "${PYTHON}" - "${BENCHMARK}" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
assert d.get("status") == "benchmark_only", d
assert not d.get("convergence_failures"), d.get("convergence_failures")
print("G2 benchmark timing:", d.get("timing_seconds"))
PY
    "${PYTHON}" phase0/p0a/39_probe_beyond_bc3.py \
        --metadata "${META}" --vectors "${VEC}" --features-dir "${FEAT}" \
        --output phase0/reports/probe_beyond_bc3.md
fi

if has_stage diagnostic; then
    echo "=== RQ-D: UMAP-15D / Leiden diagnostic ==="
    "${PYTHON}" phase0/p0a/40_routing_umap_leiden_report.py \
        --metadata "${META}" --vectors "${VEC}" --features-dir "${FEAT}" \
        --family-labels "${FAM}" --moe-view F7_pca20 \
        --output phase0/reports/geometry_umap_leiden.md
fi

if has_stage g3; then
    echo "=== G3: DIAMOND sequence-search reference ==="
    [ -f "${PQ_FAM}" ] || {
        echo "ERROR: G3 needs ${PQ_FAM}; run PHASE1C_STAGES=g1 first" >&2
        exit 1
    }
    "${PYTHON}" phase0/p0a/42_diamond_family_ceiling.py \
        --metadata "${META}" --protein-faa "${FAA}" \
        --atlas-members "${ATLAS}" --family-labels "${FAM}" \
        --retrieval-per-query "${PQ_FAM}" --f7-view F7 --bc3-view BC3_aa \
        --identity hard --threads "${THREADS}" --diamond "${DIAMOND_BIN}" \
        --max-target-seqs 1000 \
        --output phase0/reports/diamond_family_ceiling.md
fi

if has_stage decision; then
    echo "=== decision: state-safe synthesis ==="
    "${PYTHON}" phase0/p0a/41_geometry_residual_decision.py \
        --output phase0/reports/geometry_residual_decision.md
fi

echo "Phase 1C requested stages complete: ${PHASE1C_STAGES:-all}"
