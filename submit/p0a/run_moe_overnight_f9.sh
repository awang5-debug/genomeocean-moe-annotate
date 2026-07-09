#!/usr/bin/env bash
# Submit the F9 overnight chain on LRC (login node).
#
# Prerequisites:
#   cd /global/scratch/users/awang5/genomeocean-moe-j
#   git pull origin retrieval-based-pipeline-awang
#   bash submit/p0a/check_moe_overnight.sh
#
# Chain:
#   1. GPU array     — F1+F3+F4+F5+F9_* re-extract (20 genomes)
#   2. CPU merge     — align F1–F7 + F9_* + compute F9
#   3. Features bak  — insurance if eval fails
#   4. F9-native     — MoE matrix incl. F9
#   5. F9 hard-id    — F9/F7 vs BC3_aa
#   6. Hybrid sweeps — F9+BC3_aa and F7+BC3_aa
#   7. Post-rigorous — diagnostics, stratified, sign-off
#   8. Gold backup   — with shards
#
# Wall clock: GPU overnight + ~3–8 hr CPU eval (safe overnight/day).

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

mkdir -p phase0/logs phase0/features/routing_shards

ARRAY=$(sbatch --parsable --partition=es0 submit/p0a/run_moe_extract_genome.sh)
echo "1/8 GPU extract array:  ${ARRAY}"

MERGE=$(sbatch --parsable --dependency=afterok:${ARRAY} \
    --export=ALL,REQUIRE_F9=1 \
    submit/p0a/run_moe_merge_features.sh)
echo "2/8 CPU merge+F9:       ${MERGE}"

FEAT_BAK=$(sbatch --parsable --dependency=afterok:${MERGE} \
    --job-name=p0a_f9_feat_bak \
    --account=pc_jgiga \
    --partition=lr7 \
    --qos=lr_normal \
    --cpus-per-task=2 \
    --mem=8G \
    --time=1:00:00 \
    --output=phase0/logs/p0a_f9_feat_bak_%j.out \
    --error=phase0/logs/p0a_f9_feat_bak_%j.err \
    --wrap="cd ${REPO_DIR} && bash submit/p0a/backup_p0a_bundle.sh")
echo "3/8 Features backup:    ${FEAT_BAK}"

EVAL=$(sbatch --parsable --dependency=afterok:${MERGE} submit/p0a/run_moe_eval_f9_native.sh)
echo "4/8 F9-native eval:     ${EVAL}"

HARD=$(sbatch --parsable --dependency=afterok:${EVAL} submit/p0a/run_moe_eval_f9_hard_identity.sh)
echo "5/8 F9 hard-id:         ${HARD}"

HYB=$(sbatch --parsable --dependency=afterok:${HARD} submit/p0a/run_moe_eval_hybrid_sweeps.sh)
echo "6/8 Hybrid sweeps:      ${HYB}"

POST=$(sbatch --parsable --dependency=afterok:${HYB} submit/p0a/run_moe_post_rigorous.sh)
echo "7/8 Post-rigorous:      ${POST}"

BACKUP=$(sbatch --parsable --dependency=afterok:${POST} \
    --job-name=p0a_f9_backup \
    --account=pc_jgiga \
    --partition=lr7 \
    --qos=lr_normal \
    --cpus-per-task=2 \
    --mem=8G \
    --time=2:00:00 \
    --output=phase0/logs/p0a_f9_backup_%j.out \
    --error=phase0/logs/p0a_f9_backup_%j.err \
    --wrap="cd ${REPO_DIR} && bash submit/p0a/backup_p0a_bundle.sh --with-shards")
echo "8/8 Gold backup:        ${BACKUP}  (with shards)"

cat > phase0/logs/moe_overnight_f9_jobs.txt <<EOF
submitted_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)
array_extract=${ARRAY}
merge=${MERGE}
features_backup=${FEAT_BAK}
eval_f9_native=${EVAL}
eval_f9_hard=${HARD}
hybrid=${HYB}
post_rigorous=${POST}
backup=${BACKUP}
EOF

echo ""
echo "F9 overnight chain submitted → phase0/logs/moe_overnight_f9_jobs.txt"
echo "Morning:"
echo "  ls -lh phase0/features/F9*.npy"
echo "  cat phase0/reports/phase0_milestone_signoff.md"
echo "  sacct -j ${BACKUP} --format=JobID,State,ExitCode,Elapsed"
