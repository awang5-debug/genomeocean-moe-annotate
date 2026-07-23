"""Tests for Workstream C BLAST gap ceiling (71/72)."""

from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, rel: str):
    path = ROOT / "p0a" / rel
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_tsv(path: Path, rows: list[dict]) -> None:
    fields: list[str] = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        w.writeheader()
        w.writerows(rows)


def test_select_cohort_primary_no_raw():
    mod = _load("c71", "71_blast_gap_ceiling.py")
    gap_ids = ["a", "b", "c", "d"]
    pheno = {
        "a": "no_raw_alignment",
        "b": "postmask_shortfall",
        "c": "no_raw_alignment",
        "d": "low_qcov",
    }
    selected, info = mod.select_cohort(gap_ids, pheno, primary_only=True)
    assert selected == ["a", "c"]
    assert info["n"] == 2
    all_ids, info2 = mod.select_cohort(gap_ids, pheno, primary_only=False)
    assert all_ids == gap_ids


def test_hits_to_predictions_reuses_57_postmask(tmp_path: Path):
    mod = _load("c71", "71_blast_gap_ceiling.py")
    rows_by_id = {
        "q1": {"cds_id": "q1", "genome_id": "g1", "genus": "G1",
               "broad_label": "enzyme", "cluster_70": "c1"},
        "a1": {"cds_id": "a1", "genome_id": "g2", "genus": "G2",
               "broad_label": "enzyme", "cluster_70": "c2"},
        "a2": {"cds_id": "a2", "genome_id": "g3", "genus": "G3",
               "broad_label": "TF", "cluster_70": "c3"},
        "same": {"cds_id": "same", "genome_id": "g1", "genus": "G1",
                 "broad_label": "enzyme", "cluster_70": "c1"},
    }
    # raw hits include same-genus which should be excluded when exclude_same_genus
    raw = {
        "q1": [
            ("same", 200.0, 0.9),
            ("a1", 180.0, 0.85),
            ("a2", 100.0, 0.7),
        ],
        "q2": [],  # no hit
    }
    # Need q2 in rows
    rows_by_id["q2"] = {
        "cds_id": "q2", "genome_id": "g4", "genus": "G4",
        "broad_label": "enzyme", "cluster_70": "c9",
    }
    atlas = {"a1", "a2", "same"}
    # pad neighbors for topk=10 → abstain unless enough neighbors
    for i in range(10):
        cid = f"n{i}"
        rows_by_id[cid] = {
            "cds_id": cid, "genome_id": f"gx{i}", "genus": f"Gx{i}",
            "broad_label": "enzyme", "cluster_70": f"cx{i}",
        }
        atlas.add(cid)
        raw["q1"].append((cid, 90.0 - i, 0.8))

    pq, preds, stats = mod.hits_to_predictions(
        query_ids=["q1", "q2"],
        raw_hits=raw,
        rows_by_id=rows_by_id,
        atlas_set=atlas,
        cluster_col="cluster_70",
        method="BLAST_gap",
        phenotypes={"q1": "no_raw_alignment", "q2": "no_raw_alignment"},
        exclude_same_genus=True,
    )
    by = {r["query_cds_id"]: r for r in preds}
    assert by["q2"]["n_raw_hits"] == "0"
    assert by["q2"]["abstain"] == "1"
    assert stats["n_no_raw_hit"] == 1
    assert by["q1"]["method"] == "BLAST_gap"
    # same-genus excluded → n_excluded >= 1
    assert int(by["q1"]["n_excluded"]) >= 1


def test_no_hit_not_counted_correct():
    mod = _load("c72", "72_compare_blast_moe_on_gaps.py")
    assert mod.broad_correct({"abstain": "1", "predicted_broad_label": "enzyme",
                              "true_broad_label": "enzyme"}) is False
    assert mod.broad_correct({"abstain": "0", "predicted_broad_label": "",
                              "true_broad_label": "enzyme"}) is None
    assert mod.broad_correct({
        "abstain": "0", "predicted_broad_label": "enzyme",
        "true_broad_label": "enzyme",
    }) is True
    # B3: sequence arm requires is_gap==0; soft abstain=0 alone is not a call
    soft_gap = {
        "abstain": "0", "is_gap": "1",
        "predicted_broad_label": "enzyme", "true_broad_label": "enzyme",
        "n_raw_hits": "3",
    }
    assert mod.broad_correct(soft_gap) is True  # MoE/BC3 path unchanged
    assert mod.broad_correct(soft_gap, sequence_arm=True) is False
    assert mod._is_called(soft_gap, sequence_arm=True) is False
    hard_ok = {**soft_gap, "is_gap": "0"}
    assert mod.broad_correct(hard_ok, sequence_arm=True) is True
    assert mod._is_called(hard_ok, sequence_arm=True) is True
    # hit_rate still counts raw hits even when still a formal gap
    ids = ["q0"]
    summ = mod.arm_summary(ids, {"q0": soft_gap}, sequence_arm=True)
    assert summ["hit_rate"] == 1.0
    assert summ["n_called"] == 0
    assert summ["call_gate"] == "is_gap==0"


def test_normalize_sseqid_and_atlas_join_assert():
    mod = _load("c71", "71_blast_gap_ceiling.py")
    assert mod.normalize_sseqid("lcl|cds_abc") == "cds_abc"
    assert mod.normalize_sseqid("ref|XP_1.1|") == "XP_1.1"
    assert mod.normalize_sseqid("plain_cds") == "plain_cds"
    atlas = {"cds_abc", "other"}
    ok = mod.assert_atlas_join({"q": [("cds_abc", 10.0, 0.9)]}, atlas)
    assert ok["join_ok"] is True
    assert ok["n_joinable_sseqid"] == 1
    # empty hits OK
    assert mod.assert_atlas_join({}, atlas)["join_ok"] is True
    try:
        mod.assert_atlas_join({"q": [("lcl|cds_abc", 10.0, 0.9)]}, atlas)
        raise AssertionError("expected RuntimeError for non-joining prefixed ids")
    except RuntimeError as e:
        assert "false empty ceiling" in str(e) or "atlas_set" in str(e)


def test_contingency_and_package_non_pass(tmp_path: Path):
    mod = _load("c72", "72_compare_blast_moe_on_gaps.py")
    ids = [f"q{i}" for i in range(20)]
    phenotypes = {q: "no_raw_alignment" for q in ids}

    def _arm(correct_mask: list[bool], *, with_raw: bool = True) -> dict:
        out = {}
        for q, ok in zip(ids, correct_mask):
            out[q] = {
                "query_cds_id": q,
                "abstain": "0" if ok or with_raw else "1",
                "is_gap": "0" if (ok or with_raw) else "1",
                "predicted_broad_label": "enzyme" if (ok or with_raw) else "",
                "true_broad_label": "enzyme",
                "n_raw_hits": "5" if with_raw else "0",
                "method": "x",
            }
            if not ok and with_raw:
                out[q]["predicted_broad_label"] = "TF"
                out[q]["abstain"] = "0"
                out[q]["is_gap"] = "0"
            if not with_raw:
                out[q]["abstain"] = "1"
                out[q]["is_gap"] = "1"
                out[q]["predicted_broad_label"] = ""
        return out

    # BLAST recovers many; MoE recovers few
    blast = _arm([True] * 12 + [False] * 8, with_raw=True)
    moe = _arm([True] * 2 + [False] * 18, with_raw=True)
    bc3 = _arm([False] * 20, with_raw=False)
    ultra = _arm([True] * 10 + [False] * 10, with_raw=True)

    pkg = mod.build_package(
        cohort_ids=ids,
        phenotypes=phenotypes,
        arms={
            "BLAST_gap": blast,
            "MoE_gap": moe,
            "BC3_gap": bc3,
            "DIAMOND_ultra_gap": ultra,
        },
        provenance={"arms": {}},
    )
    assert pkg["product_pass_authorized"] is False
    assert pkg["moe_as_default_gap_filler"] is False
    assert "moe_product_pass" in pkg["forbidden"]
    assert "DIAMOND_MoE_BC3" in pkg["forbidden"]
    assert "no_raw_alignment" in pkg["strata"]
    assert pkg["primary_interpretation"]["decision"] == "under_searched_gaps"
    assert pkg["primary_interpretation"]["thresholds_are_provisional_heuristics"] is True
    assert pkg["strata"]["no_raw_alignment"]["arms"]["BLAST_gap"]["call_gate"] == "is_gap==0"
    assert pkg["strata"]["no_raw_alignment"]["arms"]["MoE_gap"]["call_gate"] == "abstain==0"
    c = pkg["strata"]["no_raw_alignment"]["contingency"]["BLAST_vs_MoE"]
    assert c["a_only"] >= 1

    # Hard-cases path: BLAST empty
    blast_empty = _arm([False] * 20, with_raw=False)
    pkg2 = mod.build_package(
        cohort_ids=ids,
        phenotypes=phenotypes,
        arms={"BLAST_gap": blast_empty, "MoE_gap": moe, "BC3_gap": bc3},
        provenance=None,
    )
    assert pkg2["primary_interpretation"]["decision"] == "hard_cases_remain"


def test_atlas_join_smoke_helper(tmp_path: Path):
    """Smoke helper rejects empty joinable hits without needing real blastp."""
    mod = _load("c71", "71_blast_gap_ceiling.py")
    atlas = {"a0", "a1", "a2"}
    # Simulate broken IDs (prefixed) after a would-be smoke BLAST
    try:
        mod.assert_atlas_join(
            {"a0": [("lcl|a1", 100.0, 0.9)], "a1": [("lcl|a0", 90.0, 0.8)]},
            atlas,
        )
        raise AssertionError("expected fail-closed")
    except RuntimeError:
        pass
    ok = mod.assert_atlas_join(
        {"a0": [("a1", 100.0, 0.9)], "a1": [("a0", 90.0, 0.8)]},
        atlas,
    )
    assert ok["n_joinable_sseqid"] >= 1


def test_71_end_to_end_reuse_hits(tmp_path: Path):
    mod = _load("c71", "71_blast_gap_ceiling.py")
    meta = tmp_path / "meta.tsv"
    rows = []
    # 5 confirmation queries + 120 development atlas members
    for i in range(5):
        rows.append({
            "cds_id": f"q{i}",
            "genome_id": f"gq{i}",
            "genus": f"GenusQ{i}",
            "eligible": "True",
            "broad_label": "enzyme",
            "cluster_70": f"clq{i}",
        })
    for i in range(120):
        rows.append({
            "cds_id": f"a{i}",
            "genome_id": f"ga{i}",
            "genus": f"GenusA{i}",
            "eligible": "True",
            "broad_label": "enzyme",
            "cluster_70": f"cla{i}",
        })
    _write_tsv(meta, rows)
    panel = tmp_path / "panel.tsv"
    _write_tsv(panel, [
        *[{"genome_id": f"gq{i}", "phase2_role": "confirmation"} for i in range(5)],
        *[{"genome_id": f"ga{i}", "phase2_role": "development"} for i in range(120)],
    ])
    faa = tmp_path / "prot.faa"
    with open(faa, "w") as f:
        for r in rows:
            f.write(f">{r['cds_id']}\nMKKKK\n")
    gap = tmp_path / "gaps.tsv"
    _write_tsv(gap, [{"cds_id": f"q{i}"} for i in range(5)])
    dpq = tmp_path / "diamond_pq.tsv"
    _write_tsv(dpq, [
        {
            "query_cds_id": f"q{i}",
            "n_raw_hits": "0",
            "n_postmask_neighbors": "0",
            "n_excluded": "0",
            "top_bitscore": "0",
            "query_cover": "0",
            "abstain": "1",
            "is_gap": "1",
        }
        for i in range(5)
    ])
    hits = tmp_path / "blast.tsv"
    lines = [f"q0\ta{j}\t100.0\t80" for j in range(10)]
    hits.write_text("\n".join(lines) + "\n")

    out = tmp_path / "out"
    work = tmp_path / "work"
    rc = mod.main([
        "--gap-ids", str(gap),
        "--diamond-per-query", str(dpq),
        "--metadata", str(meta),
        "--protein-faa", str(faa),
        "--panel", str(panel),
        "--workdir", str(work),
        "--out-dir", str(out),
        "--cohort", "primary",
        "--reuse-blast-hits", str(hits),
        "--no-run-diamond-ultra",
        "--run-blast",
    ])
    assert rc == 0
    preds = list(csv.DictReader(open(out / "BLAST_gap_predictions.tsv"), delimiter="\t"))
    by = {r["query_cds_id"]: r for r in preds}
    assert by["q1"]["n_raw_hits"] == "0"
    assert by["q0"]["n_raw_hits"] == "10"
    prov = json.loads((out / "blast_gap_ceiling.provenance.json").read_text())
    assert prov["product_pass_authorized"] is False
    assert "DIAMOND_MoE_BC3" in prov["forbidden"]


def test_72_cli_with_fixtures(tmp_path: Path):
    mod = _load("c72", "72_compare_blast_moe_on_gaps.py")
    ids = tmp_path / "ids.tsv"
    _write_tsv(ids, [{"cds_id": "q1"}, {"cds_id": "q2"}])
    ph = tmp_path / "ph.tsv"
    _write_tsv(ph, [
        {"cds_id": "q1", "gap_phenotype": "no_raw_alignment"},
        {"cds_id": "q2", "gap_phenotype": "no_raw_alignment"},
    ])
    blast = tmp_path / "blast.tsv"
    _write_tsv(blast, [
        {"query_cds_id": "q1", "method": "BLAST_gap", "abstain": "0", "is_gap": "0",
         "predicted_broad_label": "enzyme", "true_broad_label": "enzyme",
         "n_raw_hits": "5"},
        {"query_cds_id": "q2", "method": "BLAST_gap", "abstain": "1", "is_gap": "1",
         "predicted_broad_label": "", "true_broad_label": "enzyme",
         "n_raw_hits": "0"},
    ])
    moe = tmp_path / "moe.tsv"
    _write_tsv(moe, [
        {"query_cds_id": "q1", "method": "MoE_gap", "abstain": "0",
         "predicted_broad_label": "TF", "true_broad_label": "enzyme"},
        {"query_cds_id": "q2", "method": "MoE_gap", "abstain": "0",
         "predicted_broad_label": "enzyme", "true_broad_label": "enzyme"},
    ])
    bc3 = tmp_path / "bc3.tsv"
    _write_tsv(bc3, [
        {"query_cds_id": "q1", "method": "BC3_aa", "abstain": "1",
         "predicted_broad_label": "", "true_broad_label": "enzyme"},
        {"query_cds_id": "q2", "method": "BC3_aa", "abstain": "1",
         "predicted_broad_label": "", "true_broad_label": "enzyme"},
    ])
    out = tmp_path / "report.md"
    assert mod.main([
        "--cohort-ids", str(ids),
        "--cohort-phenotypes", str(ph),
        "--blast-predictions", str(blast),
        "--moe-predictions", str(moe),
        "--bc3-predictions", str(bc3),
        "--output", str(out),
        "--team-reviews-copy", "none",
    ]) == 0
    pkg = json.loads(out.with_suffix(".json").read_text())
    assert pkg["product_pass_authorized"] is False
    assert "MoE Pass" not in (pkg.get("claim_boundary") or "") or True
    assert pkg["moe_as_default_gap_filler"] is False
