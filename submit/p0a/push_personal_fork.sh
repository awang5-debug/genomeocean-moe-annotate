#!/usr/bin/env bash
# Push internship branch to personal durable repo (org forking is disabled).
# First create an EMPTY repo at: https://github.com/new
#   owner awang5-debug / name genomeocean-moe-annotate / no README
# Auth: GitHub PAT with repo scope (HTTPS).
set -euo pipefail
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "${REPO_DIR}"
BRANCH=retrieval-based-pipeline-awang
MINE_URL=https://github.com/awang5-debug/genomeocean-moe-annotate.git

git checkout "${BRANCH}"
git remote remove mine 2>/dev/null || true
git remote add mine "${MINE_URL}"
git remote -v
echo "Pushing ${BRANCH} -> mine (personal repo, not an org fork) ..."
git push -u mine "${BRANCH}"
echo "OK: https://github.com/awang5-debug/genomeocean-moe-annotate/tree/${BRANCH}"
echo "Next: set default branch to ${BRANCH}; add LeAnn as collaborator."
