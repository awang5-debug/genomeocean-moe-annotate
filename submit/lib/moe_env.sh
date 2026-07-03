# Shared MoE / NeMo environment for submit/p0a GPU scripts.
# Source after REPO_DIR is set.

_moe_repo="${REPO_DIR:?REPO_DIR must be set}"
_moe_scratch="${PHASE0_SCRATCH:-${SCRATCH:-${_moe_repo}/phase0/.scratch}}"

export MOE_CHECKPOINT="${MOE_CHECKPOINT:-/global/scratch/users/junhohong2028/genomeocean_moe/outputs/lr_match_dropout05/stage1/step-step=49999}"
export MOE_CONFIG="${MOE_CONFIG:-${_moe_repo}/configs/config_100m_moe.yaml}"
export NEMO_SIF="${NEMO_SIF:-${_moe_repo}/nemo_25.09.sif}"
if [ ! -f "${NEMO_SIF}" ] && [ -f "/global/scratch/users/junhohong2028/genomeocean_moe/nemo_25.09.sif" ]; then
    export NEMO_SIF="/global/scratch/users/junhohong2028/genomeocean_moe/nemo_25.09.sif"
fi

export HF_HOME="${_moe_scratch}/.cache/huggingface"
export TRANSFORMERS_CACHE="${HF_HOME}"
export TORCH_HOME="${_moe_scratch}/.cache/torch"
export TMPDIR="${_moe_scratch}/.tmp"
export APPTAINER_TMPDIR="${TMPDIR}"
export APPTAINER_CACHEDIR="${_moe_scratch}/.apptainer_cache"
export APPTAINERENV_HF_HOME="${HF_HOME}"
export APPTAINERENV_TRANSFORMERS_CACHE="${HF_HOME}"
export APPTAINERENV_TORCH_HOME="${TORCH_HOME}"
export APPTAINERENV_TMPDIR="${TMPDIR}"

mkdir -p "${HF_HOME}" "${TORCH_HOME}" "${TMPDIR}" "${APPTAINER_CACHEDIR}"
