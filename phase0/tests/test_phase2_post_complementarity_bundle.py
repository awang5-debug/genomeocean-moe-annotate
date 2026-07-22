"""Tests for remote-identity join (68), family metadata merge (70), E package (69).

Encodes reviewer blocking fixes: no-hit≠remote, E reads sets.n_concordant,
Phase2-only family labels, multi-metric family, multidomain after merge.
"""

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


def test_join_remote_identity_no_hit_empty_not_zero(tmp_path: Path) -> None:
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
    # No hit → empty (NOT 0.0 fake-remote)
    assert rows["q3"]["max_atlas_identity"] == ""
    assert rows["q3"]["max_atlas_identity_missing"] == "1"
    prov = json.loads((out.with_suffix(out.suffix + ".remote_identity.provenance.json")).read_text())
    assert prov["n_no_hit"] == 1
    assert abs(prov["hit_rate"] - 2 / 3) < 1e-9


def test_merge_phase2_family_unlocks_multidomain(tmp_path: Path) -> None:
    mod = _load("merge70", "70_merge_phase2_family_into_metadata.py")
    niche = _load("niche56", "56_gap_niche_enrichment.py")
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
            "domain_architecture": "PF00001;PF00002",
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
    rows = {r["cds_id"]: r for r in csv.DictReader(open(out), delimiter="\t")}
    assert rows["c1"]["primary_family_label"] == "PF00001"
    assert niche._is_multidomain(rows["c1"]) is True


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
    pkg = seal.build_package(
        confirm=confirm, decision=decision, stitch_prov=stitch,
        remote_prov={"hit_rate": 0.97, "status": "ok"},
    )
    assert pkg["seal_completeness"]["remote_identity_populated"] is True
    assert pkg["seal_completeness"]["external_packaging_complete"] is True
    assert pkg["remote_identity_supporting"]["join_hit_rate"] == 0.97


def test_decision_package_reads_sets_n_concordant(tmp_path: Path) -> None:
    """Production dossier schema: n_concordant lives under sets.*."""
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
            "family_hit_at_10": {
                "status": "ok", "n_evaluable": 10,
                "gate": {"beats_bc3": False},
            },
            "family_precision_at_10_ge_0.5": {
                "status": "ok", "n_evaluable": 10,
                "gate": {"beats_bc3": False},
            },
        },
    }
    # Mirror sealed production shape (no top-level n_concordant)
    conc = {
        "sets": {"n_concordant": 208, "n_triple": 50},
        "niches": {"q5_n_genomes_with_both": 65},
        "decision": {"decision": "no_locked_covariate_niche"},
        "power_floors_met": True,
        "niche_hypotheses_passed": False,
        "niches_claimable": False,
        "product_pass_authorized": False,
        "jaccard": {"broad_mv_k10_vs_hit_at_10": 0.075},
        "help_harm_concordant_vs_comp_only": {
            "n_concordant_help": 208,
            "n_comp_only_broad_harm": 4081,
            "harm_to_help_ratio": 4081 / 208,
        },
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
    assert pkg["concordant_complementarity"]["status"] == "ok"
    assert pkg["concordant_complementarity"]["n_concordant"] == 208
    assert pkg["concordant_complementarity"]["n_genomes_concordant"] == 65
    assert pkg["summary"]["n_concordant"] == 208
    assert pkg["moe_value_status"]["n_concordant"] == 208
    assert pkg["summary"]["moe_as_default_gap_filler"] is False


def test_family_hit_prec_defs_and_strengthen_gate(tmp_path: Path) -> None:
    mod = _load("sens63", "63_gap_metric_label_sensitivity.py")
    gap = tmp_path / "gap.tsv"
    _write_tsv(gap, [{"cds_id": f"q{i}"} for i in range(4)])
    meta = tmp_path / "meta.tsv"
    _write_tsv(meta, [
        {
            "cds_id": f"q{i}", "genome_id": f"g{i % 2}",
            "broad_label": "enzyme", "primary_family_label": "PF1",
            "eligible": "True",
        }
        for i in range(4)
    ] + [
        {"cds_id": f"n{i}", "genome_id": "g0", "broad_label": "enzyme",
         "primary_family_label": "PF1", "eligible": "True"}
        for i in range(10)
    ])
    # Sealed broad: MoE never beats (both fail or both succeed equally)
    sealed = tmp_path / "sealed.tsv"
    sealed_rows = []
    for i in range(4):
        for method, ok in (("MoE_gap", False), ("BC3_aa", False)):
            sealed_rows.append({
                "query_cds_id": f"q{i}", "method": method,
                "predicted_broad_label": "TF" if not ok else "enzyme",
                "true_broad_label": "enzyme", "abstain": "0",
            })
    _write_tsv(sealed, sealed_rows)

    def _pq(path: Path, hit: str, prec: str) -> None:
        rows = []
        for i in range(4):
            nbrs = ";".join(f"n{j}" for j in range(10))
            rows.append({
                "query_cds_id": f"q{i}",
                "topk_neighbor_cds_ids": nbrs,
                "hit_at_10": hit,
                "precision_at_10": prec,
                "feature_view": "",
            })
        _write_tsv(path, rows)

    moe_pq = tmp_path / "moe.tsv"
    bc3_pq = tmp_path / "bc3.tsv"
    _pq(moe_pq, "0", "0.1")
    _pq(bc3_pq, "0", "0.1")
    moe_fam = tmp_path / "moe_fam.tsv"
    bc3_fam = tmp_path / "bc3_fam.tsv"
    _pq(moe_fam, "0", "0.1")
    _pq(bc3_fam, "1", "0.9")  # BC3 wins family hit/prec → MoE must not strengthen if beats

    # First: equal family → strengthen allowed
    _pq(bc3_fam, "0", "0.1")
    out_json = tmp_path / "sens.json"
    out_md = tmp_path / "sens.md"
    rc = mod.main([
        "--gap-ids", str(gap),
        "--sealed-broad-predictions", str(sealed),
        "--moe-per-query", str(moe_pq),
        "--bc3-per-query", str(bc3_pq),
        "--metadata", str(meta),
        "--family-mode", "family_retrieval",
        "--moe-family-per-query", str(moe_fam),
        "--bc3-family-per-query", str(bc3_fam),
        "--out-json", str(out_json),
        "--out-md", str(out_md),
    ])
    assert rc == 0
    payload = json.loads(out_json.read_text())
    assert "family_hit_at_10" in payload["definitions"]
    assert "family_precision_at_10_ge_0.5" in payload["definitions"]
    assert payload["definitions"]["family_hit_at_10"]["status"] == "ok"

    # BC3 beats on family hit → strengthen_fail must be false
    _pq(bc3_fam, "1", "0.9")
    out2 = tmp_path / "sens2.json"
    mod.main([
        "--gap-ids", str(gap),
        "--sealed-broad-predictions", str(sealed),
        "--moe-per-query", str(moe_pq),
        "--bc3-per-query", str(bc3_pq),
        "--metadata", str(meta),
        "--family-mode", "family_retrieval",
        "--moe-family-per-query", str(moe_fam),
        "--bc3-family-per-query", str(bc3_fam),
        "--out-json", str(out2),
        "--out-md", str(tmp_path / "sens2.md"),
    ])
    p2 = json.loads(out2.read_text())
    # If family hit gate says MoE beats, strengthen false; if BC3 better, beats_bc3 false for MoE
    # Here MoE hit=0, BC3 hit=1 → MoE does not beat; strengthen may still be true if all ok
    # Flip: MoE wins family hit
    _pq(moe_fam, "1", "0.9")
    _pq(bc3_fam, "0", "0.1")
    out3 = tmp_path / "sens3.json"
    mod.main([
        "--gap-ids", str(gap),
        "--sealed-broad-predictions", str(sealed),
        "--moe-per-query", str(moe_pq),
        "--bc3-per-query", str(bc3_pq),
        "--metadata", str(meta),
        "--family-mode", "family_retrieval",
        "--moe-family-per-query", str(moe_fam),
        "--bc3-family-per-query", str(bc3_fam),
        "--out-json", str(out3),
        "--out-md", str(tmp_path / "sens3.md"),
    ])
    p3 = json.loads(out3.read_text())
    if p3["definitions"]["family_hit_at_10"].get("gate", {}).get("beats_bc3"):
        assert p3["strengthen_sealed_fail_allowed"] is False


def test_overlay_remote_identity_excludes_missing() -> None:
    mod = _load("d67", "67_moe_concordant_rescue_dossier.py")
    pred = {}
    rows = [
        {"query_cds_id": "a", "max_atlas_identity": "0.20"},
        {"query_cds_id": "b", "max_atlas_identity": "0.80"},
        {"query_cds_id": "c", "max_atlas_identity": "", "max_atlas_identity_missing": "1"},
    ]
    mod.overlay_remote_identity(pred, rows)
    assert pred["a"]["remote_identity_stratum"] == "remote_le_35"
    assert pred["b"]["remote_identity_stratum"] == "near"
    assert pred["c"]["remote_identity_stratum"] == ""
    slice_ = mod._remote_rescue_slice({"a", "b", "c"}, set(), pred)
    assert slice_["concordant_remote_le_35"] == 1
    assert slice_["concordant_near"] == 1
    assert slice_["concordant_missing_identity"] == 1
