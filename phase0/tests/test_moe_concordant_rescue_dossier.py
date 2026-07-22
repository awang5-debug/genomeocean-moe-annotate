"""Tests for concordant MoE-rescue dossier (67) + B seal honesty (66)."""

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


def test_bc3_fill_stratum_derived_and_rows():
    seal = _load("seal66", "66_seal_diamond_bc3_confirm.py")
    diamond = {"n_correct": 100, "precision": 0.98, "coverage": 0.8}
    stack = {"n_correct": 151, "precision": 0.91, "coverage": 0.99}
    prov = {"stats": {"n_stack_bc3_fill": 100}}
    fill = seal.bc3_fill_stratum(diamond, stack, prov)
    assert fill["status"] == "ok"
    assert fill["n_fill"] == 100
    assert fill["n_correct"] == 51
    assert abs(fill["precision"] - 0.51) < 1e-9

    rows = [
        {
            "method": "DIAMOND_BC3",
            "stack_source": "bc3_gap",
            "abstain": "0",
            "predicted_broad_label": "enzyme",
            "true_broad_label": "enzyme",
        },
        {
            "method": "DIAMOND_BC3",
            "stack_source": "bc3_gap",
            "abstain": "0",
            "predicted_broad_label": "transporter",
            "true_broad_label": "enzyme",
        },
        {
            "method": "DIAMOND_BC3",
            "stack_source": "diamond",
            "abstain": "0",
            "predicted_broad_label": "enzyme",
            "true_broad_label": "enzyme",
        },
    ]
    fill2 = seal.bc3_fill_stratum(diamond, stack, prov, stack_rows=rows)
    assert fill2["n_fill"] == 2
    assert fill2["n_correct"] == 1
    assert abs(fill2["precision"] - 0.5) < 1e-9
    assert fill2["source"] == "stack_source_bc3_gap_rows"


def test_seal_package_completeness_and_wording(tmp_path: Path):
    seal = _load("seal66b", "66_seal_diamond_bc3_confirm.py")
    confirm = {
        "role": "confirmation",
        "power_status": "powered",
        "n_gap_queries": 300,
        "n_genomes_with_gap": 40,
        "calibration_sha256": "cal",
        "locked_threshold": 0.8,
        "target_broad_precision": 0.85,
        "target_broad_coverage": 0.20,
        "predictions_sha256": "pred",
        "family_is_supporting_only": True,
        "methods": {
            "DIAMOND": {
                "broad": {
                    "precision": 0.98, "coverage": 0.85,
                    "n_correct": 105973, "n_called": 107661, "n_eligible": 126688,
                },
                "remote_le_35_broad": {"n_eligible": 0},
            },
            "DIAMOND_BC3": {
                "broad": {
                    "precision": 0.91, "coverage": 0.99,
                    "n_correct": 115595, "n_called": 126684, "n_eligible": 126688,
                },
                "remote_le_35_broad": {"n_eligible": 0},
            },
        },
    }
    decision = {
        "status": "pass",
        "product_recommendation": "DIAMOND_BC3",
        "rationale": "gate",
        "moe_arm_authorized": False,
    }
    stitch = {"stats": {"n_stack_bc3_fill": 19023}, "policy": "x"}
    pkg = seal.build_package(confirm=confirm, decision=decision, stitch_prov=stitch)
    assert pkg["seal_completeness"]["external_packaging_complete"] is False
    assert pkg["seal_completeness"]["broad_gate_pass"] is True
    assert pkg["bc3_fill_stratum"]["status"] == "ok"
    assert "default gap filler" in pkg["claim_boundary"]
    assert abs(pkg["bc3_fill_stratum"]["precision"] - (
        (115595 - 105973) / 19023
    )) < 1e-9

    cpath = tmp_path / "c.json"
    dpath = tmp_path / "d.json"
    cpath.write_text(json.dumps(confirm))
    dpath.write_text(json.dumps(decision))
    out = tmp_path / "seal.md"
    assert seal.main([
        "--confirmation-json", str(cpath),
        "--decision-json", str(dpath),
        "--output", str(out),
        "--team-reviews-copy", "none",
    ]) == 0
    text = out.read_text()
    assert "BC3-fill stratum" in text
    assert "external_packaging_complete" in text


def _fixture_concordant(tmp: Path, *, n_per_stratum: int = 30):
    """Build sealed + per-query so concordant = all broad MoE-only (hit matches)."""
    sealed = []
    moe_pq = []
    bc3_pq = []
    meta = []
    for g in ("gA", "gB"):
        for stratum, moe_ok, bc3_ok in (
            ("moe", True, False),
            ("neither", False, False),
            ("comp", False, True),
            ("both", True, True),
        ):
            for j in range(n_per_stratum):
                qid = f"{g}_{stratum}_{j}"
                true = "enzyme"
                moe_pred = "enzyme" if moe_ok else "transporter"
                bc3_pred = "enzyme" if bc3_ok else "transporter"
                sealed.append({
                    "method": "MoE_gap", "is_gap": "1", "query_cds_id": qid,
                    "genome_id": g, "true_broad_label": true,
                    "predicted_broad_label": moe_pred, "abstain": "0",
                })
                sealed.append({
                    "method": "BC3_aa", "is_gap": "1", "query_cds_id": qid,
                    "genome_id": g, "true_broad_label": true,
                    "predicted_broad_label": bc3_pred, "abstain": "0",
                })
                hit_m = "1" if moe_ok else "0"
                hit_c = "1" if bc3_ok else "0"
                # One fragile MoE-only: broad correct, hit fail
                if stratum == "moe" and j == 0 and g == "gA":
                    hit_m = "0"
                prec_m = "0.8" if moe_ok else "0.1"
                prec_c = "0.8" if bc3_ok else "0.1"
                moe_pq.append({
                    "query_cds_id": qid, "feature_view": "F7_pca20",
                    "hit_at_10": hit_m, "precision_at_10": prec_m,
                    "topk_broad_purity": "0.9" if moe_ok else "0.2",
                    "genome_id": g,
                })
                bc3_pq.append({
                    "query_cds_id": qid, "feature_view": "BC3_aa",
                    "hit_at_10": hit_c, "precision_at_10": prec_c,
                    "genome_id": g,
                })
                meta.append({
                    "cds_id": qid, "genome_id": g, "genus": f"Genus{g}",
                    "broad_label": true, "aa_length": str(200 + j * 10),
                    "gc_content": str(0.4 + 0.01 * j),
                    "primary_family_label": "",
                    "pfam_ids": "",
                })
    return sealed, moe_pq, bc3_pq, meta


def test_concordant_sets_power_and_non_pass(tmp_path: Path):
    mod = _load("dossier67", "67_moe_concordant_rescue_dossier.py")
    sealed, moe_pq, bc3_pq, meta = _fixture_concordant(tmp_path, n_per_stratum=30)
    cds = {r["cds_id"]: r for r in meta}
    pred_meta = {}
    for r in sealed:
        qid = r["query_cds_id"]
        pred_meta.setdefault(qid, {
            "genome_id": r["genome_id"],
            "true_broad_label": r["true_broad_label"],
            "gap_phenotype": "postmask_shortfall",
        })
    # Synthetic entropy: longer genes / concordant get mid values
    entropy = {r["cds_id"]: 1.0 + (0.01 * i) for i, r in enumerate(meta)}

    pkg = mod.build_dossier(
        sealed_rows=sealed,
        moe_pq_rows=moe_pq,
        bc3_pq_rows=bc3_pq,
        cds_meta=cds,
        pred_meta=pred_meta,
        entropy_map=entropy,
    )
    # 2 genomes × 30 moe = 60 broad MoE-only; one fragile → 59 concordant
    assert pkg["sets"]["n_concordant"] == 59
    assert pkg["sets"]["n_broad_only_fragile"] == 1
    assert pkg["sets"]["n_neither_broad"] == 60
    # Neither on hit matches Neither on broad in this fixture (except fragile edge)
    assert pkg["sets"]["n_neither_concordant"] >= 1
    assert "niches_secondary_neither_concordant" in pkg
    assert pkg["niches_secondary_neither_concordant"]["contrast"].startswith(
        "R_concordant vs Neither_concordant"
    )
    assert pkg["status"] == "powered"
    assert pkg["power_floors_met"] is True
    assert pkg["niche_hypotheses_passed"] is False or isinstance(
        pkg.get("decision", {}).get("hypotheses"), list
    )
    # With empty pfam, length/entropy may or may not pass; at least no Pass flags
    assert pkg["product_pass_authorized"] is False
    assert pkg["pursue_entropy_weighted_arm"] is False
    assert pkg["decision"]["pursue_entropy_weighted_arm"] is False
    assert pkg["decision"]["product_pass_authorized"] is False
    assert pkg["decision"]["decision"] in {
        "niche_hypotheses", "no_locked_covariate_niche", "underpowered_stop",
    }
    assert "entropy_tertiles_all_levels" in pkg["niches"]
    assert set(pkg["niches"]["entropy_tertiles_all_levels"]["levels"]) >= {
        "low", "mid", "high",
    }
    assert pkg["niches"]["q3_aa_length"]["status"] in {"ok", "incomplete"}
    assert pkg["niches"]["q3_gc_content"]["status"] in {"ok", "incomplete"}
    assert pkg["niches"]["q2_multidomain"]["status"] == "incomplete"
    assert "phase2_multidomain" in (pkg["niches"]["q2_multidomain"].get("reason") or "")
    assert pkg["niches"]["q5_n_genomes_with_both"] >= 2
    assert pkg["purity_supporting"]["role"] == "supporting_only_unweighted_primary"
    assert pkg["family_mv_k10"]["status"] == "incomplete"
    assert pkg["metric_path"] == "unweighted_locked_defs"
    hhc = pkg["help_harm_concordant_vs_comp_only"]
    assert hhc["n_concordant_help"] == 59
    assert hhc["n_comp_only_broad_harm"] == 60
    assert hhc["harm_to_help_ratio"] == 60 / 59
    # No multidomain hyp when Q2 incomplete
    hyp_ids = [h.get("id") for h in (pkg["decision"].get("hypotheses") or [])]
    assert "H_multidomain_rescue" not in hyp_ids
    assert "q4_gap_phenotype" in pkg["niches"]


def test_underpowered_concordant(tmp_path: Path):
    mod = _load("dossier67b", "67_moe_concordant_rescue_dossier.py")
    sealed, moe_pq, bc3_pq, meta = _fixture_concordant(tmp_path, n_per_stratum=5)
    cds = {r["cds_id"]: r for r in meta}
    pred_meta = {
        r["query_cds_id"]: {
            "genome_id": r["genome_id"],
            "true_broad_label": r["true_broad_label"],
            "gap_phenotype": "no_raw_alignment",
        }
        for r in sealed if r["method"] == "MoE_gap"
    }
    pkg = mod.build_dossier(
        sealed_rows=sealed,
        moe_pq_rows=moe_pq,
        bc3_pq_rows=bc3_pq,
        cds_meta=cds,
        pred_meta=pred_meta,
        entropy_map={},
    )
    assert pkg["sets"]["n_concordant"] < 50
    assert pkg["status"] == "underpowered_concordant"
    assert pkg["niches_claimable"] is False
    assert pkg["power_floors_met"] is False
    assert pkg["niche_hypotheses_passed"] is False
    assert pkg["product_pass_authorized"] is False
    assert pkg["decision"]["decision"] == "underpowered_stop"
    assert pkg["decision"]["hypotheses"] == []
    assert pkg["niches"]["q2_multidomain"]["status"] == "incomplete"


def test_dossier_cli_writes(tmp_path: Path):
    mod = _load("dossier67c", "67_moe_concordant_rescue_dossier.py")
    sealed, moe_pq, bc3_pq, meta = _fixture_concordant(tmp_path, n_per_stratum=30)
    sp = tmp_path / "sealed.tsv"
    mp = tmp_path / "moe.tsv"
    bp = tmp_path / "bc3.tsv"
    meta_p = tmp_path / "meta.tsv"
    _write_tsv(sp, sealed)
    _write_tsv(mp, moe_pq)
    _write_tsv(bp, bc3_pq)
    _write_tsv(meta_p, meta)
    out = tmp_path / "dossier.md"
    rc = mod.main([
        "--sealed-predictions", str(sp),
        "--moe-per-query", str(mp),
        "--bc3-per-query", str(bp),
        "--metadata", str(meta_p),
        "--output", str(out),
        "--team-reviews-copy", "none",
    ])
    assert rc == 0
    side = json.loads(out.with_suffix(".json").read_text())
    assert side["claim"] == "moe_concordant_rescue_dossier"
    assert side["product_pass_authorized"] is False
    assert "DIAMOND_MoE_BC3" in side["forbidden"]
    assert out.is_file()
