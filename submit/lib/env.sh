# Shared SLURM helper: container environment block.
# Source after $SCRATCH_DIR is set:  source "$REPO_DIR/submit/lib/env.sh"
# Defines $ENV_SETUP — a string of exports run INSIDE the container before python.

ENV_SETUP=$(cat <<'ENVEOF'
export HF_HOME="SCRATCH_DIR/.cache/huggingface"
export TRANSFORMERS_CACHE="$HF_HOME"
export TORCH_HOME="SCRATCH_DIR/.cache/torch"
export TMPDIR="SCRATCH_DIR/.tmp"
export APPTAINER_TMPDIR="$TMPDIR"
export APPTAINER_CACHEDIR="SCRATCH_DIR/.apptainer_cache"
export APPTAINERENV_HF_HOME="$HF_HOME"
export APPTAINERENV_TRANSFORMERS_CACHE="$HF_HOME"
export APPTAINERENV_TORCH_HOME="$TORCH_HOME"
export APPTAINERENV_TMPDIR="$TMPDIR"
mkdir -p "$HF_HOME" "$TORCH_HOME" "$TMPDIR" "$APPTAINER_CACHEDIR"
ENVEOF
)
# Replace SCRATCH_DIR placeholder with the caller's $SCRATCH_DIR
ENV_SETUP="${ENV_SETUP//SCRATCH_DIR/$SCRATCH_DIR}"
