#!/bin/bash
#SBATCH --job-name=p0a_geom1c
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --time=12:00:00
#SBATCH --output=phase0/logs/p0a_geometry_residual_phase1c_%j.out
#SBATCH --error=phase0/logs/p0a_geometry_residual_phase1c_%j.err

# Phase 1C: G1 geometry, G2 residual probe, RQ-D diagnostic, G3 DIAMOND reference.
# Rerun selected stages with, for example:
#   PHASE1C_STAGES=views,g1 sbatch submit/p0a/run_geometry_residual_phase1c.sh
#   PHASE1C_STAGES=g2-smoke sbatch submit/p0a/run_geometry_residual_phase1c.sh
#   PHASE1C_STAGES=g2 sbatch submit/p0a/run_geometry_residual_phase1c.sh
# Stages: views,g1,g2-smoke,g2,diagnostic,g3,decision.
# Safe default: views,g1. Run the remaining stages explicitly after inspection.

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
source "${REPO_DIR}/phase0/p0a/env.sh"

REQUESTED_STAGES="${PHASE1C_STAGES:-views,g1}"
STAGES=",${REQUESTED_STAGES},"
has_stage() { [[ "${STAGES}" == *",$1,"* ]]; }
IFS=',' read -r -a _stage_list <<< "${REQUESTED_STAGES}"
for _stage in "${_stage_list[@]}"; do
    case "${_stage}" in
        views|g1|g2-smoke|g2|diagnostic|g3|decision) ;;
        *) echo "ERROR: unknown/empty PHASE1C stage '${_stage}'" >&2; exit 1 ;;
    esac
done

ATLAS="${REPO_DIR}/phase0/atlas/atlas_A1_leave_genus_members.tsv"
FAM="${REPO_DIR}/phase0/labels/family_labels_hmmer.tsv"
FAA="${REPO_DIR}/phase0/cds/protein_sequences.faa"
FEAT="${REPO_DIR}/phase0/features"
META="${REPO_DIR}/phase0/cds/cds_metadata.tsv"
VEC="${REPO_DIR}/phase0/cds/cds_vectors.npz"
DIAMOND_BIN="${DIAMOND_BIN:-${HOME}/bin/diamond}"
THREADS="${SLURM_CPUS_PER_TASK:-8}"
G2_MAX_PROJECTED_HOURS="${G2_MAX_PROJECTED_HOURS:-10}"
export OMP_NUM_THREADS="${THREADS}"
export MKL_NUM_THREADS="${THREADS}"
export OPENBLAS_NUM_THREADS="${THREADS}"
PQ_BROAD="${REPO_DIR}/phase0/retrieval/geometry_g1_broad_per_query.tsv"
PQ_FAM="${REPO_DIR}/phase0/retrieval/geometry_g1_family_per_query.tsv"
PCA_RANKS="$("${PYTHON}" -c \
    "import sys; sys.path.insert(0, 'phase0'); from lib.phase1c_geometry_config import F7_PCA_RANKS; print(','.join(map(str, F7_PCA_RANKS)))")"
VIEWS="$("${PYTHON}" -c \
    "import sys; sys.path.insert(0, 'phase0'); from lib.phase1c_geometry_config import retrieval_view_ids; print(','.join(retrieval_view_ids()))")"
DERIVED_VIEWS="$("${PYTHON}" -c \
    "import sys; sys.path.insert(0, 'phase0'); from lib.phase1c_geometry_config import derived_view_specs; print(' '.join(derived_view_specs()))")"
MAX_PCA_VIEW="$("${PYTHON}" -c \
    "import sys; sys.path.insert(0, 'phase0'); from lib.phase1c_geometry_config import F7_PCA_RANKS; print(f'F7_pca{max(F7_PCA_RANKS)}')")"

mkdir -p phase0/logs phase0/retrieval phase0/reports

echo "=== preflight ==="
if [ -n "$(git status --porcelain --untracked-files=all -- \
        phase0/lib phase0/p0a submit/p0a)" ]; then
    echo "ERROR: Phase 1C code has uncommitted changes; commit/pull before running" >&2
    exit 1
fi
require_file() {
    [ -f "$1" ] || { echo "ERROR: missing $1" >&2; exit 1; }
}
NEED_DATA=0
for _stage in views g1 g2-smoke g2 diagnostic g3; do
    if has_stage "${_stage}"; then
        NEED_DATA=1
    fi
done
if [ "${NEED_DATA}" -eq 1 ]; then
    require_file "${META}"
fi
if has_stage views || has_stage g1 || has_stage g2 || \
        has_stage g2-smoke || has_stage diagnostic; then
    require_file "${FEAT}/F2.npy"
fi
if has_stage views || has_stage g2 || has_stage g2-smoke || has_stage diagnostic; then
    require_file "${FEAT}/F5.npy"
fi
if has_stage views || has_stage g1; then
    require_file "${FEAT}/F7.npy"
fi
if has_stage g1 || has_stage g2 || has_stage g2-smoke || has_stage diagnostic; then
    require_file "${VEC}"
fi
if has_stage g1 || has_stage g3; then
    require_file "${ATLAS}"
fi
if has_stage g1 || has_stage diagnostic || has_stage g3; then
    require_file "${FAM}"
fi
if has_stage g3; then
    require_file "${FAA}"
fi
if [ "${NEED_DATA}" -eq 1 ]; then
"${PYTHON}" - "${META}" "${FEAT}" "${VEC}" "${ATLAS}" "${FAM}" \
    "${STAGES}" "${REPO_DIR}" <<'PY'
import collections, csv, json, sys
from pathlib import Path
import numpy as np
meta, feat, vec, atlas, family_path = map(Path, sys.argv[1:6])
stages = sys.argv[6]
sys.path.insert(0, str(Path(sys.argv[7]) / "phase0"))
from lib.broad_rules import NON_EVAL_LABELS
has = lambda stage: f",{stage}," in stages
rows = list(csv.DictReader(open(meta), delimiter="\t"))
n = len(rows)
required = {
    "cds_id", "genome_id", "eligible", "split_random", "split_leave_genus",
    "broad_label", "genus", "cluster_70", "cluster_50",
}
missing = required - set(rows[0])
assert not missing, f"metadata missing columns: {sorted(missing)}"
ids = [r["cds_id"] for r in rows]
duplicates = len(ids) - len(set(ids))
assert duplicates == 0, f"duplicate CDS IDs: {duplicates}"
feature_specs = []
if any(has(x) for x in ("views", "g1", "g2", "g2-smoke", "diagnostic")):
    feature_specs.append(("F2", 96))
if any(has(x) for x in ("views", "g2", "g2-smoke", "diagnostic")):
    feature_specs.append(("F5", 716))
if any(has(x) for x in ("views", "g1")):
    feature_specs.append(("F7", 812))
for name, dim in feature_specs:
    a = np.load(feat / f"{name}.npy", mmap_mode="r")
    assert a.shape == (n, dim), (name, a.shape, (n, dim))
    n_finite = int(np.isfinite(a).all(axis=1).sum())
    assert n_finite >= int(0.9 * n), f"{name} finite rows too low: {n_finite}/{n}"
if any(has(x) for x in ("g1", "g2", "g2-smoke", "diagnostic")):
    b = np.load(vec, mmap_mode="r")["aa_composition"]
    assert b.shape == (n, 20), ("BC3_aa", b.shape, (n, 20))
genomes = {r["genome_id"] for r in rows if r.get("eligible") == "True"}
assert len(genomes) == 20, f"locked panel expected 20 eligible genomes, got {len(genomes)}"
by_id = {r["cds_id"]: r for r in rows}
eligible = [r for r in rows if r.get("eligible") == "True"]
split_counts = collections.Counter(r.get("split_leave_genus", "") for r in eligible)
split_ids = {
    split: {r["cds_id"] for r in eligible if r.get("split_leave_genus") == split}
    for split in ("atlas", "calibration", "query")
}
assert not (split_ids["atlas"] & split_ids["query"]), "leave_genus atlas/query overlap"
broad_rows = [
    r for r in eligible
    if r.get("broad_label") and r.get("broad_label") not in NON_EVAL_LABELS
]
broad_by_split = collections.Counter(r.get("split_leave_genus", "") for r in broad_rows)
broad_classes = collections.Counter(r["broad_label"] for r in broad_rows)
if has("g1") or has("g2") or has("g2-smoke"):
    assert broad_by_split["query"] >= 500, (
        f"primary broad query population underpowered: {broad_by_split['query']}"
    )
split_population = {
    split: {
        "rows": split_counts[split],
        "genomes": len({
            r["genome_id"] for r in eligible
            if r.get("split_leave_genus") == split
        }),
        "genera": len({
            r["genus"] for r in eligible
            if r.get("split_leave_genus") == split and r.get("genus")
        }),
        "broad_evaluable": broad_by_split[split],
    }
    for split in ("atlas", "calibration", "query")
}
summary = [f"rows={n}", f"eligible_genomes={len(genomes)}"]
if has("g1") or has("g3"):
    atlas_ids = [line.strip() for line in atlas.read_text().splitlines() if line.strip()]
    unknown = [cid for cid in atlas_ids if cid not in by_id]
    wrong_split = [
        cid for cid in atlas_ids
        if cid in by_id and (
            by_id[cid].get("eligible") != "True"
            or by_id[cid].get("split_leave_genus") != "atlas"
        )
    ]
    assert atlas_ids and not unknown, f"atlas empty or has unknown IDs: {unknown[:5]}"
    assert not wrong_split, f"atlas IDs violate leave_genus atlas split: {wrong_split[:5]}"
    summary.append(f"atlas={len(atlas_ids)}")
if any(has(x) for x in ("g1", "diagnostic", "g3")):
    family_rows = list(csv.DictReader(open(family_path), delimiter="\t"))
    assert family_rows and {"cds_id", "primary_family_label"} <= set(family_rows[0])
    family_by_id = {
        r["cds_id"]: r.get("primary_family_label", "")
        for r in family_rows if r.get("cds_id")
    }
    unknown_family_ids = set(family_by_id) - set(by_id)
    assert not unknown_family_ids, (
        f"family labels have unknown CDS IDs: {sorted(unknown_family_ids)[:5]}"
    )
    n_family = sum(bool(r.get("primary_family_label")) for r in family_rows)
    assert n_family >= 100, f"too few HMMER family labels: {n_family}"
    family_by_split = collections.Counter(
        r.get("split_leave_genus", "") for r in eligible
        if family_by_id.get(r["cds_id"], "")
    )
    if has("g1") or has("g3"):
        atlas_family_counts = collections.Counter(
            family_by_id.get(cid, "") for cid in atlas_ids
            if family_by_id.get(cid, "")
        )
        supported = {
            label for label, count in atlas_family_counts.items() if count >= 5
        }
        supported_queries = sum(
            family_by_id.get(r["cds_id"], "") in supported
            for r in eligible if r.get("split_leave_genus") == "query"
        )
        assert supported and supported_queries >= 100, (
            "insufficient family-support-filtered query population: "
            f"families={len(supported)} queries={supported_queries}"
        )
        summary.append(
            f"family_supported={len(supported)}/{supported_queries}_queries"
        )
    summary.append(f"family_labels={n_family}")
print("preflight shapes/splits OK: " + ", ".join(summary))
print("leave_genus populations:", json.dumps(split_population, sort_keys=True))
print("broad class counts:", json.dumps(broad_classes, sort_keys=True))
if 'family_by_split' in locals():
    print("family rows by split:", json.dumps(family_by_split, sort_keys=True))
PY
fi
if has_stage g2 || has_stage g2-smoke; then
    "${PYTHON}" - <<'PY'
import numpy as np
import sklearn
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression
x = np.random.default_rng(0).normal(size=(40, 30))
y = np.array([0, 1] * 20)
PCA(
    n_components=20, svd_solver="randomized", random_state=7,
    iterated_power=4, n_oversamples=10,
).fit(x)
LogisticRegression(
    class_weight="balanced", solver="lbfgs", max_iter=1000,
    C=1.0, random_state=7,
).fit(x, y)
print("G2 sklearn API smoke OK:", sklearn.__version__)
PY
fi
if has_stage diagnostic; then
    "${PYTHON}" - <<'PY'
import igraph, leidenalg, matplotlib, sklearn, umap
umap.UMAP(
    n_components=15, n_neighbors=30, min_dist=0.1,
    random_state=7, metric="euclidean",
)
g = igraph.Graph(n=4, edges=[(0, 1), (1, 2), (2, 3)])
leidenalg.find_partition(
    g, leidenalg.RBConfigurationVertexPartition,
    resolution_parameter=1.0, seed=7,
)
print("RQ-D dependency/API smoke OK")
PY
fi
if has_stage g3; then
    if [ ! -x "${DIAMOND_BIN}" ] && [ ! -f "${DIAMOND_BIN}" ]; then
        DIAMOND_BIN="$(command -v diamond || true)"
    fi
    [ -n "${DIAMOND_BIN}" ] || { echo "ERROR: DIAMOND not found" >&2; exit 1; }
    "${DIAMOND_BIN}" version
fi

if has_stage views; then
    echo "=== views: atlas-fit PCA and locked ablations ==="
    for view in ${DERIVED_VIEWS}; do
        rm -f "${FEAT}/${view}.npy" "${FEAT}/${view}.model.npz" \
            "${FEAT}/${view}.provenance.json"
    done
    # Validate the historical F7 construction before the more expensive PCA.
    "${PYTHON}" phase0/p0a/37_build_ablated_views.py \
        --features-dir "${FEAT}" --metadata "${META}"
    "${PYTHON}" phase0/p0a/36_build_reduced_views.py \
        --features-dir "${FEAT}" --metadata "${META}" \
        --atlas-members "${ATLAS}" --ranks "${PCA_RANKS}"
fi

check_geometry_views() {
    "${PYTHON}" - "${FEAT}" "${META}" "$1" "${REPO_DIR}" "${ATLAS}" <<'PY'
import csv, hashlib, json, subprocess, sys
from pathlib import Path
import numpy as np
feat = Path(sys.argv[1])
metadata, mode, repo = Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
atlas_members = Path(sys.argv[5])
sys.path.insert(0, str(repo / "phase0"))
from lib.phase1c_geometry_config import (
    F7_PCA_RANKS, PRIMARY_VIEW, derived_view_specs, preprocessing_for_view,
)
rows = list(csv.DictReader(open(metadata), delimiter="\t"))
n = len(rows)
all_specs = derived_view_specs()
required = (
    all_specs if mode == "g1"
    else {
        PRIMARY_VIEW: all_specs[PRIMARY_VIEW],
        f"F7_pca{max(F7_PCA_RANKS)}": all_specs[f"F7_pca{max(F7_PCA_RANKS)}"],
    }
)
def file_sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()
commit = subprocess.check_output(
    ["git", "rev-parse", "HEAD"], cwd=repo, text=True,
).strip()
source_hashes = {
    "source_f2_sha256": file_sha(feat / "F2.npy"),
    "source_f5_sha256": file_sha(feat / "F5.npy"),
    "metadata_sha256": file_sha(metadata),
    "atlas_members_sha256": file_sha(atlas_members),
}
if mode == "g1":
    source_hashes["source_f7_sha256"] = file_sha(feat / "F7.npy")
for name, spec in required.items():
    dim = int(spec["dim"])
    path = feat / f"{name}.npy"
    assert path.is_file(), f"missing geometry view {path}"
    assert np.load(path, mmap_mode="r").shape == (n, dim), (name, dim)
    prov_path = feat / f"{name}.provenance.json"
    assert prov_path.is_file(), f"missing provenance {prov_path}"
    prov = json.loads(prov_path.read_text())
    assert prov.get("code_commit") == commit, f"stale code provenance: {name}"
    assert prov.get("metadata_sha256") == source_hashes["metadata_sha256"], (
        f"stale metadata provenance: {name}"
    )
    if spec["family"] == "pca":
        assert prov.get("atlas_members_sha256") == source_hashes["atlas_members_sha256"]
    if spec["family"] == "pca":
        assert prov.get("fit_policy") == (
            "leave_genus atlas eligible finite rows only"
        ), f"wrong fit policy: {name}"
        assert prov.get("post_pca_preprocessing") == preprocessing_for_view(name)
        if name.startswith("F2_"):
            assert prov.get("source_f2_sha256") == source_hashes["source_f2_sha256"]
        elif name.startswith("F5_"):
            assert prov.get("source_f5_sha256") == source_hashes["source_f5_sha256"]
        else:
            assert "split_leave_genus atlas" in prov.get("source", "")
            assert prov.get("source_f2_sha256") == source_hashes["source_f2_sha256"]
            assert prov.get("source_f5_sha256") == source_hashes["source_f5_sha256"]
    else:
        assert prov.get("block_id") == name, f"wrong block provenance: {name}"
        for key in (
            "source_f2_sha256", "source_f5_sha256",
            "source_f7_sha256", "metadata_sha256",
        ):
            assert prov.get(key) == source_hashes[key], f"stale {key}: {name}"

atlas_member_ids = {
    line.strip() for line in atlas_members.read_text().splitlines() if line.strip()
}
atlas_idx = np.asarray([
    i for i, row in enumerate(rows)
    if row.get("eligible") == "True"
    and row.get("split_leave_genus") == "atlas"
    and row.get("cds_id") in atlas_member_ids
], dtype=int)
f2 = np.load(feat / "F2.npy", mmap_mode="r")
f5 = np.load(feat / "F5.npy", mmap_mode="r")
combined_fit = atlas_idx[
    np.isfinite(f2[atlas_idx]).all(axis=1)
    & np.isfinite(f5[atlas_idx]).all(axis=1)
]
fit_hash = hashlib.sha256(
    ("\n".join(rows[int(i)]["cds_id"] for i in combined_fit) + "\n").encode()
).hexdigest()
f7_prov = json.loads((feat / f"{PRIMARY_VIEW}.provenance.json").read_text())
assert f7_prov.get("fit_cds_ids_sha256") == fit_hash, "wrong F7 PCA fit rows"
max_pca_view = f"F7_pca{max(F7_PCA_RANKS)}"
max_model = np.load(feat / f"{max_pca_view}.model.npz")
assert "full_explained_variance_ratio" in max_model, "missing full PCA spectrum"
assert len(max_model["full_explained_variance_ratio"]) == 812
if mode == "g1":
    f2_prov = json.loads((feat / "F2_pca20.provenance.json").read_text())
    assert f2_prov.get("fit_cds_ids_sha256") == fit_hash, "wrong F2 PCA fit rows"
    f5_prov = json.loads((feat / "F5_pca20.provenance.json").read_text())
    assert f5_prov.get("fit_cds_ids_sha256") == fit_hash, "wrong F5 PCA fit rows"
    for name, spec in required.items():
        if spec["family"] != "pca" or name.startswith(("F2_", "F5_")):
            continue
        prov = json.loads((feat / f"{name}.provenance.json").read_text())
        assert prov.get("fit_cds_ids_sha256") == fit_hash, f"wrong PCA fit rows: {name}"
print("geometry view/provenance checks OK")
PY
}

if has_stage g1; then
    echo "=== G1: broad/family retrieval ==="
    check_geometry_views g1
    rm -f \
        phase0/retrieval/geometry_g1_{broad,family}_metrics.tsv \
        "${PQ_BROAD}" "${PQ_FAM}" \
        "${PQ_BROAD%.tsv}_atlas_ids.tsv" "${PQ_FAM%.tsv}_atlas_ids.tsv" \
        phase0/reports/geometry_retrieval_summary.{md,json}
    "${PYTHON}" phase0/p0a/08_retrieval.py \
        --fresh --paired-common-pool --views "${VIEWS}" --atlas-members "${ATLAS}" \
        --split-policy leave_genus --query-split query \
        --identity hard --identity very_hard \
        --label-field broad \
        --output phase0/retrieval/geometry_g1_broad_metrics.tsv \
        --per-query-output "${PQ_BROAD}"
    "${PYTHON}" phase0/p0a/08_retrieval.py \
        --fresh --paired-common-pool --views "${VIEWS}" --atlas-members "${ATLAS}" \
        --split-policy leave_genus --query-split query \
        --identity hard --identity very_hard \
        --label-field family --family-labels "${FAM}" \
        --output phase0/retrieval/geometry_g1_family_metrics.tsv \
        --per-query-output "${PQ_FAM}"
    "${PYTHON}" phase0/p0a/38_geometry_retrieval_summary.py \
        --per-query "${PQ_BROAD}" --per-query "${PQ_FAM}" \
        --metadata "${META}" \
        --primary-focus F7_pca20 --control-view BC3_aa \
        --output phase0/reports/geometry_retrieval_summary.md
fi

if has_stage g2-smoke; then
    echo "=== G2 smoke: one-fold runtime and convergence benchmark ==="
    rm -f phase0/reports/probe_beyond_bc3_benchmark.json
    "${PYTHON}" phase0/p0a/39_probe_beyond_bc3.py \
        --metadata "${META}" --vectors "${VEC}" --features-dir "${FEAT}" \
        --benchmark-fold median \
        --benchmark-output phase0/reports/probe_beyond_bc3_benchmark.json
fi

if has_stage g2; then
    echo "=== G2: strict leave-one-genome residual probe ==="
    BENCHMARK="phase0/reports/probe_beyond_bc3_benchmark.json"
    [ -f "${BENCHMARK}" ] || {
        echo "ERROR: run PHASE1C_STAGES=g2-smoke first; missing ${BENCHMARK}" >&2
        exit 1
    }
    "${PYTHON}" - "${BENCHMARK}" "${G2_MAX_PROJECTED_HOURS}" \
        "${META}" "${REPO_DIR}" "${FEAT}/F2.npy" "${FEAT}/F5.npy" \
        "${VEC}" <<'PY'
import hashlib, json, subprocess, sys
import sklearn
d = json.load(open(sys.argv[1]))
limit = float(sys.argv[2])
assert d.get("status") == "benchmark_only", d
assert not d.get("convergence_failures"), d.get("convergence_failures")
panel = hashlib.sha256(open(sys.argv[3], "rb").read()).hexdigest()
commit = subprocess.check_output(
    ["git", "rev-parse", "HEAD"], cwd=sys.argv[4], text=True,
).strip()
assert d.get("panel_fingerprint_sha256") == panel, "stale G2 benchmark panel"
assert d.get("code_commit") == commit, "stale G2 benchmark code revision"
def file_sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()
inputs = d.get("input_manifest", {})
assert inputs.get("f2_sha256") == file_sha(sys.argv[5]), "stale G2 benchmark F2"
assert inputs.get("f5_sha256") == file_sha(sys.argv[6]), "stale G2 benchmark F5"
assert inputs.get("vectors_sha256") == file_sha(sys.argv[7]), "stale G2 benchmark vectors"
assert inputs.get("sklearn_version") == sklearn.__version__, (
    "stale G2 benchmark sklearn version"
)
print("G2 benchmark timing:", d.get("timing_seconds"))
projected = float(d.get("projected_full_run_hours", float("inf")))
print(f"G2 projected full runtime (includes 1.25x margin): {projected:.2f} h")
assert projected <= limit, (
    f"projected G2 runtime {projected:.2f} h exceeds safety limit {limit:.2f} h; "
    "increase resources/walltime and explicitly override G2_MAX_PROJECTED_HOURS"
)
PY
    rm -f \
        phase0/reports/probe_beyond_bc3.{md,json} \
        phase0/reports/probe_beyond_bc3_predictions.tsv
    "${PYTHON}" phase0/p0a/39_probe_beyond_bc3.py \
        --metadata "${META}" --vectors "${VEC}" --features-dir "${FEAT}" \
        --resume \
        --output phase0/reports/probe_beyond_bc3.md
fi

if has_stage diagnostic; then
    echo "=== RQ-D: UMAP-15D / Leiden diagnostic ==="
    check_geometry_views diagnostic
    rm -f \
        phase0/reports/geometry_umap_leiden.{md,json,png} \
        phase0/reports/geometry_umap_leiden_embeddings.npz \
        phase0/reports/pca_confounder_diagnostics.{md,json} \
        phase0/reports/pca_confounder_diagnostics_{per_pc.tsv,scree.png}
    "${PYTHON}" phase0/p0a/40_routing_umap_leiden_report.py \
        --metadata "${META}" --vectors "${VEC}" --features-dir "${FEAT}" \
        --family-labels "${FAM}" --moe-view F7_pca20 \
        --output phase0/reports/geometry_umap_leiden.md
    "${PYTHON}" phase0/p0a/43_pca_confounder_diagnostics.py \
        --metadata "${META}" --vectors "${VEC}" --features-dir "${FEAT}" \
        --family-labels "${FAM}" --view "${MAX_PCA_VIEW}" \
        --output phase0/reports/pca_confounder_diagnostics.md
fi

if has_stage g3; then
    echo "=== G3: DIAMOND sequence-search reference ==="
    [ -f "${PQ_FAM}" ] || {
        echo "ERROR: G3 needs ${PQ_FAM}; run PHASE1C_STAGES=g1 first" >&2
        exit 1
    }
    rm -f \
        phase0/reports/diamond_family_ceiling.{md,json} \
        phase0/diamond/reference_g3/{shared_query_ids.tsv,blastp_hits.tsv,diamond_per_query.tsv}
    "${PYTHON}" phase0/p0a/42_diamond_family_ceiling.py \
        --metadata "${META}" --protein-faa "${FAA}" \
        --atlas-members "${ATLAS}" --family-labels "${FAM}" \
        --retrieval-per-query "${PQ_FAM}" --f7-view F7 --bc3-view BC3_aa \
        --identity hard --threads "${THREADS}" --diamond "${DIAMOND_BIN}" \
        --max-target-seqs 1000 \
        --output phase0/reports/diamond_family_ceiling.md
fi

if has_stage decision; then
    echo "=== decision: state-safe synthesis ==="
    rm -f phase0/reports/geometry_residual_decision.{md,json}
    "${PYTHON}" phase0/p0a/41_geometry_residual_decision.py \
        --output phase0/reports/geometry_residual_decision.md
fi

echo "Phase 1C requested stages complete: ${REQUESTED_STAGES}"
