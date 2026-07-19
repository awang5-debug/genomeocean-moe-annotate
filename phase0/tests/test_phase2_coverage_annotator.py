"""Phase 2 coverage-aware annotator: goals, metrics, gates, and smoke regressions."""

from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path

import pytest

PHASE0 = Path(__file__).resolve().parents[1]
P0A = PHASE0 / "p0a"
sys.path.insert(0, str(PHASE0))

from lib.phase2_annotator_config import (  # noqa: E402
    CONFIRMATORY_ENDPOINT,
    MIN_CONFIRM_GENOMES_WITH_GAP,
    MIN_GAP_QUERIES_CONFIRM,
    PRODUCT_OUTCOMES,
    SUPPORTING_ENDPOINT,
    TARGET_BROAD_COVERAGE,
    TARGET_BROAD_PRECISION,
    is_multi_metric_moe_win,
    lock_moe_gap_view,
)


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, P0A / filename)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_tsv(path: Path, rows: list[dict], fieldnames: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fieldnames or list(rows[0].keys())
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        w.writeheader()
        w.writerows(rows)


def test_config_locks_broad_gate_and_power_floors() -> None:
    assert CONFIRMATORY_ENDPOINT == "broad"
    assert SUPPORTING_ENDPOINT == "family"
    assert TARGET_BROAD_PRECISION == 0.85
    assert TARGET_BROAD_COVERAGE == 0.20
    assert MIN_GAP_QUERIES_CONFIRM == 200
    assert MIN_CONFIRM_GENOMES_WITH_GAP == 20
    assert "DIAMOND_MoE_BC3" in PRODUCT_OUTCOMES
    assert "abstain_no_validated_annotator" in PRODUCT_OUTCOMES


def test_multi_metric_moe_win_rule() -> None:
    assert is_multi_metric_moe_win(1.0, 0.0, 0.1, 0.05, None)
    assert is_multi_metric_moe_win(1.0, 0.0, 0.1, -0.1, 0.2)
    assert not is_multi_metric_moe_win(1.0, 0.0, -0.01, 0.1, 0.1)
    assert not is_multi_metric_moe_win(1.0, 1.0, 0.1, 0.1, 0.1)
    assert lock_moe_gap_view("F7") == "F7"
    with pytest.raises(ValueError):
        lock_moe_gap_view("F2")


def test_panel_genus_disjoint_and_no_pfam_selection(tmp_path: Path) -> None:
    mod = _load("build_panel", "44_build_phase2_panel.py")
    rows = []
    for i in range(160):
        rows.append({
            "genome_id": f"g{i:03d}",
            "genus": f"Genus{i}",
            "taxonomic_group": "A" if i % 2 == 0 else "B",
            "assembly_quality": "complete",
            "genome_size_bp": str(1_000_000 + i),
            # Deliberately present but must not drive selection:
            "pfam_support_fraction": str(0.01 if i < 80 else 0.99),
        })
    cand = tmp_path / "cand.tsv"
    _write_tsv(cand, rows)
    out = tmp_path / "panel.tsv"
    rc = mod.main([
        "--candidates", str(cand),
        "--n-development", "75",
        "--n-confirmation", "75",
        "--seed", "20260717",
        "--output", str(out),
    ])
    assert rc == 0
    panel = list(csv.DictReader(open(out), delimiter="\t"))
    assert len(panel) == 150
    dev = {r["genus"] for r in panel if r["phase2_role"] == "development"}
    conf = {r["genus"] for r in panel if r["phase2_role"] == "confirmation"}
    assert not (dev & conf)
    assert "pfam_support_fraction" in panel[0]  # carried through, not used


def test_panel_attrition_reported_not_reselected(tmp_path: Path) -> None:
    mod = _load("build_panel", "44_build_phase2_panel.py")
    panel = [
        {"genome_id": "d1", "genus": "Gd1", "phase2_role": "development"},
        {"genome_id": "c1", "genus": "Gc1", "phase2_role": "confirmation"},
    ]
    metadata = [
        {"cds_id": "a1", "genome_id": "d1", "eligible": "True"},
        {"cds_id": "a2", "genome_id": "d1", "eligible": "True"},
        {"cds_id": "q1", "genome_id": "c1", "eligible": "True"},
        {"cds_id": "q2", "genome_id": "c1", "eligible": "True"},
    ]
    fam = [
        {"cds_id": "a1", "primary_family_label": "PF1"},
        {"cds_id": "a2", "primary_family_label": "PF1"},
        {"cds_id": "q1", "primary_family_label": "PF1"},
        {"cds_id": "q2", "primary_family_label": "PF_rare"},
    ]
    attrition = mod.family_support_attrition(
        panel, metadata, fam, min_family_atlas=5,
    )
    assert attrition["n_query_with_family_label"] == 2
    assert attrition["n_query_with_supported_family"] == 0
    assert "not reselected" in attrition["note"].lower()


def test_diamond_coverage_classes() -> None:
    mod = _load("diamond_cov", "45_diamond_coverage_diagnostics.py")
    assert mod.classify_row({"n_raw_hits": "0", "n_postmask_neighbors": "0"}, 10) == (
        "no_raw_alignment"
    )
    assert mod.classify_row(
        {"n_raw_hits": "20", "n_postmask_neighbors": "10", "n_excluded": "5"}, 10,
    ) == "adequate_topk"
    assert mod.classify_row(
        {"n_raw_hits": "20", "n_postmask_neighbors": "3", "n_excluded": "10"}, 10,
    ) == "identity_mask_shortfall"
    assert mod.classify_row(
        {"n_raw_hits": "5", "n_postmask_neighbors": "3", "n_excluded": "0"}, 10,
    ) == "fewer_than_k_retained"
    assert mod.classify_row(
        {"n_raw_hits": "1000", "n_postmask_neighbors": "2", "n_excluded": "5"},
        10, max_target_seqs=1000,
    ) == "max_target_seqs_saturation"


def test_gap_rule_and_calibration_no_leakage(tmp_path: Path) -> None:
    mod = _load("calibrate", "46_calibrate_selective_annotator.py")
    assert mod.is_gap(
        {"abstain": "1", "n_postmask_neighbors": "20", "top_bitscore": "100",
         "query_cover": "0.9"},
        topk=10, min_bitscore=50, min_cover=0.5,
    )
    assert mod.is_gap(
        {"n_postmask_neighbors": "3", "top_bitscore": "100", "query_cover": "0.9"},
        topk=10, min_bitscore=50, min_cover=0.5,
    )
    with pytest.raises(ValueError, match="bitscore"):
        mod.is_gap(
            {"n_postmask_neighbors": "20", "query_cover": "0.9"},
            topk=10, min_bitscore=50, min_cover=0.5,
        )
    preds = tmp_path / "dev_pred.tsv"
    rows = []
    for i in range(100):
        score = 0.95 if i < 40 else 0.4
        ok = i < 38 or (40 <= i < 50)
        rows.append({
            "cds_id": f"c{i}",
            "true_broad_label": "enzyme",
            "predicted_broad_label": "enzyme" if ok else "other",
            "confidence_score": str(score),
        })
    _write_tsv(preds, rows)
    out = tmp_path / "cal.json"
    rc = mod.main([
        "--development-predictions", str(preds),
        "--target-precision", "0.85",
        "--target-coverage", "0.20",
        "--output", str(out),
    ])
    assert rc == 0
    cal = json.loads(out.read_text())
    assert cal["confirmatory_endpoint"] == "broad"
    assert cal["supporting_endpoint"] == "family"
    assert cal["gap_rule_sha256"]
    assert cal["fit"]["fit_status"] in {"ok", "failed_coverage", "failed_target"}

    # Missing bitscore on DIAMOND file must fail closed (not all-gap)
    dpath = tmp_path / "diamond.tsv"
    _write_tsv(dpath, [{
        "query_cds_id": "q0",
        "n_postmask_neighbors": "20",
        "query_cover": "0.9",
    }])
    rc = mod.main([
        "--development-predictions", str(preds),
        "--diamond-per-query", str(dpath),
        "--output", str(tmp_path / "cal2.json"),
    ])
    assert rc == 1


def test_evaluate_power_floors_and_unique_gaps(tmp_path: Path) -> None:
    mod = _load("evaluate", "47_evaluate_phase2_annotator.py")
    assert mod.power_status(199, 50, confirmation=True) == "underpowered"
    assert mod.power_status(200, 19, confirmation=True) == "underpowered"
    assert mod.power_status(200, 20, confirmation=True) == "powered"
    assert mod.power_status(10, 2, confirmation=False) == "development"

    cal = {
        "fit": {"threshold": 0.8},
        "target_precision": 0.85,
        "target_coverage": 0.20,
        "gap_rule_sha256": "abc",
    }
    cal_path = tmp_path / "cal.json"
    cal_path.write_text(json.dumps(cal))
    from lib.provenance import file_sha256
    cal_sha = file_sha256(cal_path)
    preds = []
    for method in ("DIAMOND", "DIAMOND_BC3"):
        for i in range(5):
            preds.append({
                "method": method,
                "query_cds_id": f"q{i}",
                "genome_id": f"g{i}",
                "is_gap": "1",
                "true_broad_label": "enzyme",
                "predicted_broad_label": "enzyme",
                "abstain": "False",
                "true_family_label": "",
                "predicted_family_label": "",
                "max_atlas_identity": "0.2",
                "max_atlas_coverage": "0.8",
                "calibration_sha256": cal_sha,
                "threshold_applied": "0.800000",
            })
    pred_path = tmp_path / "pred.tsv"
    _write_tsv(pred_path, preds)
    out = tmp_path / "eval.md"
    rc = mod.main([
        "--predictions", str(pred_path),
        "--calibration", str(cal_path),
        "--role", "confirmation",
        "--output", str(out),
    ])
    assert rc == 0
    side = json.loads(out.with_suffix(".json").read_text())
    assert side["n_gap_queries"] == 5
    assert side["power_status"] == "underpowered"
    assert side["family_is_supporting_only"] is True

    # Unbound predictions refused
    bad = tmp_path / "bad.tsv"
    _write_tsv(bad, [{k: v for k, v in preds[0].items() if k != "calibration_sha256"}])
    assert mod.main([
        "--predictions", str(bad),
        "--calibration", str(cal_path),
        "--role", "confirmation",
        "--output", str(tmp_path / "bad.md"),
    ]) == 1


def test_decision_states_and_moe_tip_gate(tmp_path: Path) -> None:
    mod = _load("decision", "48_phase2_decision.py")

    under = mod.decide({"power_status": "underpowered", "methods": {"DIAMOND": {}}},
                       moe_arm_authorized=False)
    assert under["status"] == "underpowered"
    assert under["product_recommendation"] is None

    incomplete = mod.decide({"power_status": "powered", "methods": {}},
                            moe_arm_authorized=False)
    assert incomplete["status"] == "incomplete"

    def block(p: float, c: float, *, gap: dict | None = None) -> dict:
        out = {"broad": {"precision": p, "coverage": c}}
        if gap is not None:
            out["gap_gate"] = gap
        return out

    confirm = {
        "power_status": "powered",
        "target_broad_precision": 0.85,
        "target_broad_coverage": 0.20,
        "methods": {
            "DIAMOND": block(0.90, 0.10),
            "DIAMOND_BC3": block(0.88, 0.35),
        },
    }
    d = mod.decide(confirm, moe_arm_authorized=False)
    assert d["status"] == "pass"
    assert d["product_recommendation"] == "DIAMOND_BC3"

    # GO/MoE without gap_gate cannot Pass
    no_gap = mod.decide(
        {
            "power_status": "powered",
            "target_broad_precision": 0.85,
            "target_broad_coverage": 0.20,
            "methods": {
                "DIAMOND_GO_hidden": block(0.90, 0.40),
                "DIAMOND_BC3": block(0.88, 0.35),
            },
        },
        moe_arm_authorized=False,
    )
    assert no_gap["product_recommendation"] == "DIAMOND_BC3"

    with_gap = mod.decide(
        {
            "power_status": "powered",
            "target_broad_precision": 0.85,
            "target_broad_coverage": 0.20,
            "methods": {
                "DIAMOND_GO_hidden": block(
                    0.90, 0.40,
                    gap={"beats_bc3": True, "ci_lo": 0.01, "n_gap": 250, "n_genomes": 25},
                ),
            },
        },
        moe_arm_authorized=False,
    )
    assert with_gap["product_recommendation"] == "DIAMOND_GO_hidden"

    confirm_moe = {
        "power_status": "powered",
        "target_broad_precision": 0.85,
        "target_broad_coverage": 0.20,
        "methods": {
            "DIAMOND_MoE_BC3": block(
                0.90, 0.40,
                gap={"beats_bc3": True, "ci_lo": 0.02, "n_gap": 300, "n_genomes": 30},
            ),
            "DIAMOND_BC3": block(0.88, 0.35),
        },
    }
    no_auth = mod.decide(confirm_moe, moe_arm_authorized=False)
    assert no_auth["product_recommendation"] == "DIAMOND_BC3"
    auth = mod.decide(confirm_moe, moe_arm_authorized=True)
    assert auth["product_recommendation"] == "DIAMOND_MoE_BC3"

    fail = mod.decide(
        {
            "power_status": "powered",
            "target_broad_precision": 0.85,
            "target_broad_coverage": 0.20,
            "methods": {"DIAMOND": block(0.70, 0.50)},
        },
        moe_arm_authorized=False,
    )
    assert fail["status"] == "fail"
    assert fail["product_recommendation"] == "abstain_no_validated_annotator"

    conf_path = tmp_path / "confirm.json"
    conf_path.write_text(json.dumps(confirm_moe))
    wh = {
        "decision": {"confirmation_arm": "DIAMOND_MoE_BC3"},
        "science_lead_tip": {"initials": None, "date": None},
    }
    wh_path = tmp_path / "wh.json"
    wh_path.write_text(json.dumps(wh))
    out = tmp_path / "dec.md"
    rc = mod.main([
        "--confirmation-json", str(conf_path),
        "--win-harm-json", str(wh_path),
        "--require-moe-arm-tip",
        "--output", str(out),
    ])
    assert rc == 0
    payload = json.loads(out.with_suffix(".json").read_text())
    assert payload["moe_arm_authorized"] is False
    assert payload["product_recommendation"] == "DIAMOND_BC3"

    wh["science_lead_tip"] = {"initials": "XX", "date": "2026-07-17"}
    wh_path.write_text(json.dumps(wh))
    rc = mod.main([
        "--confirmation-json", str(conf_path),
        "--win-harm-json", str(wh_path),
        "--require-moe-arm-tip",
        "--output", str(out),
    ])
    assert rc == 0
    payload = json.loads(out.with_suffix(".json").read_text())
    assert payload["moe_arm_authorized"] is True
    assert payload["product_recommendation"] == "DIAMOND_MoE_BC3"


def test_win_harm_refuse_without_manifest_and_empty_incomplete(tmp_path: Path) -> None:
    mod = _load("win_harm", "49_moe_win_harm_audit.py")
    man = tmp_path / "man.json"
    man.write_text(json.dumps({"audit_ready": False, "missing_required": ["x"]}))
    broad = tmp_path / "broad.tsv"
    _write_tsv(broad, [{
        "query_cds_id": "q1",
        "feature_view": "F7",
        "identity_setting": "hard",
        "label_field": "broad",
        "scored": "1",
        "hit_at_10": "1",
        "precision_at_10": "0.5",
        "rr_first_hit": "1.0",
        "ndcg_at_10": "0.5",
        "code_commit": "abc",
        "panel_fingerprint_sha256": "p1",
    }])
    meta = tmp_path / "meta.tsv"
    _write_tsv(meta, [{"cds_id": "q1", "genome_id": "g1", "genus": "G"}])
    rc = mod.main([
        "--broad-per-query", str(broad),
        "--metadata", str(meta),
        "--artifact-manifest", str(man),
        "--output", str(tmp_path / "audit.md"),
    ])
    assert rc == 1

    empty = mod.paired_contingency({}, {}, {})
    assert empty["status"] == "incomplete"

    blocks = {
        "F7_pca20|broad|hard": {
            "status": "ok",
            "n_genomes_with_multi_metric": 2,
            "multi_metric_moe_wins": 60,
            "moe_only": 80,
        },
    }
    dec = mod.decide_confirmation_arm(blocks)
    assert dec["confirmation_arm"] == "DIAMOND_MoE_BC3"
    assert dec["locked_moe_view"] == "F7_pca20"
    assert dec["niche_thresholds"]["min_multi_metric_moe_wins"] == 50

    # Hard provenance: missing code_commit fails when expected
    with pytest.raises(ValueError, match="missing code_commit"):
        mod.validate_provenance(
            [{"scored": "1", "panel_fingerprint_sha256": "p1"}],
            expected_commit="abc",
            expected_panel="p1",
        )


def test_artifact_manifest_audit_ready(tmp_path: Path) -> None:
    mod = _load("manifest", "51_phase1c_artifact_manifest.py")
    repo = tmp_path / "repo"
    for rel in mod.REQUIRED_RELATIVE:
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if rel.endswith(".json"):
            path.write_text(json.dumps({"code_commit": "c", "panel_fingerprint_sha256": "p"}))
        else:
            path.write_text("header\n")
    out = tmp_path / "man.json"
    rc = mod.main(["--repo", str(repo), "--output", str(out)])
    assert rc == 0
    assert json.loads(out.read_text())["audit_ready"] is True

    # Missing required → not audit_ready
    (repo / mod.REQUIRED_RELATIVE[0]).unlink()
    rc = mod.main(["--repo", str(repo), "--output", str(out)])
    assert rc == 2
    assert json.loads(out.read_text())["audit_ready"] is False


def test_hidden_representation_lock(tmp_path: Path) -> None:
    mod = _load("hidden_lock", "52_lock_hidden_representation_arm.py")
    out = tmp_path / "lock.json"
    rc = mod.main(["--output", str(out), "--moe-view", "F7"])
    assert rc == 0
    payload = json.loads(out.read_text())
    assert payload["protein_lm"]["can_promote_or_demote_pass_fail"] is False
    assert payload["go_hidden"]["pooling"] == "strand_corrected_mean"
    assert payload["locked_moe_gap_view"] == "F7"


def test_moe_gap_view_lock_refuses_bare_view(tmp_path: Path) -> None:
    mod = _load("lock_moe", "53_lock_moe_gap_view.py")
    out = tmp_path / "moe_lock.json"
    missing = tmp_path / "no_such_win_harm.json"
    rc = mod.main([
        "--win-harm-json", str(missing),
        "--view", "F7",
        "--output", str(out),
    ])
    assert rc == 1
    assert not out.is_file()

    # Override path requires tip fields
    rc = mod.main([
        "--win-harm-json", str(missing),
        "--view", "F7",
        "--override-reason", "emergency only",
        "--override-tip-initials", "XX",
        "--override-tip-date", "2026-07-17",
        "--output", str(out),
    ])
    assert rc == 0
    assert json.loads(out.read_text())["used_override"] is True

    # Tipped audit path
    wh = tmp_path / "wh.json"
    wh.write_text(json.dumps({
        "decision": {
            "confirmation_arm": "DIAMOND_MoE_BC3",
            "locked_moe_view": "F7_pca20",
        },
        "science_lead_tip": {"initials": "XX", "date": "2026-07-17"},
    }))
    out2 = tmp_path / "moe_lock2.json"
    rc = mod.main([
        "--win-harm-json", str(wh),
        "--output", str(out2),
        "--force",
    ])
    assert rc == 0
    assert json.loads(out2.read_text())["locked_moe_gap_view"] == "F7_pca20"


def test_confirmation_requires_ci_lo_on_gap_arms() -> None:
    mod = _load("decision", "48_phase2_decision.py")
    block = {
        "broad": {"precision": 0.9, "coverage": 0.4},
        "gap_gate": {"beats_bc3": True, "n_gap": 300, "n_genomes": 30},
    }
    confirm = {
        "role": "confirmation",
        "power_status": "powered",
        "target_broad_precision": 0.85,
        "target_broad_coverage": 0.20,
        "methods": {
            "DIAMOND_GO_hidden": block,
        },
    }
    # Missing ci_lo → cannot Pass GO on confirmation
    d = mod.decide(confirm, moe_arm_authorized=False, role="confirmation")
    assert d["status"] == "fail"
    assert d["product_recommendation"] == "abstain_no_validated_annotator"
    block["gap_gate"]["ci_lo"] = 0.01
    d2 = mod.decide(confirm, moe_arm_authorized=False, role="confirmation")
    assert d2["product_recommendation"] == "DIAMOND_GO_hidden"


def test_attach_gap_gate_writer(tmp_path: Path) -> None:
    mod = _load("gap_gate", "54_attach_gap_gate.py")
    preds = []
    for i in range(40):
        genome = f"g{i % 5}"
        qid = f"q{i}"
        # Candidate better on first 30
        preds.append({
            "method": "DIAMOND_MoE_BC3",
            "query_cds_id": qid,
            "genome_id": genome,
            "is_gap": "1",
            "true_broad_label": "enzyme",
            "predicted_broad_label": "enzyme" if i < 30 else "other",
            "abstain": "False",
        })
        preds.append({
            "method": "BC3_aa",
            "query_cds_id": qid,
            "genome_id": genome,
            "is_gap": "1",
            "true_broad_label": "enzyme",
            "predicted_broad_label": "enzyme" if i < 10 else "other",
            "abstain": "False",
        })
    pred_path = tmp_path / "pred.tsv"
    _write_tsv(pred_path, preds)
    eval_path = tmp_path / "eval.json"
    eval_path.write_text(json.dumps({
        "role": "development",
        "methods": {
            "DIAMOND_MoE_BC3": {"broad": {"precision": 0.9, "coverage": 0.5}},
            "BC3_aa": {"broad": {"precision": 0.8, "coverage": 0.4}},
        },
    }))
    rc = mod.main([
        "--eval-json", str(eval_path),
        "--predictions", str(pred_path),
        "--candidate-methods", "DIAMOND_MoE_BC3",
    ])
    assert rc == 0
    out = json.loads(eval_path.read_text())
    gate = out["methods"]["DIAMOND_MoE_BC3"]["gap_gate"]
    assert gate["status"] == "ok"
    assert gate["n_gap"] == 40
    assert gate["n_genomes"] == 5
    assert "beats_bc3" in gate


def test_phase2_diamond_postmask_and_parse(tmp_path: Path) -> None:
    mod = _load("p2diamond", "57_run_phase2_diamond.py")
    hits = tmp_path / "hits.tsv"
    hits.write_text(
        "q1\ts1\t100.0\t80.0\n"
        "q1\ts2\t90.0\t70.0\n"
        "q1\ts3\t80.0\t60.0\n"
        "q1\tq1\t200.0\t100.0\n"
    )
    parsed = mod.parse_diamond_hits(hits)
    assert list(x[0] for x in parsed["q1"]) == ["q1", "s1", "s2", "s3"]
    rows = {
        "q1": {"cds_id": "q1", "genus": "G1", "cluster_70": "c1", "broad_label": "enzyme"},
        "s1": {"cds_id": "s1", "genus": "G2", "cluster_70": "c2", "broad_label": "enzyme"},
        "s2": {"cds_id": "s2", "genus": "G1", "cluster_70": "c3", "broad_label": "transporter"},
        "s3": {"cds_id": "s3", "genus": "G3", "cluster_70": "c1", "broad_label": "enzyme"},
    }
    kept, excl, n_valid = mod.postmask_topk(
        parsed["q1"], qid="q1", rows_by_id=rows, atlas_set={"s1", "s2", "s3"},
        cluster_col="cluster_70", exclude_same_genus=True, topk=10,
    )
    # self excluded; s2 same genus; s3 same cluster → only s1 remains
    assert [x[0] for x in kept] == ["s1"]
    assert n_valid == 1
    assert excl == 3
    label, purity = mod.majority_label(kept, rows)
    assert label == "enzyme" and purity == 1.0
