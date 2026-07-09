#!/bin/bash
# Submit the full MoE-native overnight chain on LRC (run from login node).
#
#   cd /global/scratch/users/awang5/genomeocean-moe-j
#   git pull origin retrieval-based-pipeline-awang
#   bash submit/p0a/check_moe_overnight.sh    # preflight (required)
#   bash submit/p0a/run_moe_overnight.sh
#
# Chain (sequential downstream — avoids atlas/metrics races):
#   1. GPU array     — F1+F3+F4+F5 re-extract (20 genomes, es0, 3hr/genome)
#   2. CPU merge     — F1–F7 + verify (fail if F3–F7 missing)
#   2b. Features backup — tarball of F1–F7 (no shards; insurance if eval fails)
#   3. MoE eval      — all MoE views @ medium/hard/very_hard (~4–8 hr)
#   4. Hard-id eval  — F7/F2 vs BC3_aa @ hard/very_hard (~1–2 hr)
#   5. Post-rigorous — diagnostics, stratified tables, sign-off (~30 min)
#   6. Annotator     — MoE kNN (F7)
#   7. Gold backup   — tarball + routing shards
#
# Expected wall clock: ~8–12 hr (safe overnight).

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

echo ">>> preflight"
bash "${REPO_DIR}/submit/p0a/check_moe_overnight.sh"

source "${REPO_DIR}/phase0/p0a/env.sh"
source "${REPO_DIR}/submit/lib/moe_env.sh"

mkdir -p phase0/logs phase0/features/routing_shards

ARRAY=$(sbatch --parsable --partition=es0 submit/p0a/run_moe_extract_genome.sh)
echo "1/8 GPU extract array:  ${ARRAY}"

MERGE=$(sbatch --parsable --dependency=afterok:${ARRAY} submit/p0a/run_moe_merge_features.sh)
echo "2/8 CPU merge+verify:   ${MERGE}"

FEAT_BAK=$(sbatch --parsable --dependency=afterok:${MERGE} \
    --job-name=p0a_moe_feat_bak \
    --account=pc_jgiga \
    --partition=lr7 \
    --qos=lr_normal \
    --cpus-per-task=2 \
    --mem=8G \
    --time=1:00:00 \
    --output=phase0/logs/p0a_moe_feat_bak_%j.out \
    --error=phase0/logs/p0a_moe_feat_bak_%j.err \
    --wrap="cd ${REPO_DIR} && bash submit/p0a/backup_p0a_bundle.sh")
echo "3/8 Features backup:    ${FEAT_BAK}  (after merge, no shards)"

EVAL=$(sbatch --parsable --dependency=afterok:${MERGE} submit/p0a/run_moe_eval_native.sh)
echo "4/8 MoE-native eval:    ${EVAL}  (~4-8hr, serialized)"

HARD=$(sbatch --parsable --dependency=afterok:${EVAL} submit/p0a/run_moe_eval_hard_identity.sh)
echo "5/8 Hard-id MoE vs BC3: ${HARD}  (after eval)"

POST=$(sbatch --parsable --dependency=afterok:${HARD} submit/p0a/run_moe_post_rigorous.sh)
echo "6/8 Post-rigorous reports: ${POST}  (after hard eval)"

ANN=$(sbatch --parsable --dependency=afterok:${HARD} submit/p0a/run_annotate_moe.sh)
echo "7/8 MoE annotator:      ${ANN}  (after hard eval)"

BACKUP=$(sbatch --parsable --dependency=afterok:${POST}:${ANN} \
    --job-name=p0a_moe_backup \
    --account=pc_jgiga \
    --partition=lr7 \
    --qos=lr_normal \
    --cpus-per-task=2 \
    --mem=8G \
    --time=2:00:00 \
    --output=phase0/logs/p0a_moe_backup_%j.out \
    --error=phase0/logs/p0a_moe_backup_%j.err \
    --wrap="cd ${REPO_DIR} && bash submit/p0a/backup_p0a_bundle.sh --with-shards")
echo "8/8 Gold backup:        ${BACKUP}  (with shards)"

cat > phase0/logs/moe_overnight_jobs.txt <<EOF
submitted_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)
array_extract=${ARRAY}
merge=${MERGE}
features_backup=${FEAT_BAK}
eval_native=${EVAL}
eval_hard=${HARD}
post_rigorous=${POST}
annotate=${ANN}
backup=${BACKUP}
EOF

echo ""
echo "All jobs submitted → phase0/logs/moe_overnight_jobs.txt"
echo ""
echo "Morning check:"
echo "  sacct -j ${BACKUP} --format=JobID,State,ExitCode,Elapsed"
echo "  sacct -j ${ARRAY} --format=JobID,State,ExitCode | grep -v COMPLETED"
echo "  cat phase0/features/feature_verify_report.md"
echo "  cat phase0/reports/moe_native_summary.md"
echo "  cat phase0/reports/f1f7_rigorous_summary.md"
echo "  cat phase0/reports/phase0_milestone_signoff.md"
echo "  ls -lh phase0/archive/p0a_gold_*.tar.gz | tail -2"
