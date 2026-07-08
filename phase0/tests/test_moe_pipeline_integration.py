"""Integration tests for MoE feature merge → align → F7 → retrieval (mock data)."""

from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
P0A = ROOT / "phase0" / "p0a"
sys.path.insert(0, str(ROOT / "phase0"))

from lib.moe_feature_views import F4_DIM, F5_DIM, views_from_token_block  # noqa: E402


def _run_py(script: Path, *args: str, cwd: Path) -> None:
    r = subprocess.run(
        [sys.executable, str(script), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        raise AssertionError(f"{script.name} failed:\n{r.stderr}\n{r.stdout}")


def test_merge_align_f7_retrieval_moe_only(tmp_path: Path) -> None:
    rng = np.random.default_rng(42)
    L, E = 12, 8
    n_genes = 6
    n_meta = 8

    tmp_path.mkdir(parents=True, exist_ok=True)
    shards = tmp_path / "routing_shards"
    merged = tmp_path / "routing_merged"
    features = tmp_path / "features"
    cds = tmp_path / "cds"
    shards.mkdir()
    merged.mkdir()
    features.mkdir()
    cds.mkdir()

    route_meta: list[dict] = []
    for g in range(n_genes):
        genome = "g1" if g < 4 else "g2"
        route_meta.append({
            "genome": genome,
            "contig": "c1",
            "start": g * 100,
            "end": g * 100 + 80,
            "strand": "+",
            "feature_type": "CDS",
        })

    fp = np.zeros((n_genes, L * E), dtype=np.float32)
    f3 = np.zeros((n_genes, L * E), dtype=np.float32)
    f4 = np.zeros((n_genes, F4_DIM), dtype=np.float32)
    f5 = np.zeros((n_genes, F5_DIM), dtype=np.float32)
    f9_300 = np.zeros((n_genes, L * E), dtype=np.float32)
    f9_600 = np.zeros((n_genes, L * E), dtype=np.float32)
    f9_900 = np.zeros((n_genes, L * E), dtype=np.float32)
    for i in range(n_genes):
        tok = rng.dirichlet(np.ones(E), size=(L, 20)).astype(np.float32)
        a, b, c, d = views_from_token_block(tok, L, E)
        fp[i], f3[i], f4[i], f5[i] = a, b, c, d
        f9_300[i], f9_600[i], f9_900[i] = a, a, a

    for genome in ("g1", "g2"):
        d = shards / genome
        d.mkdir()
        idx = [i for i, m in enumerate(route_meta) if m["genome"] == genome]
        np.savez_compressed(
            d / "moe_f1_fingerprints.npz",
            fingerprints=fp[idx],
            f3=f3[idx],
            f4=f4[idx],
            f5=f5[idx],
            f9_300=f9_300[idx],
            f9_600=f9_600[idx],
            f9_900=f9_900[idx],
        )
        with open(d / "moe_f1_metadata.json", "w") as f:
            json.dump([route_meta[i] for i in idx], f)

    meta_rows = []
    for i in range(n_meta):
        genome = "g1" if i < 5 else "g2"
        meta_rows.append({
            "cds_id": f"cds_{i}",
            "genome_id": genome,
            "contig_id": "c1",
            "start": str(i * 100),
            "end": str(i * 100 + 90),
            "strand": "+",
            "feature_type": "CDS",
            "eligible": "True",
            "split_random": "atlas" if i % 2 == 0 else "query",
            "broad_label": "transport-like" if i % 2 == 0 else "ribosomal-protein-like",
            "genus": "G1" if genome == "g1" else "G2",
            "cluster_90": f"c{i // 2}",
        })
    meta_path = cds / "cds_metadata.tsv"
    with open(meta_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(meta_rows[0].keys()), delimiter="\t")
        w.writeheader()
        w.writerows(meta_rows)

    vecs = cds / "cds_vectors.npz"
    np.savez_compressed(
        vecs,
        codon_usage=rng.random((n_meta, 64)).astype(np.float32),
        aa_composition=rng.random((n_meta, 20)).astype(np.float32),
        tetranucleotide=rng.random((n_meta, 256)).astype(np.float32),
    )

    atlas = tmp_path / "atlas"
    atlas.mkdir()
    atlas_members = atlas / "atlas_A1_members.tsv"
    atlas_members.write_text("\n".join(r["cds_id"] for r in meta_rows if r["split_random"] == "atlas") + "\n")

    _run_py(
        P0A / "07_merge_routing_shards.py",
        "--routing_dir", str(shards),
        "--model_name", "moe_f1",
        "--output_dir", str(merged),
        "--output_model_name", "moe_f1_merged",
        cwd=ROOT,
    )
    _run_py(
        P0A / "07_align_f1_to_metadata.py",
        "--metadata", str(meta_path),
        "--routing_dir", str(merged),
        "--output", str(features / "F1.npy"),
        cwd=ROOT,
    )
    _run_py(
        P0A / "07_align_moe_views.py",
        "--metadata", str(meta_path),
        "--routing_dir", str(merged),
        "--output-dir", str(features),
        cwd=ROOT,
    )
    _run_py(
        P0A / "07_compute_f2.py",
        "--f1", str(features / "F1.npy"),
        "--output", str(features / "F2.npy"),
        cwd=ROOT,
    )
    _run_py(
        P0A / "07_compute_f7.py",
        "--f2", str(features / "F2.npy"),
        "--f5", str(features / "F5.npy"),
        "--metadata", str(meta_path),
        "--output", str(features / "F7.npy"),
        cwd=ROOT,
    )
    _run_py(
        P0A / "07_compute_f9.py",
        "--f9-300", str(features / "F9_300.npy"),
        "--f9-600", str(features / "F9_600.npy"),
        "--f9-900", str(features / "F9_900.npy"),
        "--metadata", str(meta_path),
        "--output", str(features / "F9.npy"),
        cwd=ROOT,
    )

    for name in ("F1", "F3", "F4", "F5", "F7", "F9", "F9_300", "F9_600", "F9_900"):
        assert (features / f"{name}.npy").is_file(), f"missing {name}"

    out_metrics = tmp_path / "moe_native_metrics.tsv"
    _run_py(
        P0A / "08_retrieval.py",
        "--metadata", str(meta_path),
        "--vectors", str(vecs),
        "--f2", str(features / "F2.npy"),
        "--features-dir", str(features),
        "--atlas-members", str(atlas_members),
        "--split-policy", "random",
        "--label-field", "broad",
        "--identity", "medium",
        "--moe-only",
        "--fresh",
        "--output", str(out_metrics),
        cwd=ROOT,
    )
    assert out_metrics.stat().st_size > 0
    with open(out_metrics) as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    views = {r["feature_view"] for r in rows if r.get("feature_view")}
    assert "F7" in views or "F2" in views

    ann_out = tmp_path / "annotations.tsv"
    _run_py(
        P0A / "12_annotate_queries.py",
        "--metadata", str(meta_path),
        "--vectors", str(vecs),
        "--f2", str(features / "F2.npy"),
        "--features-dir", str(features),
        "--atlas-members", str(atlas_members),
        "--feature-view", "F7",
        "--output", str(ann_out),
        cwd=ROOT,
    )
    with open(ann_out) as f:
        ann = list(csv.DictReader(f, delimiter="\t"))
    assert len(ann) > 0


if __name__ == "__main__":
    test_merge_align_f7_retrieval_moe_only(Path("/tmp/moe_test_" + str(np.random.randint(1_000_000))))
    print("integration OK")
