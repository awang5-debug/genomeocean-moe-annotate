"""Tests for remote-identity join (68), family metadata merge (70), E package (69)."""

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


def test_join_remote_identity_from_m8(tmp_path: Path) -> None:
    mod = _load("join68", "68_join_remote_identity.py")
    preds = tmp_path / "preds.tsv"
    _write_tsv(preds, [
        {"query_cds_id": "q1", "predicted_broad_label": "enzyme", "abstain": "0"},
        {"query_cds_id": "q2", "predicted_broad_label": "TF", "abstain": "0"},
        {"query_cds_id": "q3", "predicted_broad_label": "other", "abstain": "1"},
    ])
    m8 = tmp_path / "hits.m8"
    m8.write_text("q1\ta1\t80.0\t100\t200\nq1\ta2\t40.0\t50\t10\nq2\ta1\t20.0\t30\t5\n")
    atlas = tmp_path / "atlas.txt"
    atlas.write_text("a1\na2\n")
    faa = tmp_path / "prot.faa"
    faa.write_text(">q1\nM\n>q2\nM\n>q3\nM\n>a1\nM\n>a2\nM\n")
    out = tmp_path / "out.tsv"
    assert mod.main([
        "--predictions", str(preds),
        "--atlas-members", str(atlas),
        "--protein-faa", str(faa),
        "--pident-m8", str(m8),
        "--output", str(out),
        "--work-dir", str(tmp_path / "work"),
    ]) == 0
    rows = {r["query_cds_id"]: r for r in csv.DictReader(open(out), delimiter="\t")}
    assert abs(float(rows["q1"]["max_atlas_identity"]) - 0.80) < 1e-6
    assert abs(float(rows["q2"]["max_atlas_identity"]) - 0.20) < 1e-6
    assert float(rows["q3"]["max_atlas_identity"]) == 0.0  # no hit → remote


def test_merge_phase2_family_into_metadata(tmp_path: Path) -> None:
    mod = _load("merge70", "70_merge_phase2_family_into_metadata.py")
    meta = tmp_path / "meta.tsv"
    _write_tsv(meta, [
        {"cds_id": "c1", "genome_id": "g1", "eligible": "True"},
        {"cds_id": "c2", "genome_id": "g1", "eligible": "True"},
    ])
    fam = tmp_path / "fam.tsv"
    _write_tsv(fam, [
        {
            "cds_id": "c1",
            "primary_family_label": "PF00001",
            "primary_family_source": "hmmer_pfam",
            "label_pfam": "PF00001|PF00002",
        },
    ])
    arch = tmp_path / "arch.tsv"
    _write_tsv(arch, [
        {
            "cds_id": "c1",
            "domain_architecture": "PF00001~PF00002",
            "is_multidomain": "True",
            "n_domains": "2",
        },
    ])
    out = tmp_path / "meta_out.tsv"
    assert mod.main([
        "--metadata", str(meta),
        "--family-labels", str(fam),
        "--domain-architecture", str(arch),
        "--output", str(out),
    ]) == 0
    rows = list(csv.DictReader(open(out), delimiter="\t"))
    by = {r["cds_id"]: r for r in rows}
    assert by["c1"]["primary_family_label"] == "PF00001"
    assert by["c1"]["is_multidomain"] == "True"
    assert by["c2"].get("primary_family_label", "") == ""


def test_seal_external_packaging_complete_when_remote_populated() -> None:
    seal = _load("seal66", "66_seal_diamond_bc3_confirm.py")
    confirm = {
        "role": "confirmation",
        "power_status": "powered",
        "n_gap_queries": 1000,
        "n_genomes_with_gap": 40,
        "calibration_sha256": "abc",
        "locked_threshold": 0.5,
        "target_broad_precision": 0.85,
        "target_broad_coverage": 0.20,
        "predictions_sha256": "pred",
        "family_is_supporting_only": True,
        "methods": {
            "DIAMOND": {
                "broad": {
                    "precision": 0.98, "coverage": 0.85,
                    "n_correct": 100, "n_called": 100, "n_eligible": 120,
                },
                "remote_le_35_broad": {
                    "precision": 0.9, "coverage": 0.1, "n_eligible": 50,
                },
            },
            "DIAMOND_BC3": {
                "broad": {
                    "precision": 0.91, "coverage": 0.99,
                    "n_correct": 118, "n_called": 120, "n_eligible": 120,
                },
                "remote_le_35_broad": {
                    "precision": 0.88, "coverage": 0.2, "n_eligible": 50,
                },
            },
        },
    }
    decision = {
        "status": "pass",
        "product_recommendation": "DIAMOND_BC3",
        "rationale": "gate",
        "moe_arm_authorized": False,
    }
    stitch = {"stats": {"n_stack_bc3_fill": 20}, "policy": "x"}
    pkg = seal.build_package(confirm=confirm, decision=decision, stitch_prov=stitch)
    assert pkg["seal_completeness"]["remote_identity_populated"] is True
    assert pkg["seal_completeness"]["external_packaging_complete"] is True


def test_decision_package_e(tmp_path: Path) -> None:
    mod = _load("pkg69", "69_phase2_decision_package.py")
    seal = {
        "decision": {
            "status": "pass",
            "product_recommendation": "DIAMOND_BC3",
            "rationale": "ok",
            "moe_arm_authorized": False,
        },
        "vs_DIAMOND_only": {
            "DIAMOND_BC3_broad_precision": 0.91,
            "DIAMOND_BC3_broad_coverage": 1.0,
            "DIAMOND_only_broad_precision": 0.98,
            "DIAMOND_only_broad_coverage": 0.85,
        },
        "bc3_fill_stratum": {"precision": 0.5, "n_fill": 100, "status": "ok"},
        "seal_completeness": {
            "broad_gate_pass": True,
            "bc3_fill_stratum_reported": True,
            "remote_identity_populated": True,
            "external_packaging_complete": True,
        },
        "calibration_sha256": "cal",
        "power_status": "powered",
    }
    sens = {
        "status": "ok",
        "family_mode": "family_retrieval",
        "incomplete_reasons": [],
        "strengthen_sealed_fail_allowed": True,
        "claim_boundary": "supporting",
        "definitions": {
            "broad_mv_k10": {
                "status": "ok", "n_evaluable": 10,
                "gate": {"beats_bc3": False},
            },
            "hit_at_10": {
                "status": "ok", "n_evaluable": 10,
                "gate": {"beats_bc3": False},
            },
            "precision_at_10_ge_0.5": {
                "status": "ok", "n_evaluable": 10,
                "gate": {"beats_bc3": False},
            },
            "family_mv_k10": {
                "status": "ok", "n_evaluable": 10,
                "gate": {"beats_bc3": False},
            },
        },
    }
    conc = {
        "n_concordant": 208,
        "n_genomes_concordant": 65,
        "decision": {"decision": "no_locked_covariate_niche"},
        "power_floors_met": True,
        "niche_hypotheses_passed": False,
        "niches_claimable": False,
        "product_pass_authorized": False,
    }
    seal_p = tmp_path / "seal.json"
    sens_p = tmp_path / "sens.json"
    conc_p = tmp_path / "conc.json"
    seal_p.write_text(json.dumps(seal))
    sens_p.write_text(json.dumps(sens))
    conc_p.write_text(json.dumps(conc))
    out = tmp_path / "pkg.md"
    assert mod.main([
        "--seal-json", str(seal_p),
        "--gap-sensitivity-json", str(sens_p),
        "--concordant-json", str(conc_p),
        "--output", str(out),
        "--team-reviews-copy", "none",
    ]) == 0
    pkg = json.loads(out.with_suffix(".json").read_text())
    assert pkg["summary"]["product_pass"] is True
    assert pkg["summary"]["external_packaging_complete"] is True
    assert pkg["summary"]["strengthen_sealed_fail_allowed"] is True
    assert pkg["summary"]["moe_as_default_gap_filler"] is False
    assert "DIAMOND_MoE_BC3" in pkg["forbidden"]
    assert "default gap filler" in pkg["claim_boundary"]
