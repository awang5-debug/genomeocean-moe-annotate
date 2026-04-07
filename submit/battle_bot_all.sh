#!/bin/bash
# Submit all battle-bot evaluation jobs (Phase 1: 7 jobs anchored on GenomeOcean-100M).
#
# Usage:
#   bash submit/battle_bot_all.sh             # submit all 7 jobs
#   bash submit/battle_bot_all.sh --dry-run   # print sbatch commands without submitting
#   bash submit/battle_bot_all.sh --phase2    # submit all 16 cross-pairs
#   bash submit/battle_bot_all.sh --pilot     # submit one minimal test job

set -euo pipefail

DRY_RUN=false
PHASE2=false
PILOT=false
for arg in "$@"; do
    case "$arg" in
        --dry-run) DRY_RUN=true ;;
        --phase2)  PHASE2=true ;;
        --pilot)   PILOT=true ;;
    esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SUBMIT_SCRIPT="$SCRIPT_DIR/battle_bot.sh"

if $PILOT; then
    echo "Submitting pilot test (minimal params)..."
    echo "================================================"
    job_name="bb_pilot_go_go"
    if $DRY_RUN; then
        echo "[DRY RUN] sbatch --job-name=$job_name $SUBMIT_SCRIPT genomeocean genomeocean --num-proposals 10 --proposal-max-len 1000 --proposal-min-len 1000 --top-orfs 5 --num-candidates 5"
    else
        sbatch --job-name="$job_name" "$SUBMIT_SCRIPT" genomeocean genomeocean \
            --num-proposals 10 --proposal-max-len 1000 --proposal-min-len 1000 --top-orfs 5 --num-candidates 5
    fi
    echo "================================================"
    echo "Submitted 1 pilot job."
    exit 0
fi

# Phase 1: 7 pairs anchored on GenomeOcean-100M
PAIRS=(
    "genomeocean genomeocean"
    "genomeocean dense_active"
    "genomeocean dropout05"
    "genomeocean scratch"
    "dense_active genomeocean"
    "dropout05 genomeocean"
    "scratch genomeocean"
)

if $PHASE2; then
    # Phase 2: add remaining 9 cross-pairs (4x4 = 16 total minus 7 in Phase 1)
    PAIRS+=(
        "dense_active dense_active"
        "dense_active dropout05"
        "dense_active scratch"
        "dropout05 dense_active"
        "dropout05 dropout05"
        "dropout05 scratch"
        "scratch dense_active"
        "scratch dropout05"
        "scratch scratch"
    )
fi

echo "Submitting battle-bot evaluation jobs..."
echo "================================================"

count=0
for pair in "${PAIRS[@]}"; do
    read -r proposer solver <<< "$pair"
    job_name="bb_${proposer}_${solver}"
    if $DRY_RUN; then
        echo "[DRY RUN] sbatch --job-name=$job_name $SUBMIT_SCRIPT $proposer $solver"
    else
        sbatch --job-name="$job_name" "$SUBMIT_SCRIPT" "$proposer" "$solver"
    fi
    count=$((count + 1))
done

echo "================================================"
echo "Submitted $count jobs."
