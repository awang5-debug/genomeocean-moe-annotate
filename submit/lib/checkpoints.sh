# Shared SLURM helper: checkpoint resolution.
# Source after $SCRATCH_DIR and $PILOT are set:  source "$REPO_DIR/submit/lib/checkpoints.sh"

# Resolve the latest numeric (non-"last") checkpoint for a training strategy ($1),
# e.g. latest_ckpt dropout05  ->  .../outputs/${PILOT}_dropout05/stage1/step-step=NNNNN
latest_ckpt() {
    ls -d "$SCRATCH_DIR/outputs/${PILOT}_${1}/stage1"/step-step=* 2>/dev/null \
        | grep -v 'last' | sort -t= -k3 -n | tail -1 || true
}
