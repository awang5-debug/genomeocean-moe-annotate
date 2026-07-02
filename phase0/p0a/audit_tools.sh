#!/bin/bash
# Portable annotation-tool audit for Phase 0.
#
# Usage:
#   bash phase0/p0a/audit_tools.sh                    # human-readable stdout
#   bash phase0/p0a/audit_tools.sh --json > out.json  # JSON to stdout
#
# Answers "which of the tools the Plan calls for are actually usable here?"
# for the current cluster / login node. Safe to run on any Linux box — makes
# no assumptions about environment modules, conda, or containers.
#
# Detection order per tool:
#   1. Already in $PATH.
#   2. Under any of the search dirs in $EXTRA_BIN_DIRS.
#   3. Available via `module load <name>` (uses `module spider`).
#   4. Reported as MISSING otherwise.

set -u

JSON=0
[ "${1:-}" = "--json" ] && JSON=1

# ---------------------------------------------------------------------------
# Tools we need according to schemas/traditional_tool_results.md +
# schemas/identity_clusters.md + schemas/feature_manifest.md.
# ---------------------------------------------------------------------------

TOOLS=(
    mmseqs           # identity clustering, easy-search baseline
    diamond          # protein-vs-protein baseline
    hmmscan          # Pfam/TIGRFAM scanning
    hmmsearch
    hmmpress
    interproscan.sh  # unified signature search (heavy)
    emapper.py       # eggNOG-mapper (COG/KEGG orthology)
    foldseek         # structural search (optional in P0)
    blastp           # NCBI BLAST baseline (optional)
    prodigal         # gene prediction (not needed if we have GFFs)
    esl-sfetch       # HMMER-adjacent utility
)

# Where else besides $PATH to look. Extend via env var:
#   EXTRA_BIN_DIRS="/foo/bin /bar/bin" bash phase0/p0a/audit_tools.sh
DEFAULT_EXTRA_DIRS=(
    "/clusterfs/jgi/groups/gentech/homes/awang5/bin"
    "/clusterfs/jgi/groups/gentech/homes/klabutti/bin"
    "/global/scratch/users/junhohong2028/bin"
    "$HOME/bin"
    "$HOME/.local/bin"
    "$HOME/miniconda3/bin"
    "$HOME/anaconda3/bin"
)
EXTRA_BIN_DIRS="${EXTRA_BIN_DIRS:-${DEFAULT_EXTRA_DIRS[*]}}"

# ---------------------------------------------------------------------------
# Python packages we need (extract-time = stdlib; downstream = these).
# ---------------------------------------------------------------------------

PY_PACKAGES=(numpy pandas scipy sklearn Bio matplotlib h5py pyarrow yaml pyhmmer)
PYTHON="${PYTHON:-python3}"

# ---------------------------------------------------------------------------

detect_binary() {
    local tool="$1"
    local loc ver
    loc=$(command -v "$tool" 2>/dev/null || true)
    if [ -z "$loc" ]; then
        for d in $EXTRA_BIN_DIRS; do
            if [ -x "$d/$tool" ]; then loc="$d/$tool"; break; fi
        done
    fi
    if [ -z "$loc" ]; then
        # Try `module spider` as a last resort
        if command -v module >/dev/null 2>&1; then
            local mod
            mod=$(module -t spider "$tool" 2>&1 | grep -iE "^$tool" | head -1 || true)
            if [ -n "$mod" ]; then
                echo "module:$mod||"
                return
            fi
        fi
        echo "MISSING||"
        return
    fi
    ver=$("$loc" --version 2>&1 | head -1 || true)
    [ -z "$ver" ] && ver=$("$loc" -v 2>&1 | head -1 || true)
    [ -z "$ver" ] && ver=$("$loc" version 2>&1 | head -1 || true)
    echo "found|$loc|$ver"
}

detect_python_pkg() {
    local pkg="$1"
    "$PYTHON" -c "import $pkg; print($pkg.__version__)" 2>/dev/null || true
}

# ---------------------------------------------------------------------------
# Run detection.
# ---------------------------------------------------------------------------

declare -A RESULT
for t in "${TOOLS[@]}"; do
    RESULT[$t]=$(detect_binary "$t")
done

declare -A PY_RESULT
for p in "${PY_PACKAGES[@]}"; do
    PY_RESULT[$p]=$(detect_python_pkg "$p")
done

# ---------------------------------------------------------------------------
# Emit report.
# ---------------------------------------------------------------------------

if [ "$JSON" -eq 1 ]; then
    printf '{\n  "host": "%s",\n' "$(hostname -f 2>/dev/null || hostname)"
    printf '  "date_utc": "%s",\n' "$(date -u +%FT%TZ)"
    printf '  "python": "%s",\n' "$("$PYTHON" -V 2>&1)"
    printf '  "extra_bin_dirs": ["'
    printf '%s' "$EXTRA_BIN_DIRS" | sed 's/ /", "/g'
    printf '"],\n'
    printf '  "tools": {\n'
    first=1
    for t in "${TOOLS[@]}"; do
        IFS='|' read -r status path ver <<< "${RESULT[$t]}"
        [ $first -eq 0 ] && printf ',\n'
        printf '    "%s": {"status": "%s", "path": "%s", "version": "%s"}' \
            "$t" "$status" "$path" "$(printf '%s' "$ver" | sed 's/"/\\"/g')"
        first=0
    done
    printf '\n  },\n'
    printf '  "python_packages": {\n'
    first=1
    for p in "${PY_PACKAGES[@]}"; do
        v="${PY_RESULT[$p]}"
        [ $first -eq 0 ] && printf ',\n'
        if [ -z "$v" ]; then
            printf '    "%s": {"status": "missing"}' "$p"
        else
            printf '    "%s": {"status": "found", "version": "%s"}' "$p" "$v"
        fi
        first=0
    done
    printf '\n  }\n}\n'
else
    echo "=========================================================="
    echo "Phase 0 tool audit"
    echo "Host:     $(hostname -f 2>/dev/null || hostname)"
    echo "Date:     $(date -u +%FT%TZ)"
    echo "Python:   $("$PYTHON" -V 2>&1)"
    echo "=========================================================="
    echo
    echo "-- Binaries -----------------------------------------------"
    for t in "${TOOLS[@]}"; do
        IFS='|' read -r status path ver <<< "${RESULT[$t]}"
        case "$status" in
            found)    printf "  %-16s OK      %s   (%s)\n" "$t" "$path" "$ver" ;;
            module:*) printf "  %-16s MODULE  %s\n" "$t" "${status#module:}" ;;
            *)        printf "  %-16s MISSING\n" "$t" ;;
        esac
    done
    echo
    echo "-- Python packages ($PYTHON) ------------------------------"
    for p in "${PY_PACKAGES[@]}"; do
        v="${PY_RESULT[$p]}"
        if [ -z "$v" ]; then
            printf "  %-16s MISSING\n" "$p"
        else
            printf "  %-16s OK      version=%s\n" "$p" "$v"
        fi
    done
    echo
    echo "-- Search dirs used --------------------------------------"
    for d in $EXTRA_BIN_DIRS; do echo "  $d"; done
fi
