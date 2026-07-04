# Phase 0 P0-A environment — source from LRC login or compute nodes.
#
# Usage:
#   source phase0/p0a/env.sh
#   bash phase0/p0a/run_p0a.sh --steps extract,identity,splits
#
# Override any variable before sourcing if your layout differs:
#   export REPO_DIR=/global/scratch/users/awang5/genomeocean-moe-j
#   source phase0/p0a/env.sh

# Repo root: directory containing phase0/ and submit/
# Prefer REPO_DIR if already exported (e.g. by submit/p0a/run_pipeline.sh).
if [ -z "${REPO_DIR:-}" ]; then
    if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
        REPO_DIR="${SLURM_SUBMIT_DIR}"
    else
        _env_dir="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
        REPO_DIR="$(cd "${_env_dir}/../.." && pwd)"
    fi
fi
export REPO_DIR

# Scratch for temp files (LRC: use /global/scratch; Dori: falls back to repo)
export PHASE0_SCRATCH="${PHASE0_SCRATCH:-${SCRATCH:-${TMPDIR:-${REPO_DIR}/phase0/.scratch}}}"
mkdir -p "${PHASE0_SCRATCH}"

# Python: LRC module names differ from Dori — try several patterns.
if [ -z "${PYTHON:-}" ]; then
    if command -v module >/dev/null 2>&1; then
        for _mod in \
            python/3.11 python/3.10 python3 python \
            python/3.11.0-2iadih5 python/3.10.8-iy74ieb; do
            module load "${_mod}" 2>/dev/null && break
        done
    fi
    for _py in python3.11 python3.10 python3.9 python3; do
        if command -v "$_py" >/dev/null 2>&1; then
            PYTHON="$(command -v "$_py")"
            break
        fi
    done
    export PYTHON
fi
if [ -z "${PYTHON:-}" ]; then
    echo "ERROR: no Python interpreter found — load a module or set PYTHON=" >&2
    return 1 2>/dev/null || exit 1
fi

# MMseqs2 / DIAMOND: extend PATH with common personal install locations.
export PATH="${HOME}/bin:${HOME}/.local/bin:${REPO_DIR}/../bin:${PATH}"

# Standard Phase 0 directory layout (all under REPO_DIR)
export PHASE0="${REPO_DIR}/phase0"
export PHASE0_DATA="${PHASE0}/data"
export PHASE0_GENOMES="${PHASE0}/genomes"
export PHASE0_CDS="${PHASE0}/cds"
export PHASE0_IDENTITY="${PHASE0}/identity"
export PHASE0_SPLITS="${PHASE0}/splits"
export PHASE0_LOGS="${PHASE0}/logs"

mkdir -p "${PHASE0_CDS}" "${PHASE0_IDENTITY}" "${PHASE0_SPLITS}" "${PHASE0_LOGS}" "${PHASE0_SCRATCH}"

# Thread count for CPU steps (override with PHASE0_THREADS=N)
export PHASE0_THREADS="${PHASE0_THREADS:-${SLURM_CPUS_PER_TASK:-8}}"

# Phase label for split sizing
export PHASE0_PHASE="${PHASE0_PHASE:-P0-A}"
export PHASE0_SEED="${PHASE0_SEED:-0}"

unset _env_dir _py 2>/dev/null || true
