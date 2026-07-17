"""Focused regression tests for Phase 1C geometry/residual methods."""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

PHASE0 = Path(__file__).resolve().parents[1]
P0A = PHASE0 / "p0a"
sys.path.insert(0, str(PHASE0))

from lib.moe_feature_store import MoEFeatures  # noqa: E402
from lib.moe_feature_views import compute_f7  # noqa: E402
from lib.pca_numpy import pca_fit_atlas  # noqa: E402
from lib.paired_stats import sign_test  # noqa: E402
from lib.phase1c_geometry_config import (  # noqa: E402
    F7_PCA_RANKS, PRIMARY_VIEW, VIEW_SPECS, derived_view_specs,
)


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, P0A / filename)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _metadata(
    path: Path,
    n: int,
    atlas_n: int,
    *,
    random_atlas_n: int | None = None,
    genomes: bool = False,
) -> None:
    fields = ["cds_id", "eligible", "split_leave_genus", "split_random"]
    if genomes:
        fields.append("genome_id")
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        w.writeheader()
        for i in range(n):
            random_n = atlas_n if random_atlas_n is None else random_atlas_n
            row = {
                "cds_id": f"c{i}",
                "eligible": "True",
                "split_leave_genus": "atlas" if i < atlas_n else "query",
                "split_random": "atlas" if i < random_n else "query",
            }
            if genomes:
                row["genome_id"] = f"g{i // 5}"
            w.writerow(row)


def test_pca_fit_atlas_shape_and_nan_policy() -> None:
    rng = np.random.default_rng(0)
    mat = rng.normal(size=(50, 12)).astype(np.float32)
    mat[0] = np.nan
    mean, components, evr, out = pca_fit_atlas(mat, list(range(10, 40)), 5)
    assert mean.shape == (12,)
    assert components.shape == (5, 12)
    assert evr.shape == (5,)
    assert out.shape == (50, 5)
    assert np.isnan(out[0]).all()


def test_reduced_view_reuses_max_rank_fit_and_saves_model(
    tmp_path: Path, monkeypatch,
) -> None:
    rng = np.random.default_rng(1)
    n = 30
    f2 = rng.normal(size=(n, 96)).astype(np.float32)
    f5 = rng.normal(size=(n, 716)).astype(np.float32)
    f7 = compute_f7(f2, f5, list(range(15)))
    np.save(tmp_path / "F7.npy", f7)
    np.save(tmp_path / "F2.npy", f2)
    np.save(tmp_path / "F5.npy", f5)
    meta = tmp_path / "meta.tsv"
    _metadata(meta, n, 20, random_atlas_n=15)
    mod = _load("reduce36", "36_build_reduced_views.py")
    calls = []
    original = mod.pca_fit_atlas
    original_spectrum = mod.pca_fit_atlas_with_spectrum

    def counted(*args, **kwargs):
        calls.append(args[2])
        return original(*args, **kwargs)

    def counted_spectrum(*args, **kwargs):
        calls.append(args[2])
        return original_spectrum(*args, **kwargs)

    monkeypatch.setattr(mod, "pca_fit_atlas", counted)
    monkeypatch.setattr(mod, "pca_fit_atlas_with_spectrum", counted_spectrum)
    assert mod.main([
        "--features-dir", str(tmp_path), "--metadata", str(meta),
        "--ranks", "5,8", "--no-secondary-views",
    ]) == 0
    # One F7 rank-8 fit plus one F2 rank-20 fit; rank 5 is sliced from rank 8.
    assert calls == [8, 20]
    transformed = np.load(tmp_path / "F7_pca5.npy")
    model = np.load(tmp_path / "F7_pca5.model.npz")
    model8 = np.load(tmp_path / "F7_pca8.model.npz")
    leak_safe_f7 = compute_f7(f2, f5, list(range(20)))
    reproduced = (leak_safe_f7 - model["mean"]) @ model["components"].T
    assert np.allclose(transformed, reproduced, atol=1e-5)
    assert np.allclose(model["components"], model8["components"][:5])
    assert len(model["fit_cds_ids"]) == 20
    assert str(model["fit_cds_ids_sha256"]) != ""
    assert model["f2_scaler_mean"].shape == (96,)
    assert model["f5_scaler_std"].shape == (716,)
    rebuilt = np.concatenate([
        (f2 - model["f2_scaler_mean"]) / model["f2_scaler_std"],
        (f5 - model["f5_scaler_mean"]) / model["f5_scaler_std"],
    ], axis=1)
    assert np.allclose(
        transformed, (rebuilt - model["mean"]) @ model["components"].T,
        atol=1e-5,
    )


def test_moe_store_loads_clarified_ablation_names(tmp_path: Path) -> None:
    n = 8
    np.save(tmp_path / "F2.npy", np.ones((n, 96), np.float32))
    np.save(tmp_path / "F7.npy", np.ones((n, 812), np.float32))
    np.save(tmp_path / "F7_pca20.npy", np.ones((n, 20), np.float32))
    np.save(tmp_path / "F7_drop_F2_L0toL3.npy", np.ones((n, 812), np.float32))
    moe = MoEFeatures.load(tmp_path, n_rows=n)
    assert "F7_pca20" in moe.available_moe_views()
    assert "F7_drop_F2_L0toL3" in moe.available_moe_views()


def test_moe_store_ignores_unrequested_stale_geometry_view(tmp_path: Path) -> None:
    n = 5
    np.save(tmp_path / "F2.npy", np.ones((n, 96), np.float32))
    np.save(tmp_path / "F7_pca20.npy", np.ones((n, 20), np.float32))
    np.save(tmp_path / "F7_noise_L0.npy", np.ones((n + 1, 812), np.float32))
    moe = MoEFeatures.load(
        tmp_path, n_rows=n, requested_views={"F7_pca20", "BC3_aa"},
    )
    assert "F7_pca20" in moe.available_moe_views()
    assert "F7_noise_L0" not in moe.available_moe_views()


def test_ablation_validates_f7_and_zeroes_only_f2_ranges(tmp_path: Path) -> None:
    rng = np.random.default_rng(2)
    n = 20
    f2 = rng.normal(size=(n, 96)).astype(np.float32)
    f5 = rng.normal(size=(n, 716)).astype(np.float32)
    atlas = list(range(15))
    f7 = compute_f7(f2, f5, atlas)
    for name, arr in (("F2", f2), ("F5", f5), ("F7", f7)):
        np.save(tmp_path / f"{name}.npy", arr)
    meta = tmp_path / "meta.tsv"
    _metadata(meta, n, 10, random_atlas_n=15)
    mod = _load("ablate37", "37_build_ablated_views.py")
    assert mod.main([
        "--features-dir", str(tmp_path), "--metadata", str(meta),
    ]) == 0
    early = np.load(tmp_path / "F7_drop_F2_L0toL3.npy")
    late = np.load(tmp_path / "F7_drop_F2_L8toL11.npy")
    assert np.allclose(early[:, :32], 0)
    assert np.allclose(early[:, 32:], f7[:, 32:])
    assert np.allclose(late[:, 64:96], 0)
    assert np.allclose(late[:, :64], f7[:, :64])
    assert np.allclose(late[:, 96:], f7[:, 96:])

    np.save(tmp_path / "F7.npy", f7 + 1)
    assert mod.main([
        "--features-dir", str(tmp_path), "--metadata", str(meta),
    ]) == 1


def test_fold_specific_pca_does_not_fit_on_heldout_values() -> None:
    mod = _load("probe39", "39_probe_beyond_bc3.py")
    rng = np.random.default_rng(3)
    f2 = rng.normal(size=(30, 96)).astype(np.float32)
    f5 = rng.normal(size=(30, 716)).astype(np.float32)
    train = np.arange(30) < 20
    test = ~train
    tr1, te1 = mod.fold_f7_pca20(f2, f5, train, test, solver="exact")
    f2_shift, f5_shift = f2.copy(), f5.copy()
    f2_shift[test] += 1000
    f5_shift[test] -= 500
    tr2, te2 = mod.fold_f7_pca20(
        f2_shift, f5_shift, train, test, solver="exact",
    )
    assert np.allclose(tr1, tr2)
    assert not np.allclose(te1, te2)


def test_phase1c_geometry_config_is_internally_consistent() -> None:
    assert F7_PCA_RANKS == (20, 50, 96, 200)
    assert VIEW_SPECS[PRIMARY_VIEW]["role"] == "confirmatory"
    assert VIEW_SPECS[PRIMARY_VIEW]["preprocessing"] == "atlas_pc_standardize"
    assert VIEW_SPECS["F7_pca20_varpres"]["preprocessing"] == "variance_preserving"
    assert set(derived_view_specs()) <= set(VIEW_SPECS)


def test_ndcg_and_neighbor_attrition_are_explicit() -> None:
    mod = _load("retrieval08_ndcg", "08_retrieval.py")
    sim = np.asarray([0.9, 0.8, 0.7, 0.6])
    excluded = np.asarray([False, False, False, True])
    value, available, relevant = mod.ndcg_at_k(
        sim, excluded, ["A", "B", "A", "A"], "A", 3,
    )
    expected = (1.0 + 1.0 / np.log2(4.0)) / (
        1.0 + 1.0 / np.log2(3.0)
    )
    assert value == pytest.approx(expected)
    assert available == 3
    assert relevant == 2
    no_relevant, _, relevant = mod.ndcg_at_k(
        sim, excluded, ["B", "B", "B", "A"], "A", 3,
        relevant_available=0,
    )
    assert np.isnan(no_relevant)
    assert relevant == 0


def test_confirmatory_sign_test_is_exact_two_sided_binomial() -> None:
    wins, losses, ties, p_value = sign_test([1, 1, 1, 1, 1], [0, 0, 0, 0, 0])
    assert (wins, losses, ties) == (5, 0, 0)
    assert p_value == pytest.approx(0.0625)


def test_probe_records_nonconvergence(monkeypatch) -> None:
    mod = _load("probe39_convergence", "39_probe_beyond_bc3.py")

    class FakeConvergenceWarning(Warning):
        pass

    class FakeModel:
        n_iter_ = np.array([1000])
        max_iter = 1000

    class FakePipeline:
        steps = [("scale", object()), ("model", FakeModel())]

        def fit(self, x, y):
            import warnings
            warnings.warn("did not converge", FakeConvergenceWarning)
            return self

        def predict(self, x):
            return np.array(["A"] * len(x))

    monkeypatch.setattr(mod, "_classifier", lambda sk: FakePipeline())
    pred, convergence = mod._fit_predict_with_convergence(
        {"ConvergenceWarning": FakeConvergenceWarning},
        np.ones((4, 2)), np.array(["A", "B", "A", "B"]), np.ones((2, 2)),
    )
    assert pred.tolist() == ["A", "A"]
    assert convergence["converged"] is False
    assert convergence["warnings"]


def test_probe_pca_failure_writes_incomplete_sidecar(tmp_path: Path, monkeypatch) -> None:
    mod = _load("probe39_pca_failure", "39_probe_beyond_bc3.py")
    metadata = tmp_path / "metadata.tsv"
    fields = ["cds_id", "genome_id", "eligible", "broad_label"]
    with open(metadata, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        for i in range(8):
            writer.writerow({
                "cds_id": f"c{i}",
                "genome_id": f"g{i // 2}",
                "eligible": "True",
                "broad_label": "A" if i % 2 == 0 else "B",
            })
    vectors = tmp_path / "vectors.npz"
    np.savez(vectors, aa_composition=np.ones((8, 20), dtype=np.float32))
    features = tmp_path / "features"
    features.mkdir()
    np.save(features / "F2.npy", np.ones((8, 96), dtype=np.float32))
    np.save(features / "F5.npy", np.ones((8, 716), dtype=np.float32))
    monkeypatch.setattr(mod, "_requirements", lambda: {"version": "fake"})
    monkeypatch.setattr(
        mod, "fold_f7_pca20",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("broken PCA")),
    )
    output = tmp_path / "probe.md"
    assert mod.main([
        "--metadata", str(metadata), "--vectors", str(vectors),
        "--features-dir", str(features), "--output", str(output),
    ]) == 3
    sidecar = json.loads(output.with_suffix(".json").read_text())
    assert sidecar["status"] == "incomplete"
    assert sidecar["complete"] is False
    assert len(sidecar["convergence_failures"]) == 4


def test_probe_resumes_manifest_compatible_fold_checkpoints(
    tmp_path: Path, monkeypatch,
) -> None:
    mod = _load("probe39_resume", "39_probe_beyond_bc3.py")
    metadata = tmp_path / "metadata.tsv"
    fields = ["cds_id", "genome_id", "eligible", "broad_label"]
    with open(metadata, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        for i in range(8):
            writer.writerow({
                "cds_id": f"c{i}", "genome_id": f"g{i // 2}",
                "eligible": "True", "broad_label": "A" if i % 2 == 0 else "B",
            })
    vectors = tmp_path / "vectors.npz"
    np.savez(vectors, aa_composition=np.ones((8, 20), dtype=np.float32))
    features = tmp_path / "features"
    features.mkdir()
    np.save(features / "F2.npy", np.ones((8, 96), dtype=np.float32))
    np.save(features / "F5.npy", np.ones((8, 716), dtype=np.float32))
    output = tmp_path / "probe.md"
    checkpoint_dir = tmp_path / "probe_folds"
    checkpoint_dir.mkdir()
    panel = hashlib.sha256(metadata.read_bytes()).hexdigest()
    input_manifest = {
        "code_commit": mod.git_head_sha(mod._HERE.parents[1]) or "",
        "panel_fingerprint_sha256": panel,
        "f2_sha256": mod._file_sha256(features / "F2.npy"),
        "f5_sha256": mod._file_sha256(features / "F5.npy"),
        "vectors_sha256": mod._file_sha256(vectors),
        "sklearn_version": "fake",
        "endpoint": "broad",
        "preprocessing": "fold_fit_F2_F5_standardize_then_PCA20",
        "classifier": "balanced_multinomial_logistic",
    }
    manifest_id = hashlib.sha256(
        json.dumps(input_manifest, sort_keys=True).encode()
    ).hexdigest()
    metric = {
        "macro_f1": 0.5, "accuracy": 0.5,
        "balanced_accuracy": 0.5, "mcc": 0.0,
    }
    for genome in ("g0", "g1", "g2", "g3"):
        name = hashlib.sha256(genome.encode()).hexdigest()[:16] + ".json"
        mod._atomic_json(checkpoint_dir / name, {
            "manifest_id": manifest_id,
            "input_manifest": input_manifest,
            "fold_genome": genome,
            "complete": True,
            "fold_metrics": {method: metric for method in mod.METHODS},
            "timing_seconds": {},
            "predictions": [],
        })
    monkeypatch.setattr(mod, "_requirements", lambda: {"version": "fake"})
    monkeypatch.setattr(
        mod, "fold_f7_pca20",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("completed folds must resume")
        ),
    )
    assert mod.main([
        "--metadata", str(metadata), "--vectors", str(vectors),
        "--features-dir", str(features), "--output", str(output),
        "--checkpoint-dir", str(checkpoint_dir), "--resume",
    ]) == 0
    sidecar = json.loads(output.with_suffix(".json").read_text())
    assert sidecar["complete"] is True
    assert sidecar["n_folds"] == 4
    assert sidecar["status"] == "underpowered"
    assert sidecar["manifest_id"] == manifest_id


def test_diamond_postmask_overfetch_recovers_ten_neighbors() -> None:
    mod = _load("diamond42", "42_diamond_family_ceiling.py")
    rows = {"q": {"cluster_70": "x"}}
    raw = []
    for i in range(60):
        sid = f"excluded{i}"
        rows[sid] = {"cluster_70": "x"}
        raw.append(sid)
    for i in range(12):
        sid = f"valid{i}"
        rows[sid] = {"cluster_70": f"v{i}"}
        raw.append(sid)
    kept, excluded, n_valid = mod.postmask_topk(
        raw, qid="q", rows_by_id=rows, atlas_set=set(raw),
        cluster_col="cluster_70", topk=10,
    )
    assert len(kept) == 10
    assert excluded == 60
    assert n_valid == 12


def test_diamond_retrieval_maps_require_locked_split_and_exact_intersection(
    tmp_path: Path,
) -> None:
    mod = _load("diamond42_maps", "42_diamond_family_ceiling.py")
    path = tmp_path / "per_query.tsv"
    fields = [
        "query_cds_id", "feature_view", "identity_setting", "label_field",
        "split_policy", "hit_at_10", "precision_at_10", "rr_first_hit",
    ]
    rows = [
        dict(zip(fields, ["q1", "F7", "hard", "family", "leave_genus",
                          "1", "0.2", "1"])),
        dict(zip(fields, ["q1", "BC3_aa", "hard", "family", "leave_genus",
                          "0", "0", "0"])),
        dict(zip(fields, ["q2", "F7", "hard", "family", "leave_genus",
                          "0", "0", "0.05"])),
        dict(zip(fields, ["q3", "BC3_aa", "hard", "family", "random",
                          "1", "0.1", "0.5"])),
    ]
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)
    maps = mod._retrieval_maps(path, "F7", "BC3_aa", "hard")
    assert set(maps["F7"]) & set(maps["BC3_aa"]) == {"q1"}
    assert maps["F7"]["q1"]["rr_at_10"] == 1.0
    assert maps["F7"]["q2"]["rr_at_10"] == 0.0


def test_diamond_parser_sorts_explicitly_by_bitscore(tmp_path: Path) -> None:
    mod = _load("diamond42_sort", "42_diamond_family_ceiling.py")
    path = tmp_path / "hits.tsv"
    path.write_text(
        "q\tslow\t10\n"
        "q\tbest\t99\n"
        "q\tmiddle\t50\n"
        "q\tslow\t12\n"
    )
    assert mod._parse_hits(path)["q"] == ["best", "middle", "slow"]


def test_family_atlas_support_filter_requires_five() -> None:
    mod = _load("diamond42_support", "42_diamond_family_ceiling.py")
    rows = [
        {"cds_id": f"a{i}", "primary_family_label": "A" if i < 5 else "B"}
        for i in range(7)
    ]
    family_map = {
        r["cds_id"]: {"cds_id": r["cds_id"],
                      "primary_family_label": r["primary_family_label"]}
        for r in rows
    }
    kept = mod._ret.filter_atlas_by_label_count(
        list(range(7)), rows, "family", family_map, 5,
    )
    assert kept == list(range(5))


def test_diamond_main_end_to_end_with_mock_binary(tmp_path: Path, monkeypatch) -> None:
    mod = _load("diamond42_e2e", "42_diamond_family_ceiling.py")
    metadata = tmp_path / "metadata.tsv"
    fields = [
        "cds_id", "eligible", "split_leave_genus", "cluster_70",
        "broad_label", "genome_id", "genus",
    ]
    ids = [f"a{i}" for i in range(10)] + ["qA", "qB"]
    with open(metadata, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        for i, cid in enumerate(ids):
            writer.writerow({
                "cds_id": cid, "eligible": "True",
                "split_leave_genus": "atlas" if cid.startswith("a") else "query",
                "cluster_70": f"cluster_{cid}", "broad_label": "broad",
                "genome_id": f"g{i}", "genus": f"genus{i}",
            })
    families = tmp_path / "families.tsv"
    with open(families, "w", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["cds_id", "primary_family_label"], delimiter="\t",
        )
        writer.writeheader()
        for cid in ids:
            label = "A" if cid in {*(f"a{i}" for i in range(5)), "qA"} else "B"
            writer.writerow({"cds_id": cid, "primary_family_label": label})
    atlas = tmp_path / "atlas.tsv"
    atlas.write_text("".join(f"a{i}\n" for i in range(10)))
    fasta = tmp_path / "proteins.faa"
    fasta.write_text("".join(f">{cid}\nMAAAAA\n" for cid in ids))
    commit = mod.git_head_sha(mod._HERE.parents[1]) or ""
    per_query = tmp_path / "per_query.tsv"
    retrieval_atlas = tmp_path / "per_query_atlas_ids.tsv"
    retrieval_atlas.write_text("cds_id\n" + "".join(f"a{i}\n" for i in range(10)))
    retrieval_atlas_hash = hashlib.sha256(
        ("\n".join(sorted(f"a{i}" for i in range(10))) + "\n").encode()
    ).hexdigest()
    pq_fields = [
        "query_cds_id", "feature_view", "identity_setting", "label_field",
        "split_policy", "hit_at_10", "precision_at_10", "rank_first_hit",
        "rr_first_hit", "atlas_ids_path", "atlas_set_sha256",
        "panel_fingerprint_sha256", "code_commit",
    ]
    with open(per_query, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=pq_fields, delimiter="\t")
        writer.writeheader()
        for qid in ("qA", "qB"):
            for view in ("F7", "BC3_aa"):
                writer.writerow({
                    "query_cds_id": qid, "feature_view": view,
                    "identity_setting": "hard", "label_field": "family",
                    "split_policy": "leave_genus", "hit_at_10": "1",
                    "precision_at_10": "0.5", "rank_first_hit": "1",
                    "rr_first_hit": "1", "code_commit": commit,
                    "atlas_ids_path": str(retrieval_atlas),
                    "atlas_set_sha256": retrieval_atlas_hash,
                    "panel_fingerprint_sha256": hashlib.sha256(
                        metadata.read_bytes()
                    ).hexdigest(),
                })
    g1 = tmp_path / "g1.json"
    g1.write_text(json.dumps({
        "claim": "G1", "complete": True, "code_commit": commit,
        "panel_fingerprint_sha256": hashlib.sha256(metadata.read_bytes()).hexdigest(),
        "split": "leave_genus", "identity": "hard",
    }))
    fake_diamond = tmp_path / "diamond"
    fake_diamond.write_text("")

    real_run = mod.subprocess.run

    def fake_run(command, check=False, **kwargs):
        if command[0] == "git":
            return real_run(command, check=check, **kwargs)
        if "blastp" in command:
            out = Path(command[command.index("--out") + 1])
            lines = []
            for qid, order in (
                ("qA", list(range(10))),
                ("qB", list(range(5, 10)) + list(range(5))),
            ):
                lines.extend(
                    f"{qid}\ta{i}\t{100 - rank}\n"
                    for rank, i in enumerate(order)
                )
            out.write_text("".join(lines))
        return None

    monkeypatch.setattr(mod, "_diamond_path", lambda explicit: fake_diamond)
    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    report = tmp_path / "diamond.md"
    assert mod.main([
        "--metadata", str(metadata), "--protein-faa", str(fasta),
        "--atlas-members", str(atlas), "--family-labels", str(families),
        "--retrieval-per-query", str(per_query), "--g1-json", str(g1),
        "--diamond", str(fake_diamond), "--workdir", str(tmp_path / "work"),
        "--output", str(report),
    ]) == 0
    sidecar = json.loads(report.with_suffix(".json").read_text())
    assert sidecar["complete"] is True
    assert sidecar["n_shared_queries"] == 2
    assert sidecar["summary"]["DIAMOND_blastp"]["mrr_at_10"] == 1.0


def test_cluster_best_family_f1_and_shuffle_metric_name() -> None:
    mod = _load("diagnostic40", "40_routing_umap_leiden_report.py")
    clusters = np.array([0, 0, 1, 1])
    families = np.array(["A", "A", "B", "B"])
    assert mod.cluster_best_family_f1(clusters, families) == pytest.approx(1.0)


def test_pca_confounder_helpers_report_variance_and_category_association() -> None:
    mod = _load("pca43_helpers", "43_pca_confounder_diagnostics.py")
    assert mod._threshold_ranks(np.asarray([0.5, 0.3, 0.15, 0.05])) == {
        "k80": 2, "k90": 3, "k95": 3,
    }
    values = np.asarray([0.0, 0.0, 10.0, 10.0])
    labels = np.asarray(["A", "A", "B", "B"])
    assert mod.eta_squared(values, labels) == pytest.approx(1.0)


@pytest.mark.parametrize(
    "g1,g2,expected",
    [
        (None, {"status": "pass"}, "incomplete"),
        ({"status": "incomplete"}, {"status": "pass"}, "incomplete"),
        ({"status": "underpowered"}, {"status": "fail"}, "underpowered"),
        ({"status": "fail"}, {"status": "incomplete"}, "incomplete"),
        ({"status": "fail"}, {"status": "fail"}, "fail"),
        ({"status": "fail"}, {"status": "pass"}, "pass"),
    ],
)
def test_decision_state_order(g1, g2, expected) -> None:
    mod = _load("decision41", "41_geometry_residual_decision.py")
    status, _ = mod.decision_status(g1, g2)
    assert status == expected


def test_decision_rejects_stale_or_mismatched_sidecars() -> None:
    mod = _load("decision41_contract", "41_geometry_residual_decision.py")
    g1 = {
        "claim": "G1", "split": "leave_genus", "identity": "hard",
        "code_commit": "abc", "panel_fingerprint_sha256": "panel",
    }
    g2 = {
        "claim": "G2", "endpoint": "broad",
        "preprocessing": "fold_fit_F2_F5_standardize_then_PCA20",
        "code_commit": "abc", "panel_fingerprint_sha256": "panel",
    }
    assert mod.sidecar_contract_error(g1, g2) is None
    assert mod.sidecar_contract_error(
        g1, {**g2, "code_commit": "older"},
    ) is not None
    assert mod.sidecar_contract_error(
        g1, {**g2, "panel_fingerprint_sha256": "other"},
    ) is not None


def test_geometry_summary_rejects_stale_per_query_provenance() -> None:
    mod = _load("summary38_stale", "38_geometry_retrieval_summary.py")
    row = {
        "query_cds_id": "q", "feature_view": "F7_pca20",
        "identity_setting": "hard", "label_field": "broad",
        "split_policy": "leave_genus", "preprocessing": "atlas_pc_standardize",
        "atlas_set_sha256": "atlas", "panel_fingerprint_sha256": "panel",
        "code_commit": "old",
    }
    with pytest.raises(ValueError, match="code_commit"):
        mod.validate_per_query_contract(
            [row], commit="new", panel_fingerprint="panel",
            split="leave_genus",
        )


def test_views_retrieval_summary_end_to_end(
    tmp_path: Path, monkeypatch,
) -> None:
    """Exercise 36→37→08→38 contracts on one synthetic locked split."""
    rng = np.random.default_rng(11)
    n, n_atlas = 80, 40
    feature_dir = tmp_path / "features"
    feature_dir.mkdir()
    f2 = rng.normal(size=(n, 96)).astype(np.float32)
    f5 = rng.normal(size=(n, 716)).astype(np.float32)
    f5[0] = np.nan  # BC3 remains finite: paired common pool must drop this atlas row
    random_atlas = list(range(30))
    f7 = compute_f7(f2, f5, random_atlas)
    for name, arr in (("F2", f2), ("F5", f5), ("F7", f7)):
        np.save(feature_dir / f"{name}.npy", arr)
    vectors = tmp_path / "vectors.npz"
    aa = rng.random(size=(n, 20)).astype(np.float32)
    aa /= aa.sum(axis=1, keepdims=True)
    np.savez(vectors, aa_composition=aa)

    metadata = tmp_path / "metadata.tsv"
    meta_fields = [
        "cds_id", "genome_id", "eligible", "split_leave_genus",
        "split_random", "broad_label", "genus", "cluster_70",
    ]
    with open(metadata, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=meta_fields, delimiter="\t")
        writer.writeheader()
        for i in range(n):
            writer.writerow({
                "cds_id": f"c{i}",
                "genome_id": f"g{i // 4}",
                "eligible": "True",
                "split_leave_genus": "atlas" if i < n_atlas else "query",
                "split_random": "atlas" if i < 30 else "query",
                "broad_label": "A" if i % 2 == 0 else "B",
                "genus": f"genus{i // 8}",
                "cluster_70": f"cluster{i}",
            })
    atlas = tmp_path / "atlas.tsv"
    atlas.write_text("".join(f"c{i}\n" for i in range(n_atlas)))
    families = tmp_path / "families.tsv"
    with open(families, "w", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["cds_id", "primary_family_label"], delimiter="\t",
        )
        writer.writeheader()
        for i in range(n):
            writer.writerow({
                "cds_id": f"c{i}",
                "primary_family_label": "FA" if i % 2 == 0 else "FB",
            })

    reduce36 = _load("e2e_reduce36", "36_build_reduced_views.py")
    ablate37 = _load("e2e_ablate37", "37_build_ablated_views.py")
    retrieval08 = _load("e2e_retrieval08", "08_retrieval.py")
    summary38 = _load("e2e_summary38", "38_geometry_retrieval_summary.py")
    diagnostic43 = _load("e2e_diagnostic43", "43_pca_confounder_diagnostics.py")
    diamond42 = _load("e2e_diamond42", "42_diamond_family_ceiling.py")
    assert reduce36.main([
        "--features-dir", str(feature_dir), "--metadata", str(metadata),
        "--atlas-members", str(atlas), "--ranks", "20",
    ]) == 0
    assert np.allclose(
        np.load(feature_dir / "F7_pca20.npy"),
        np.load(feature_dir / "F7_pca20_varpres.npy"),
        equal_nan=True,
    )
    assert np.load(feature_dir / "F5_pca20.npy").shape == (n, 20)
    assert np.load(feature_dir / "F7_blockbalanced_pca20.npy").shape == (n, 20)
    primary_model = np.load(feature_dir / "F7_pca20.model.npz")
    assert "full_explained_variance_ratio" in primary_model
    assert ablate37.main([
        "--features-dir", str(feature_dir), "--metadata", str(metadata),
    ]) == 0
    per_query_paths = []
    for label in ("broad", "family"):
        per_query = tmp_path / f"{label}_per_query.tsv"
        metrics = tmp_path / f"{label}_metrics.tsv"
        argv = [
            "--fresh", "--paired-common-pool", "--views", "F7_pca20,BC3_aa",
            "--metadata", str(metadata), "--vectors", str(vectors),
            "--f2", str(feature_dir / "F2.npy"),
            "--features-dir", str(feature_dir),
            "--atlas-members", str(atlas),
            "--split-policy", "leave_genus", "--query-split", "query",
            "--identity", "hard", "--label-field", label,
            "--output", str(metrics), "--per-query-output", str(per_query),
        ]
        if label == "family":
            argv.extend(["--family-labels", str(families)])
        assert retrieval08.main(argv) == 0
        pq_rows = list(csv.DictReader(open(per_query), delimiter="\t"))
        assert len({row["atlas_set_sha256"] for row in pq_rows}) == 1
        paired_atlas_ids = Path(pq_rows[0]["atlas_ids_path"]).read_text().splitlines()
        assert "c0" not in paired_atlas_ids
        per_query_paths.append(per_query)
    report = tmp_path / "summary.md"
    assert summary38.main([
        "--per-query", str(per_query_paths[0]),
        "--per-query", str(per_query_paths[1]),
        "--metadata", str(metadata),
        "--output", str(report),
    ]) == 0
    sidecar = json.loads(report.with_suffix(".json").read_text())
    assert sidecar["primary_comparison_present"] is True
    assert sidecar["n_scored_primary_broad"] == 40
    assert sidecar["status"] == "underpowered"
    primary = sidecar["comparisons"]["F7_pca20__broad__hard"]
    assert primary["clustered_by_genome"]["n_genomes"] == 10
    assert primary["focus_attrition"]["n_zero"] == 0
    diagnostic_report = tmp_path / "pca_diagnostic.md"
    assert diagnostic43.main([
        "--metadata", str(metadata), "--vectors", str(vectors),
        "--features-dir", str(feature_dir), "--family-labels", str(families),
        "--view", "F7_pca20", "--output", str(diagnostic_report),
    ]) == 0
    diagnostic_sidecar = json.loads(
        diagnostic_report.with_suffix(".json").read_text()
    )
    assert diagnostic_sidecar["complete"] is True
    assert diagnostic_sidecar["variance_threshold_ranks"]["k80"] is not None

    fasta = tmp_path / "proteins.faa"
    fasta.write_text("".join(f">c{i}\nMAAAAA\n" for i in range(n)))
    fake_diamond = tmp_path / "diamond"
    fake_diamond.write_text("")
    real_run = diamond42.subprocess.run

    def fake_run(command, check=False, **kwargs):
        if command[0] == "git":
            return real_run(command, check=check, **kwargs)
        if "blastp" in command:
            out = Path(command[command.index("--out") + 1])
            lines = []
            for q in range(n_atlas, n):
                order = list(range(q % 2, n_atlas, 2))
                lines.extend(
                    f"c{q}\tc{atlas_i}\t{100 - rank}\n"
                    for rank, atlas_i in enumerate(order)
                )
            out.write_text("".join(lines))
        return None

    monkeypatch.setattr(diamond42, "_diamond_path", lambda explicit: fake_diamond)
    monkeypatch.setattr(diamond42.subprocess, "run", fake_run)
    diamond_report = tmp_path / "diamond.md"
    assert diamond42.main([
        "--metadata", str(metadata), "--protein-faa", str(fasta),
        "--atlas-members", str(atlas), "--family-labels", str(families),
        "--retrieval-per-query", str(per_query_paths[1]),
        "--g1-json", str(report.with_suffix(".json")),
        "--f7-view", "F7_pca20",
        "--diamond", str(fake_diamond), "--workdir", str(tmp_path / "diamond_work"),
        "--output", str(diamond_report),
    ]) == 0
    assert json.loads(diamond_report.with_suffix(".json").read_text())["complete"]
