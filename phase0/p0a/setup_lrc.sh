#!/usr/bin/env bash
# One-time LRC setup for Phase 0 P0-A CPU pipeline.
#
# Run on an LRC login node (NOT n0003 compute unless modules work there):
#   bash phase0/p0a/setup_lrc.sh
#
# Installs into ~/.local/bin and ~/.local/lib (no root needed):
#   - mmseqs2 static binary (if not already in PATH)
#   - numpy for the system/module python (vectors step only)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=env.sh
source "${SCRIPT_DIR}/env.sh"

mkdir -p "${HOME}/bin" "${HOME}/.local/bin"

echo "=== Python ==="
echo "PYTHON=${PYTHON:-unset}"
"${PYTHON:-python3}" --version

echo ""
echo "=== Installing numpy (user) ==="
"${PYTHON:-python3}" -m pip install --user --upgrade pip numpy 2>/dev/null || \
    "${PYTHON:-python3}" -m ensurepip --user 2>/dev/null && \
    "${PYTHON:-python3}" -m pip install --user numpy

echo ""
echo "=== MMseqs2 ==="
if command -v mmseqs >/dev/null 2>&1; then
    echo "mmseqs already in PATH: $(command -v mmseqs)"
    mmseqs version | head -1
else
    ARCH="$(uname -m)"
    TMP="${PHASE0_SCRATCH}/mmseqs_install_$$"
    mkdir -p "${TMP}"
    cd "${TMP}"
    if [ "${ARCH}" = "x86_64" ]; then
        URL="https://mmseqs.com/latest/mmseqs-linux-avx2.tar.gz"
    else
        echo "ERROR: unsupported arch ${ARCH}; install mmseqs manually" >&2
        exit 1
    fi
    echo "Downloading ${URL} ..."
    curl -fsSL "${URL}" -o mmseqs.tar.gz
    tar xzf mmseqs.tar.gz
    MMSEQ_BIN="$(find . -name mmseqs -type f | head -1)"
    install -m 755 "${MMSEQ_BIN}" "${HOME}/bin/mmseqs"
    rm -rf "${TMP}"
    export PATH="${HOME}/bin:${PATH}"
    echo "Installed: ${HOME}/bin/mmseqs"
    mmseqs version | head -1
fi

echo ""
echo "=== Audit ==="
bash "${REPO_DIR}/phase0/p0a/audit_tools.sh"

echo ""
echo "Done. Add to ~/.bashrc if needed:"
echo "  export PATH=\"\${HOME}/bin:\${HOME}/.local/bin:\${PATH}\""
