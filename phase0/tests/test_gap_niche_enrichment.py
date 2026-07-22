"""Tests for gap niche enrichment (Workstream A).

Primary RQ: MoE-only vs Neither (rescue among composition-fail gaps).
Secondary: MoE-only vs Comp-only (specificity).
"""

from __future__ import annotations

import csv
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "phase0" / "p0a"))

import importlib.util

_spec = importlib.util.spec_from_file_location(
    "gap_niche", ROOT / "phase0" / "p0a" / "56_gap_niche_enrichment.py",
)
gap_niche = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(gap_niche)


def _write_predictions(path: Path) -> None:
    fields = [
        "method", "is_gap", "query_cds_id", "genome_id", "true_broad_label",
        "predicted_broad_label", "abstain", "gap_phenotype",
    ]
    rows = []
    # MoE-only: MoE correct, composition wrong (rescue)
    for g, prefix, n in (("gA", "a", 30), ("gB", "b", 25)):
        for i in range(n):
            qid = f"{prefix}_moe_{i}"
            rows.append({
                "method": "MoE_gap", "is_gap": "1", "query_cds_id": qid,
                "genome_id": g, "true_broad_label": "enzyme",
                "predicted_broad_label": "enzyme", "abstain": "false",
                "gap_phenotype": "low_bitscore",
            })
            rows.append({
                "method": "BC3_aa", "is_gap": "1", "query_cds_id": qid,
                "genome_id": g, "true_broad_label": "enzyme",
                "predicted_broad_label": "transporter", "abstain": "false",
                "gap_phenotype": "low_bitscore",
            })
    # Neither: both wrong (remaining double-failures)
    for g, prefix, n in (("gA", "a", 25), ("gB", "b", 20)):
        for i in range(n):
            qid = f"{prefix}_neither_{i}"
            rows.append({
                "method": "MoE_gap", "is_gap": "1", "query_cds_id": qid,
                "genome_id": g, "true_broad_label": "enzyme",
                "predicted_broad_label": "transporter", "abstain": "false",
                "gap_phenotype": "no_raw_alignment",
            })
            rows.append({
                "method": "BC3_aa", "is_gap": "1", "query_cds_id": qid,
                "genome_id": g, "true_broad_label": "enzyme",
                "predicted_broad_label": "regulator", "abstain": "false",
                "gap_phenotype": "no_raw_alignment",
            })
    # Comp-only: composition correct, MoE wrong (secondary contrast)
    for g, prefix, n in (("gA", "a", 20), ("gB", "b", 20)):
        for i in range(n):
            qid = f"{prefix}_comp_{i}"
            rows.append({
                "method": "MoE_gap", "is_gap": "1", "query_cds_id": qid,
                "genome_id": g, "true_broad_label": "enzyme",
                "predicted_broad_label": "transporter", "abstain": "false",
                "gap_phenotype": "abstain",
            })
            rows.append({
                "method": "BC3_aa", "is_gap": "1", "query_cds_id": qid,
                "genome_id": g, "true_broad_label": "enzyme",
                "predicted_broad_label": "enzyme", "abstain": "false",
                "gap_phenotype": "abstain",
            })
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        w.writeheader()
        w.writerows(rows)


def _write_metadata(path: Path) -> None:
    fields = [
        "cds_id", "genome_id", "aa_length", "gc_content", "broad_label",
        "primary_family_label", "pfam_ids", "domain_architecture",
        "routing_entropy_mean",
    ]
    rows = []
    for g, prefix, n_moe, n_neither, n_comp in (
        ("gA", "a", 30, 25, 20), ("gB", "b", 25, 20, 20),
    ):
        for i in range(n_moe):
            rows.append({
                "cds_id": f"{prefix}_moe_{i}", "genome_id": g,
                "aa_length": "400", "gc_content": "0.55", "broad_label": "enzyme",
                "primary_family_label": "PF00001",
                "pfam_ids": "PF00001;PF00002",
                "domain_architecture": "A;B",
                "routing_entropy_mean": "0.5",
            })
        for i in range(n_neither):
            rows.append({
                "cds_id": f"{prefix}_neither_{i}", "genome_id": g,
                "aa_length": "150", "gc_content": "0.42", "broad_label": "enzyme",
                "primary_family_label": "PF00004",
                "pfam_ids": "PF00004",
                "domain_architecture": "A",
                "routing_entropy_mean": "1.9",
            })
        for i in range(n_comp):
            rows.append({
                "cds_id": f"{prefix}_comp_{i}", "genome_id": g,
                "aa_length": "120", "gc_content": "0.40", "broad_label": "enzyme",
                "primary_family_label": "PF00003",
                "pfam_ids": "PF00003",
                "domain_architecture": "A",
                "routing_entropy_mean": "1.8",
            })
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        w.writeheader()
        w.writerows(rows)


def test_primary_contrast_is_moe_only_vs_neither():
    with tempfile.TemporaryDirectory() as tmp:
        pred = Path(tmp) / "pred.tsv"
        meta = Path(tmp) / "meta.tsv"
        _write_predictions(pred)
        _write_metadata(meta)

        payload = gap_niche.run_analysis(str(pred), metadata=str(meta))
        assert payload["counts"]["moe_only"] == 55
        assert payload["counts"]["neither"] == 45
        assert payload["counts"]["comp_only"] == 40

        rescue = payload["composition_fail_rescue"]
        assert rescue["n_composition_fail_gaps"] == 100
        assert rescue["n_moe_rescue"] == 55
        assert abs(rescue["pooled_moe_rescue_rate"] - 0.55) < 1e-9

        q1 = payload["enrichments"]["q1_routing_entropy_vs_neither"]
        assert q1["status"] == "ok"
        assert q1["contrast"] == "moe_only - neither"
        assert q1["genome_mean_delta"] < 0
        assert q1["n_genomes_with_both"] >= 2

        q2 = payload["enrichments"]["q2_multidomain_vs_neither"]
        assert q2["genome_mean_delta"] > 0

        q1_sec = payload["enrichments"]["q1_routing_entropy_vs_comp_only"]
        assert q1_sec["contrast"] == "moe_only - comp_only"
        assert q1_sec["genome_mean_delta"] < 0

        decision = payload["decision"]
        assert decision["decision"] == "niche_hypotheses"
        assert decision["pursue_entropy_weighted_arm"] is True
        assert any(h["id"] == "H_entropy_sharp_rescue" for h in decision["hypotheses"])
        assert any(h.get("contrast") == "moe_only_vs_neither" for h in decision["hypotheses"])


def test_positive_entropy_delta_does_not_open_arm():
    """Q1 high-entropy MoE rescues must not promote H_entropy_sharp_rescue / B."""
    q1_pri = {
        "status": "ok",
        "genome_mean_delta": 0.005,
        "ci_lo": 0.003,
        "ci_hi": 0.007,
        "ci_excludes_0": True,
        "n_genomes_with_both": 74,
        "per_genome": {"gA": {"delta": 0.004}, "gB": {"delta": 0.006}},
    }
    q2_pri = {"status": "incomplete"}
    q3_pri = {
        "status": "ok",
        "genome_mean_delta": 20.0,
        "ci_lo": 5.0,
        "ci_hi": 35.0,
        "ci_excludes_0": True,
        "n_genomes_with_both": 2,
        "per_genome": {"gA": {"delta": 15.0}, "gB": {"delta": 25.0}},
    }
    q1_sec = {
        "status": "ok",
        "genome_mean_delta": 0.01,
        "ci_lo": 0.005,
        "ci_hi": 0.015,
        "ci_excludes_0": True,
        "n_genomes_with_both": 2,
        "per_genome": {"gA": {"delta": 0.01}, "gB": {"delta": 0.01}},
    }
    q5 = {
        "gA": {"moe_only": 10, "neither": 10, "comp_only": 10, "both": 0},
        "gB": {"moe_only": 8, "neither": 8, "comp_only": 8, "both": 0},
    }
    rescue = {"pooled_moe_rescue_rate": 0.5}
    decision = gap_niche.decide_hypotheses(q1_pri, q2_pri, q3_pri, q1_sec, q5, rescue)
    assert decision["decision"] == "niche_hypotheses"
    assert not any(h["id"] == "H_entropy_sharp_rescue" for h in decision["hypotheses"])
    assert not any(h["id"] == "H_entropy_vs_comp_only" for h in decision["hypotheses"])
    assert any(h["id"] == "H_length_rescue" for h in decision["hypotheses"])
    assert decision["pursue_entropy_weighted_arm"] is False


def test_secondary_entropy_alone_does_not_open_arm():
    """B2 regression: Comp-only entropy hyp must not set pursue_entropy_weighted_arm."""
    q1_pri = {"status": "incomplete", "n_genomes_with_both": 0}
    q2_pri = {"status": "incomplete"}
    q3_pri = {"status": "incomplete"}
    q1_sec = {
        "status": "ok",
        "genome_mean_delta": -0.5,
        "ci_lo": -0.8,
        "ci_hi": -0.2,
        "ci_excludes_0": True,
        "n_genomes_with_both": 2,
        "per_genome": {
            "gA": {"delta": -0.4},
            "gB": {"delta": -0.6},
        },
    }
    q5 = {
        "gA": {"moe_only": 10, "neither": 10, "comp_only": 10, "both": 0},
        "gB": {"moe_only": 8, "neither": 8, "comp_only": 8, "both": 0},
    }
    rescue = {"pooled_moe_rescue_rate": 0.5}
    decision = gap_niche.decide_hypotheses(q1_pri, q2_pri, q3_pri, q1_sec, q5, rescue)
    assert decision["decision"] == "no_locked_covariate_niche"
    assert not any(h.get("id") == "H_entropy_vs_comp_only" for h in decision["hypotheses"])
    notes = decision.get("secondary_notes") or []
    assert any(n and n.get("id") == "footnote_entropy_vs_comp_only" for n in notes)
    assert decision["pursue_entropy_weighted_arm"] is False


def test_derive_gap_phenotype_priority():
    assert gap_niche.derive_gap_phenotype(
        {"n_raw_hits": "0", "n_postmask_neighbors": "0", "abstain": "1"},
    ) == "no_raw_alignment"
    assert gap_niche.derive_gap_phenotype(
        {"n_raw_hits": "20", "n_postmask_neighbors": "3", "top_bitscore": "100",
         "query_cover": "0.9"},
    ) == "postmask_shortfall"
    assert gap_niche.derive_gap_phenotype(
        {"n_raw_hits": "20", "n_postmask_neighbors": "20", "top_bitscore": "10",
         "query_cover": "0.9"},
    ) == "low_bitscore"
    assert gap_niche.derive_gap_phenotype(
        {"n_raw_hits": "20", "n_postmask_neighbors": "20", "top_bitscore": "100",
         "query_cover": "0.1"},
    ) == "low_qcov"
    assert gap_niche.derive_gap_phenotype(
        {"n_raw_hits": "20", "n_postmask_neighbors": "20", "top_bitscore": "100",
         "query_cover": "0.9", "abstain": "1"},
    ) == "abstain"


def test_diamond_phenotype_join_into_enrichment():
    with tempfile.TemporaryDirectory() as tmp:
        pred = Path(tmp) / "pred.tsv"
        meta = Path(tmp) / "meta.tsv"
        diamond = Path(tmp) / "diamond.tsv"
        _write_predictions(pred)
        _write_metadata(meta)
        # Override phenotypes via DIAMOND join (predictions already have phenotypes;
        # diamond should win).
        fields = [
            "query_cds_id", "n_raw_hits", "n_postmask_neighbors",
            "top_bitscore", "query_cover", "abstain",
        ]
        rows = []
        for prefix, n in (("a", 30), ("b", 25)):
            for i in range(n):
                rows.append({
                    "query_cds_id": f"{prefix}_moe_{i}",
                    "n_raw_hits": "5", "n_postmask_neighbors": "2",
                    "top_bitscore": "80", "query_cover": "0.8", "abstain": "0",
                })
        for prefix, n in (("a", 25), ("b", 20)):
            for i in range(n):
                rows.append({
                    "query_cds_id": f"{prefix}_neither_{i}",
                    "n_raw_hits": "0", "n_postmask_neighbors": "0",
                    "top_bitscore": "", "query_cover": "", "abstain": "1",
                })
        for prefix, n in (("a", 20), ("b", 20)):
            for i in range(n):
                rows.append({
                    "query_cds_id": f"{prefix}_comp_{i}",
                    "n_raw_hits": "30", "n_postmask_neighbors": "30",
                    "top_bitscore": "5", "query_cover": "0.9", "abstain": "0",
                })
        with open(diamond, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
            w.writeheader()
            w.writerows(rows)

        payload = gap_niche.run_analysis(
            str(pred), metadata=str(meta), diamond_per_query=str(diamond),
        )
        join = payload["q4_phenotype_join"]
        assert join["n_joined_from_diamond"] == 140
        assert join["phenotype_counts"].get("postmask_shortfall", 0) == 55
        assert join["phenotype_counts"].get("no_raw_alignment", 0) == 45
        assert join["phenotype_counts"].get("low_bitscore", 0) == 40
        q4 = payload["enrichments"]["q4_gap_phenotype_vs_neither"]
        assert "postmask_shortfall" in q4["levels"]
        assert "no_raw_alignment" in q4["levels"]


def test_entropy_weighted_pooling_shape_and_focus():
    import numpy as np
    sys.path.insert(0, str(ROOT / "phase0"))
    from lib.moe_feature_views import f1_from_token_block, F1_DIM

    L, T, E = 12, 10, 8
    probs = np.zeros((L, T, E), dtype=np.float32)
    for layer in range(L):
        for t in range(5):
            probs[layer, t, 0] = 0.95
            probs[layer, t, 1:] = 0.05 / 7
        for t in range(5, 10):
            probs[layer, t, :] = 1.0 / 8
    vec = f1_from_token_block(probs, pooling="entropy_weighted")
    mean_vec = f1_from_token_block(probs, pooling="mean")
    assert vec.shape == (F1_DIM,)
    assert float(vec[0]) > float(mean_vec[0])
