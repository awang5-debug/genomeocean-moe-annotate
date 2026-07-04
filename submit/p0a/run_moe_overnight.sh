#!/bin/bash
# Submit the full MoE-native overnight chain on LRC (run from login node).
#
#   cd /global/scratch/users/awang5/genomeocean-moe-j
#   git pull origin retrieval-based-pipeline-awang
#   bash submit/p0a/run_moe_overnight.sh
#
# Chain (with SLURM dependencies):
#   1. GPU array  — re-extract F1+F3+F4+F5 (20 genomes, es0)
#   2. CPU merge  — F1–F7.npy + feature_manifest
#   3. CPU eval   — MoE-native retrieval sweep + summary report
#   4. CPU annot  — kNN annotator (F7, fallback F2)
#   5. CPU backup — gold tarball incl. routing_merged (+ optional shards)
#
# Expected wall clock: ~3–5 hr if es0 feeds GPUs; safe overnight.

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"

echo "Repo: ${REPO_DIR}"
echo "Time: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo ""

# --- quick prereqs ---
for f in phase0/cds/cds_metadata.tsv phase0/genomes/fasta/*.fna; do
    [ -e "${f}" ] || { echo "ERROR: missing ${f}" >&2; exit 1; }
done
source "${REPO_DIR}/phase0/p0a/env.sh"
source "${REPO_DIR}/submit/lib/moe_env.sh"
[ -f "${NEMO_SIF}" ] || { echo "ERROR: container missing: ${NEMO_SIF}" >&2; exit 1; }
[ -d "${MOE_CHECKPOINT}" ] || { echo "ERROR: checkpoint missing: ${MOE_CHECKPOINT}" >&2; exit 1; }

mkdir -p phase0/logs phase0/features/routing_shards

ARRAY=$(sbatch --parsable --partition=es0 submit/p0a/run_moe_extract_genome.sh)
echo "1/5 GPU extract array:  ${ARRAY}"

MERGE=$(sbatch --parsable --dependency=afterok:${ARRAY} submit/p0a/run_moe_merge_features.sh)
echo "2/5 CPU merge:          ${MERGE}"

EVAL=$(sbatch --parsable --dependency=afterok:${MERGE} submit/p0a/run_moe_eval_native.sh)
echo "3/5 MoE eval:           ${EVAL}"

ANN=$(sbatch --parsable --dependency=afterok:${EVAL} submit/p0a/run_annotate_moe.sh)
echo "4/5 MoE annotator:      ${ANN}"

BACKUP=$(sbatch --parsable --dependency=afterok:${ANN} \
    --job-name=p0a_moe_backup \
    --account=pc_jgiga \
    --partition=lr7 \
    --qos=lr_normal \
    --cpus-per-task=2 \
    --mem=8G \
    --time=1:00:00 \
    --output=phase0/logs/p0a_moe_backup_%j.out \
    --error=phase0/logs/p0a_moe_backup_%j.err \
    --wrap="cd ${REPO_DIR} && bash submit/p0a/backup_p0a_bundle.sh --with-shards")
echo "5/5 Gold backup:        ${BACKUP}"

cat > phase0/logs/moe_overnight_jobs.txt <<EOF
submitted_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)
array_extract=${ARRAY}
merge=${MERGE}
eval=${EVAL}
annotate=${ANN}
backup=${BACKUP}
EOF

echo ""
echo "All jobs submitted. Job IDs saved to phase0/logs/moe_overnight_jobs.txt"
echo ""
echo "Morning check:"
echo "  squeue -u \$USER"
echo "  sacct -j ${BACKUP} --format=JobID,State,ExitCode,Elapsed"
echo "  cat phase0/reports/moe_native_summary.md"
echo "  cat phase0/features/feature_manifest.json"
echo "  ls -lh phase0/archive/p0a_gold_*.tar.gz | tail -1"
