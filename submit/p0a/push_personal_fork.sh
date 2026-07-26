#!/usr/bin/env bash
# Add/push personal fork remote for LeAnn handoff.
# Requires: fork already created at github.com/awang5-debug/genomeocean-moe-j
# Auth: GitHub PAT with repo scope (HTTPS) or working SSH key.
set -euo pipefail
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "${REPO_DIR}"
BRANCH=retrieval-based-pipeline-awang
MINE_URL=https://github.com/awang5-debug/genomeocean-moe-j.git

git checkout "${BRANCH}"
git remote remove mine 2>/dev/null || true
git remote add mine "${MINE_URL}"
git remote -v
echo "Pushing ${BRANCH} -> mine ..."
git push -u mine "${BRANCH}"
echo "OK: https://github.com/awang5-debug/genomeocean-moe-j/tree/${BRANCH}"
