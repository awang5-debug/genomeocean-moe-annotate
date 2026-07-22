"""Tests for Workstream B DIAMOND_BC3 stitch + seal package."""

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


def test_stitch_diamond_call_bc3_fill_and_abstain() -> None:
    mod = _load("stitch", "65_stitch_diamond_bc3.py")
    diamond = [
        {
            "query_cds_id": "q_call",
            "predicted_broad_label": "enzyme",
            "true_broad_label": "enzyme",
            "abstain": "0",
            "is_gap": "0",
            "method": "DIAMOND",
            "calibration_sha256": "abc",
            "threshold_applied": "0.800000",
            "confidence_score": "0.9",
        },
        {
            "query_cds_id": "q_gap",
            "predicted_broad_label": "",
            "true_broad_label": "transporter",
            "abstain": "1",
            "is_gap": "1",
            "method": "DIAMOND",
            "calibration_sha256": "abc",
            "threshold_applied": "0.800000",
            "confidence_score": "0.1",
        },
        {
            "query_cds_id": "q_miss",
            "predicted_broad_label": "",
            "true_broad_label": "regulator",
            "abstain": "1",
            "is_gap": "1",
            "method": "DIAMOND",
            "calibration_sha256": "abc",
            "threshold_applied": "0.800000",
            "confidence_score": "0.0",
        },
    ]
    bc3 = [
        {
            "query_cds_id": "q_gap",
            "predicted_broad_label": "transporter",
            "true_broad_label": "transporter",
            "abstain": "0",
            "method": "BC3_aa",
            "confidence_score": "0.7",
        },
    ]
    out, stats = mod.stitch(diamond, bc3)
    assert stats["n_stack_diamond_call"] == 1
    assert stats["n_stack_bc3_fill"] == 1
    assert stats["n_stack_abstain"] == 1
    assert stats["n_gap_missing_bc3"] == 1
    by = {(r["method"], r["query_cds_id"]): r for r in out}
    assert by[("DIAMOND", "q_call")]["abstain"] in {"0", "False", "false"}
    assert by[("DIAMOND_BC3", "q_call")]["predicted_broad_label"] == "enzyme"
    assert by[("DIAMOND_BC3", "q_call")]["stack_source"] == "diamond"
    assert by[("DIAMOND_BC3", "q_gap")]["predicted_broad_label"] == "transporter"
    assert by[("DIAMOND_BC3", "q_gap")]["stack_source"] == "bc3_gap"
    assert by[("DIAMOND_BC3", "q_gap")]["calibration_sha256"] == "abc"
    assert by[("DIAMOND_BC3", "q_miss")]["abstain"] == "1"
    assert by[("DIAMOND_BC3", "q_miss")]["stack_source"] == "abstain"


def test_stitch_cli_refuses_unbound(tmp_path: Path) -> None:
    mod = _load("stitch", "65_stitch_diamond_bc3.py")
    d = tmp_path / "d.tsv"
    b = tmp_path / "b.tsv"
    _write_tsv(d, [{
        "query_cds_id": "q0",
        "predicted_broad_label": "enzyme",
        "true_broad_label": "enzyme",
        "abstain": "0",
        "method": "DIAMOND",
    }])
    _write_tsv(b, [{
        "query_cds_id": "q0",
        "predicted_broad_label": "enzyme",
        "true_broad_label": "enzyme",
        "abstain": "0",
        "method": "BC3_aa",
    }])
    assert mod.main([
        "--diamond-predictions", str(d),
        "--bc3-gap-predictions", str(b),
        "--output", str(tmp_path / "out.tsv"),
    ]) == 1


def test_stitch_cli_writes_both_methods(tmp_path: Path) -> None:
    mod = _load("stitch", "65_stitch_diamond_bc3.py")
    d = tmp_path / "d.tsv"
    b = tmp_path / "b.tsv"
    _write_tsv(d, [{
        "query_cds_id": "q0",
        "predicted_broad_label": "",
        "true_broad_label": "enzyme",
        "abstain": "1",
        "is_gap": "1",
        "method": "DIAMOND",
        "calibration_sha256": "deadbeef",
        "threshold_applied": "0.500000",
    }])
    _write_tsv(b, [{
        "query_cds_id": "q0",
        "predicted_broad_label": "enzyme",
        "true_broad_label": "enzyme",
        "abstain": "0",
        "method": "BC3_aa",
    }])
    out = tmp_path / "stack.tsv"
    assert mod.main([
        "--diamond-predictions", str(d),
        "--bc3-gap-predictions", str(b),
        "--output", str(out),
    ]) == 0
    rows = list(csv.DictReader(open(out), delimiter="\t"))
    methods = {r["method"] for r in rows}
    assert methods == {"DIAMOND", "DIAMOND_BC3"}
    stack = next(r for r in rows if r["method"] == "DIAMOND_BC3")
    assert stack["predicted_broad_label"] == "enzyme"
    assert stack["calibration_sha256"] == "deadbeef"
    assert out.with_suffix(".provenance.json").is_file()


def test_seal_package_vs_diamond_only(tmp_path: Path) -> None:
    mod = _load("seal", "66_seal_diamond_bc3_confirm.py")
    confirm = {
        "role": "confirmation",
        "power_status": "powered",
        "n_gap_queries": 300,
        "n_genomes_with_gap": 40,
        "calibration_sha256": "calsha",
        "locked_threshold": 0.8,
        "target_broad_precision": 0.85,
        "target_broad_coverage": 0.20,
        "predictions_sha256": "predsha",
        "family_is_supporting_only": True,
        "methods": {
            "DIAMOND": {
                "broad": {"precision": 0.90, "coverage": 0.15},
                "remote_le_35_broad": {"precision": None, "coverage": 0.0},
                "family_supporting": {"precision": None, "coverage": 0.0},
            },
            "DIAMOND_BC3": {
                "broad": {"precision": 0.88, "coverage": 0.42},
                "remote_le_35_broad": {"precision": None, "coverage": 0.0},
                "family_supporting": {"precision": None, "coverage": 0.0},
            },
        },
    }
    decision = {
        "status": "pass",
        "product_recommendation": "DIAMOND_BC3",
        "rationale": "DIAMOND→BC3 meets broad precision–coverage gate.",
        "moe_arm_authorized": False,
    }
    cpath = tmp_path / "confirm.json"
    dpath = tmp_path / "decision.json"
    cpath.write_text(json.dumps(confirm))
    dpath.write_text(json.dumps(decision))
    out = tmp_path / "seal.md"
    assert mod.main([
        "--confirmation-json", str(cpath),
        "--decision-json", str(dpath),
        "--output", str(out),
        "--team-reviews-copy", "none",
    ]) == 0
    pkg = json.loads(out.with_suffix(".json").read_text())
    assert pkg["decision"]["product_recommendation"] == "DIAMOND_BC3"
    assert abs(pkg["vs_DIAMOND_only"]["coverage_lift_bc3_minus_only"] - 0.27) < 1e-9
    assert "default gap filler" in pkg["claim_boundary"]
    assert pkg["seal_completeness"]["external_packaging_complete"] is False
    assert out.is_file()
