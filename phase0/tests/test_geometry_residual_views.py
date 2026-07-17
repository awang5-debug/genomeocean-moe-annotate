"""Focused regression tests for Phase 1C geometry/residual methods."""

from __future__ import annotations

import csv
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


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, P0A / filename)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _metadata(path: Path, n: int, atlas_n: int, *, genomes: bool = False) -> None:
    fields = ["cds_id", "eligible", "split_leave_genus"]
    if genomes:
        fields.append("genome_id")
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        w.writeheader()
        for i in range(n):
            row = {
                "cds_id": f"c{i}",
                "eligible": "True",
                "split_leave_genus": "atlas" if i < atlas_n else "query",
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
    f7 = rng.normal(size=(n, 40)).astype(np.float32)
    f2 = rng.normal(size=(n, 96)).astype(np.float32)
    np.save(tmp_path / "F7.npy", f7)
    np.save(tmp_path / "F2.npy", f2)
    meta = tmp_path / "meta.tsv"
    _metadata(meta, n, 20)
    mod = _load("reduce36", "36_build_reduced_views.py")
    calls = []
    original = mod.pca_fit_atlas

    def counted(*args, **kwargs):
        calls.append(args[2])
        return original(*args, **kwargs)

    monkeypatch.setattr(mod, "pca_fit_atlas", counted)
    assert mod.main([
        "--features-dir", str(tmp_path), "--metadata", str(meta),
        "--ranks", "5,8",
    ]) == 0
    # One F7 rank-8 fit plus one F2 rank-20 fit; rank 5 is sliced from rank 8.
    assert calls == [8, 20]
    transformed = np.load(tmp_path / "F7_pca5.npy")
    model = np.load(tmp_path / "F7_pca5.model.npz")
    model8 = np.load(tmp_path / "F7_pca8.model.npz")
    reproduced = (f7 - model["mean"]) @ model["components"].T
    assert np.allclose(transformed, reproduced, atol=1e-5)
    assert np.allclose(model["components"], model8["components"][:5])
    assert len(model["fit_cds_ids"]) == 20
    assert str(model["fit_cds_ids_sha256"]) != ""


def test_moe_store_loads_clarified_ablation_names(tmp_path: Path) -> None:
    n = 8
    np.save(tmp_path / "F2.npy", np.ones((n, 96), np.float32))
    np.save(tmp_path / "F7.npy", np.ones((n, 812), np.float32))
    np.save(tmp_path / "F7_pca20.npy", np.ones((n, 20), np.float32))
    np.save(tmp_path / "F7_drop_F2_L0toL3.npy", np.ones((n, 812), np.float32))
    moe = MoEFeatures.load(tmp_path, n_rows=n)
    assert "F7_pca20" in moe.available_moe_views()
    assert "F7_drop_F2_L0toL3" in moe.available_moe_views()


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
    _metadata(meta, n, 15)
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
                          "1", "0.1", "0.5"])),
        dict(zip(fields, ["q3", "BC3_aa", "hard", "family", "random",
                          "1", "0.1", "0.5"])),
    ]
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)
    maps = mod._retrieval_maps(path, "F7", "BC3_aa", "hard")
    assert set(maps["F7"]) & set(maps["BC3_aa"]) == {"q1"}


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


def test_cluster_best_family_f1_and_shuffle_metric_name() -> None:
    mod = _load("diagnostic40", "40_routing_umap_leiden_report.py")
    clusters = np.array([0, 0, 1, 1])
    families = np.array(["A", "A", "B", "B"])
    assert mod.cluster_best_family_f1(clusters, families) == pytest.approx(1.0)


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
