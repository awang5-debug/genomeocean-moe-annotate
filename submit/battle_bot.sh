#!/bin/bash
#SBATCH --job-name=battle_bot
#SBATCH --account=pc_jgiga
#SBATCH --partition=es1
#SBATCH --qos=es_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --gres=gpu:A40:1
#SBATCH --mem=200G
#SBATCH --time=48:00:00
#SBATCH --output=experiments/logs/%x_%j.out
#SBATCH --error=experiments/logs/%x_%j.err

# Usage:
#   sbatch submit/battle_bot.sh <proposer_label> <solver_label> [extra gfmarena args...]
#
# Model labels:
#   dense_active  — Dense 200M (NeMo checkpoint, genomeocean_moe type)
#   dropout05     — MoE upcycled dropout (NeMo checkpoint)
#   scratch       — MoE from scratch (NeMo checkpoint)
#   genomeocean   — GenomeOcean-100M (HuggingFace, genomeocean type)
#
# Examples:
#   sbatch submit/battle_bot.sh genomeocean genomeocean
#   sbatch submit/battle_bot.sh genomeocean dense_active
#   sbatch submit/battle_bot.sh dropout05 genomeocean --num-proposals 10 --top-orfs 5

PROPOSER_LABEL=${1:-genomeocean}
SOLVER_LABEL=${2:-genomeocean}
shift 2 2>/dev/null || true
EXTRA_ARGS="$@"

REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
GFMARENA_DIR="/global/scratch/users/junhohong2028/gFMaReNa"
SCRATCH_DIR="/global/scratch/users/junhohong2028/genomeocean_moe"
MOE_CONFIG="$REPO_DIR/configs/config_100m_moe.yaml"
DENSE_CONFIG="$REPO_DIR/configs/config_100m_dense_active.yaml"

echo "========================================="
echo "Battle-Bot Evaluation"
echo "Proposer: $PROPOSER_LABEL"
echo "Solver:   $SOLVER_LABEL"
echo "Extra:    $EXTRA_ARGS"
echo "========================================="
echo "Job started: $(date)"

export HF_HOME="$SCRATCH_DIR/.cache/huggingface"
export TRANSFORMERS_CACHE="$HF_HOME"
export TORCH_HOME="$SCRATCH_DIR/.cache/torch"
export TMPDIR="$SCRATCH_DIR/.tmp"
export APPTAINER_TMPDIR="$TMPDIR"
export APPTAINER_CACHEDIR="$SCRATCH_DIR/.apptainer_cache"
export APPTAINERENV_HF_HOME="$HF_HOME"
export APPTAINERENV_TRANSFORMERS_CACHE="$HF_HOME"
export APPTAINERENV_TORCH_HOME="$TORCH_HOME"
export APPTAINERENV_TMPDIR="$TMPDIR"

mkdir -p "$HF_HOME" "$TORCH_HOME" "$TMPDIR" "$APPTAINER_CACHEDIR" experiments/logs

cd "$REPO_DIR"
CONTAINER_IMAGE="$REPO_DIR/nemo_25.09.sif"

# Pilot selection: PILOT=pilot2 sbatch submit/battle_bot.sh ...
PILOT=${PILOT:-pilot1}

# Find latest checkpoint for a given pilot/strategy
latest_ckpt() {
    ls -d "$SCRATCH_DIR/outputs/${PILOT}_${1}/stage1"/step-step=* 2>/dev/null \
        | grep -v 'last' | sort -t= -k3 -n | tail -1
}

echo "Using PILOT=$PILOT"

# -------------------------------------------------------------------
# Resolve model label to CLI arguments
# -------------------------------------------------------------------
resolve_model_args() {
    local prefix=$1
    local label=$2

    case "$label" in
        dense_active)
            local ckpt=$(latest_ckpt dense_active)
            echo "--${prefix} dense_200m \
                  --${prefix}-type genomeocean_moe \
                  --${prefix}-checkpoint $ckpt \
                  --${prefix}-config $DENSE_CONFIG"
            ;;
        dropout05)
            local ckpt=$(latest_ckpt dropout05)
            echo "--${prefix} moe_upcycled_dropout \
                  --${prefix}-type genomeocean_moe \
                  --${prefix}-checkpoint $ckpt \
                  --${prefix}-config $MOE_CONFIG"
            ;;
        scratch)
            local ckpt=$(latest_ckpt scratch)
            echo "--${prefix} moe_scratch \
                  --${prefix}-type genomeocean_moe \
                  --${prefix}-checkpoint $ckpt \
                  --${prefix}-config $MOE_CONFIG"
            ;;
        genomeocean)
            echo "--${prefix} DOEJGI/GenomeOcean-100M \
                  --${prefix}-type genomeocean"
            ;;
        genomeocean4b)
            echo "--${prefix} DOEJGI/GenomeOcean-4B \
                  --${prefix}-type genomeocean"
            ;;
        *)
            echo "ERROR: Unknown model label: $label" >&2
            exit 1
            ;;
    esac
}

PROPOSER_ARGS=$(resolve_model_args "proposer" "$PROPOSER_LABEL")
SOLVER_ARGS=$(resolve_model_args "solver" "$SOLVER_LABEL")
OUTPUT_DIR="experiments/gfmarena/${PILOT}/battle_bot/${PROPOSER_LABEL}_vs_${SOLVER_LABEL}"
mkdir -p "$OUTPUT_DIR"

srun apptainer exec --nv \
    --bind /global/scratch/users/junhohong2028 \
    --bind /global/scratch/users/zhongwang \
    "$CONTAINER_IMAGE" \
    bash -c '
set -euo pipefail

# ---------------------------------------------------------------
# Runtime dependency install (cached across jobs)
# ---------------------------------------------------------------
export PATH="$HOME/.local/bin:$PATH"
export PYTHONPATH="${HOME}/.local/lib/python3.12/site-packages:${PYTHONPATH:-}"

# Remove conflicting packages from ~/.local if present (genomeocean pip
# install may have pulled in newer versions that clash with the container)
for pkg in transformers huggingface_hub tokenizers; do
    if [ -d "$HOME/.local/lib/python3.12/site-packages/$pkg" ]; then
        echo "Removing conflicting $pkg from ~/.local ..."
        pip uninstall -y "$pkg" 2>/dev/null || rm -rf "$HOME/.local/lib/python3.12/site-packages/${pkg}"*
    fi
done

# Install Python deps (no-deps to avoid pulling in conflicting transformers)
pip install --user --quiet --no-deps pyrodigal 2>/dev/null || echo "WARN: pyrodigal install failed"

# Build cd-hit if not cached
if [ ! -f "$HOME/.local/bin/cd-hit" ]; then
    echo "Building cd-hit..."
    git clone --depth 1 https://github.com/weizhongli/cdhit.git /tmp/cdhit
    make -C /tmp/cdhit -j$(nproc)
    mkdir -p "$HOME/.local/bin"
    cp /tmp/cdhit/cd-hit "$HOME/.local/bin/"
    rm -rf /tmp/cdhit
    echo "cd-hit installed to $HOME/.local/bin/cd-hit"
fi

# Download foldmason pre-built binary if not cached
if [ ! -f "$HOME/.local/bin/foldmason" ]; then
    echo "Downloading foldmason pre-built binary..."
    mkdir -p "$HOME/.local/bin"
    wget -q https://mmseqs.com/foldmason/foldmason-linux-avx2.tar.gz -O /tmp/foldmason.tar.gz
    tar -xzf /tmp/foldmason.tar.gz -C /tmp/
    cp /tmp/foldmason/bin/foldmason "$HOME/.local/bin/"
    rm -rf /tmp/foldmason /tmp/foldmason.tar.gz
    echo "foldmason installed to $HOME/.local/bin/foldmason"
fi

echo "Runtime deps ready."
echo "cd-hit: $(command -v cd-hit 2>/dev/null || echo NOT_FOUND)"
echo "foldmason: $(command -v foldmason 2>/dev/null || echo NOT_FOUND)"

# ---------------------------------------------------------------
# Install gFMaReNa and run battle-bot
# ---------------------------------------------------------------
LOCK_FILE="$HOME/.local/.gfmarena_install.lock"
(
    flock -w 120 9 || { echo "WARN: could not acquire install lock, proceeding anyway"; }
    cd '"$GFMARENA_DIR"' && pip install -e . --quiet --no-build-isolation 2>/dev/null || pip install -e . --quiet
) 9>"$LOCK_FILE"

python -m gfmarena.cli battle-bot \
    '"$PROPOSER_ARGS"' \
    '"$SOLVER_ARGS"' \
    --output-dir '"$REPO_DIR/$OUTPUT_DIR"' \
    --num-proposals 500 \
    --proposal-max-len 2000 \
    --proposal-min-len 2000 \
    --top-orfs 200 \
    --num-candidates 50 \
    --foldmason-path "$HOME/.local/bin/foldmason" \
    '"$EXTRA_ARGS"'
'

echo "Job finished: $(date)"
