"""Tests for Workstream A gap metric/label sensitivity (63) + 61 family path."""

from __future__ import annotations

import csv
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "phase0" / "p0a"))

_spec63 = importlib.util.spec_from_file_location(
    "gap_sens", ROOT / "phase0" / "p0a" / "63_gap_metric_label_sensitivity.py",
)
gap_sens = importlib.util.module_from_spec(_spec63)
assert _spec63.loader is not None
_spec63.loader.exec_module(gap_sens)

_spec61 = importlib.util.spec_from_file_location(
    "gap_61", ROOT / "phase0" / "p0a" / "61_gap_neighbors_to_predictions.py",
)
gap_61 = importlib.util.module_from_spec(_spec61)
assert _spec61.loader is not None
_spec61.loader.exec_module(gap_61)


def _write_tsv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    if not rows:
        path.write_text("")
        return
    fields = fields or list(rows[0].keys())
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        w.writeheader()
        w.writerows(rows)


def _mini_fixture(tmp: Path, *, family: bool = True, unequal_hit: bool = False):
    """Two genomes × four strata; MoE beats on moe_only only under broad/hit."""
    gap_ids = []
    meta = []
    sealed = []
    moe_pq = []
    bc3_pq = []
    fam_moe = []
    fam_bc3 = []

    # Neighbor atlas CDS used for MV
    atlas = []
    for i in range(10):
        atlas.append({
            "cds_id": f"nbr_e_{i}", "genome_id": "atlas",
            "broad_label": "enzyme", "primary_family_label": "PF_E",
        })
        atlas.append({
            "cds_id": f"nbr_t_{i}", "genome_id": "atlas",
            "broad_label": "transporter", "primary_family_label": "PF_T",
        })
    meta.extend(atlas)
    nbr_e = ";".join(f"nbr_e_{i}" for i in range(10))
    nbr_t = ";".join(f"nbr_t_{i}" for i in range(10))

    for g, prefix in (("gA", "a"), ("gB", "b")):
        for stratum, moe_ok, bc3_ok in (
            ("moe", True, False),
            ("neither", False, False),
            ("comp", False, True),
            ("both", True, True),
        ):
            for j in range(3):
                qid = f"{prefix}_{stratum}_{j}"
                gap_ids.append({"cds_id": qid})
                meta.append({
                    "cds_id": qid, "genome_id": g,
                    "broad_label": "enzyme",
                    "primary_family_label": "PF_E" if family else "",
                })
                # Sealed broad preds
                sealed.append({
                    "method": "MoE_gap", "is_gap": "1", "query_cds_id": qid,
                    "genome_id": g, "true_broad_label": "enzyme",
                    "predicted_broad_label": "enzyme" if moe_ok else "transporter",
                    "abstain": "0",
                })
                sealed.append({
                    "method": "BC3_aa", "is_gap": "1", "query_cds_id": qid,
                    "genome_id": g, "true_broad_label": "enzyme",
                    "predicted_broad_label": "enzyme" if bc3_ok else "transporter",
                    "abstain": "0",
                })
                moe_nbr = nbr_e if moe_ok else nbr_t
                bc3_nbr = nbr_e if bc3_ok else nbr_t
                hit_m = "1" if moe_ok else "0"
                hit_c = "1" if bc3_ok else "0"
                if unequal_hit and stratum == "moe" and j == 0 and prefix == "a":
                    # drop hit for one MoE row → unequal evaluable if we skip
                    pass
                moe_pq.append({
                    "query_cds_id": qid, "feature_view": "F7_pca20",
                    "topk_neighbor_cds_ids": moe_nbr,
                    "hit_at_10": hit_m,
                    "precision_at_10": "0.8" if moe_ok else "0.1",
                })
                bc3_pq.append({
                    "query_cds_id": qid, "feature_view": "BC3_aa",
                    "topk_neighbor_cds_ids": bc3_nbr,
                    "hit_at_10": hit_c if not (unequal_hit and stratum == "moe" and j == 0 and prefix == "a") else "",
                    "precision_at_10": "0.8" if bc3_ok else "0.1",
                })
                # Family neighbors: invert MoE success so family MoE-only ≠ broad
                fam_moe_ok = not moe_ok
                fam_bc3_ok = bc3_ok
                fam_moe.append({
                    "query_cds_id": qid, "feature_view": "F7_pca20",
                    "topk_neighbor_cds_ids": nbr_e if fam_moe_ok else nbr_t,
                    "label_field": "family",
                })
                fam_bc3.append({
                    "query_cds_id": qid, "feature_view": "BC3_aa",
                    "topk_neighbor_cds_ids": nbr_e if fam_bc3_ok else nbr_t,
                    "label_field": "family",
                })

    paths = {
        "gap": tmp / "gap_ids.tsv",
        "meta": tmp / "meta.tsv",
        "sealed": tmp / "sealed.tsv",
        "moe_pq": tmp / "moe_pq.tsv",
        "bc3_pq": tmp / "bc3_pq.tsv",
        "fam_moe": tmp / "fam_moe.tsv",
        "fam_bc3": tmp / "fam_bc3.tsv",
    }
    _write_tsv(paths["gap"], gap_ids)
    _write_tsv(paths["meta"], meta)
    _write_tsv(paths["sealed"], sealed)
    _write_tsv(paths["moe_pq"], moe_pq)
    _write_tsv(paths["bc3_pq"], bc3_pq)
    _write_tsv(paths["fam_moe"], fam_moe)
    _write_tsv(paths["fam_bc3"], fam_bc3)
    return paths


def test_strata_and_beats_rule_complete_run():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        paths = _mini_fixture(tmp, family=True)
        out = gap_sens.run(
            gap_ids_path=str(paths["gap"]),
            sealed_predictions=str(paths["sealed"]),
            moe_per_query=str(paths["moe_pq"]),
            bc3_per_query=str(paths["bc3_pq"]),
            metadata=str(paths["meta"]),
            family_labels=None,
            family_mode="family_retrieval",
            moe_family_per_query=str(paths["fam_moe"]),
            bc3_family_per_query=str(paths["fam_bc3"]),
            moe_view="F7_pca20",
            bc3_view="BC3_aa",
        )
        assert out["status"] == "ok"
        broad = out["definitions"]["broad_mv_k10"]
        assert broad["counts"]["moe_only"] == 6  # 2 genomes × 3
        assert broad["counts"]["comp_only"] == 6
        assert broad["counts"]["both"] == 6
        assert broad["counts"]["neither"] == 6
        g = broad["gate"]
        assert g["wording"] == "does_not_beat_bc3"
        assert g["beats_bc3"] is False
        # Δ should be near 0 (symmetric help/harm)
        assert abs(g["genome_mean_delta"]) < 1e-9
        assert "hit_at_10" in out["definitions"]
        assert "precision_at_10_ge_0.5" in out["definitions"]
        assert "family_mv_k10" in out["definitions"]
        # Family MoE-only inverted → low Jaccard vs broad
        j = out["rescue_overlap"]["broad_mv_k10_vs_family_mv_k10"]["jaccard"]
        assert j is not None and j < 0.5
        assert out["rescue_overlap"]["broad_mv_k10_vs_family_mv_k10"][
            "broad_conditional_niche_language"
        ] is True


def test_jaccard_broad_conditional_threshold():
    a = {"q1", "q2", "q3"}
    b = {"q3"}
    j = gap_sens.jaccard(a, b)
    assert abs(j - 1 / 3) < 1e-9
    assert j < gap_sens.JACCARD_BROAD_CONDITIONAL


def test_sealed_broad_replicate_agree():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        paths = _mini_fixture(tmp)
        out = gap_sens.run(
            gap_ids_path=str(paths["gap"]),
            sealed_predictions=str(paths["sealed"]),
            moe_per_query=str(paths["moe_pq"]),
            bc3_per_query=str(paths["bc3_pq"]),
            metadata=str(paths["meta"]),
            family_labels=None,
            family_mode="family_retrieval",
            moe_family_per_query=str(paths["fam_moe"]),
            bc3_family_per_query=str(paths["fam_bc3"]),
            moe_view="F7_pca20",
            bc3_view="BC3_aa",
        )
        rep = out["replicate_check_broad_mv"]
        assert rep["n_disagree"] == 0
        assert rep["n_agree"] > 0
        assert rep["status"] == "ok"


def test_family_missing_incomplete_cannot_strengthen_fail():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        paths = _mini_fixture(tmp, family=False)
        out = gap_sens.run(
            gap_ids_path=str(paths["gap"]),
            sealed_predictions=str(paths["sealed"]),
            moe_per_query=str(paths["moe_pq"]),
            bc3_per_query=str(paths["bc3_pq"]),
            metadata=str(paths["meta"]),
            family_labels=None,
            family_mode="family_retrieval",
            moe_family_per_query=None,
            bc3_family_per_query=None,
            moe_view="F7_pca20",
            bc3_view="BC3_aa",
        )
        assert out["status"] == "incomplete"
        assert out["strengthen_sealed_fail_allowed"] is False
        fam = out["definitions"]["family_mv_k10"]
        assert fam["status"] == "incomplete"
        assert fam["reason"] == "family_per_query_missing"


def test_on_broad_neighbors_rename_id():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        paths = _mini_fixture(tmp, family=True)
        out = gap_sens.run(
            gap_ids_path=str(paths["gap"]),
            sealed_predictions=str(paths["sealed"]),
            moe_per_query=str(paths["moe_pq"]),
            bc3_per_query=str(paths["bc3_pq"]),
            metadata=str(paths["meta"]),
            family_labels=None,
            family_mode="on_broad_neighbors",
            moe_family_per_query=None,
            bc3_family_per_query=None,
            moe_view="F7_pca20",
            bc3_view="BC3_aa",
        )
        assert "family_mv_k10_on_broad_neighbors" in out["definitions"]
        assert "family_mv_k10" not in out["definitions"]
        claim = out["definitions"]["family_mv_k10_on_broad_neighbors"]["claim_language"]
        assert "not family retrieval" in claim


def test_unequal_n_evaluable_flags_incomplete():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        paths = _mini_fixture(tmp, family=True, unequal_hit=True)
        out = gap_sens.run(
            gap_ids_path=str(paths["gap"]),
            sealed_predictions=str(paths["sealed"]),
            moe_per_query=str(paths["moe_pq"]),
            bc3_per_query=str(paths["bc3_pq"]),
            metadata=str(paths["meta"]),
            family_labels=None,
            family_mode="family_retrieval",
            moe_family_per_query=str(paths["fam_moe"]),
            bc3_family_per_query=str(paths["fam_bc3"]),
            moe_view="F7_pca20",
            bc3_view="BC3_aa",
        )
        # hit missing on one side → fewer hit pairs than broad
        assert "unequal_n_evaluable_across_defs" in out["incomplete_reasons"]
        assert out["strengthen_sealed_fail_allowed"] is False


def test_61_family_writes_separate_columns():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        meta = tmp / "meta.tsv"
        pq = tmp / "pq.tsv"
        out = tmp / "pred.tsv"
        _write_tsv(meta, [
            {"cds_id": "q1", "genome_id": "g1", "broad_label": "enzyme",
             "primary_family_label": "PF_A"},
            {"cds_id": "n0", "genome_id": "a", "broad_label": "enzyme",
             "primary_family_label": "PF_A"},
            {"cds_id": "n1", "genome_id": "a", "broad_label": "enzyme",
             "primary_family_label": "PF_A"},
        ])
        # need 10 labeled neighbors for non-abstain
        nbrs = []
        meta_rows = [
            {"cds_id": "q1", "genome_id": "g1", "broad_label": "enzyme",
             "primary_family_label": "PF_A"},
        ]
        for i in range(10):
            cid = f"n{i}"
            meta_rows.append({
                "cds_id": cid, "genome_id": "a", "broad_label": "enzyme",
                "primary_family_label": "PF_A",
            })
            nbrs.append(cid)
        _write_tsv(meta, meta_rows)
        _write_tsv(pq, [{
            "query_cds_id": "q1", "feature_view": "F7_pca20",
            "topk_neighbor_cds_ids": ";".join(nbrs),
        }])
        rc = gap_61.main([
            "--per-query", str(pq),
            "--metadata", str(meta),
            "--method", "MoE_gap_family",
            "--label-field", "family",
            "--output", str(out),
        ])
        assert rc == 0
        rows = list(csv.DictReader(open(out), delimiter="\t"))
        assert rows[0]["label_field"] == "family"
        assert rows[0]["predicted_family_label"] == "PF_A"
        assert rows[0]["predicted_broad_label"] == ""
        assert rows[0]["true_family_label"] == "PF_A"


def test_cli_writes_json_md():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        paths = _mini_fixture(tmp)
        out_json = tmp / "out.json"
        out_md = tmp / "out.md"
        rc = gap_sens.main([
            "--gap-ids", str(paths["gap"]),
            "--sealed-broad-predictions", str(paths["sealed"]),
            "--moe-per-query", str(paths["moe_pq"]),
            "--bc3-per-query", str(paths["bc3_pq"]),
            "--metadata", str(paths["meta"]),
            "--family-mode", "family_retrieval",
            "--moe-family-per-query", str(paths["fam_moe"]),
            "--bc3-family-per-query", str(paths["fam_bc3"]),
            "--out-json", str(out_json),
            "--out-md", str(out_md),
            "--sync-team-reviews", "",
        ])
        assert rc == 0
        payload = json.loads(out_json.read_text())
        assert payload["status"] == "ok"
        assert "does not beat" in out_md.read_text().lower() or "does_not_beat" in out_md.read_text()
