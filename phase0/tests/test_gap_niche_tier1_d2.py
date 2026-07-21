"""Tests for gap niche Tier 1 + D2 follow-up (62)."""

from __future__ import annotations

import csv
import importlib.util
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "phase0" / "p0a"))

_spec = importlib.util.spec_from_file_location(
    "gap_t1", ROOT / "phase0" / "p0a" / "62_gap_niche_tier1_d2.py",
)
gap_t1 = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(gap_t1)


def _write_mini(pred: Path, meta: Path, diamond: Path) -> None:
    fields = [
        "method", "is_gap", "query_cds_id", "genome_id", "true_broad_label",
        "predicted_broad_label", "abstain",
    ]
    rows = []
    for g, prefix in (("gA", "a"), ("gB", "b")):
        for i, (stratum, moe_ok, bc3_ok) in enumerate((
            ("moe", True, False),
            ("neither", False, False),
            ("comp", False, True),
            ("both", True, True),
        )):
            for j in range(5):
                qid = f"{prefix}_{stratum}_{j}"
                rows.append({
                    "method": "MoE_gap", "is_gap": "1", "query_cds_id": qid,
                    "genome_id": g, "true_broad_label": "enzyme",
                    "predicted_broad_label": "enzyme" if moe_ok else "transporter",
                    "abstain": "false",
                })
                rows.append({
                    "method": "BC3_aa", "is_gap": "1", "query_cds_id": qid,
                    "genome_id": g, "true_broad_label": "enzyme",
                    "predicted_broad_label": "enzyme" if bc3_ok else "regulator",
                    "abstain": "false",
                })
    with open(pred, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        w.writeheader()
        w.writerows(rows)

    mrows = []
    for g, prefix in (("gA", "a"), ("gB", "b")):
        for stratum, length in (("moe", "400"), ("neither", "120"), ("comp", "200"), ("both", "250")):
            for j in range(5):
                mrows.append({
                    "cds_id": f"{prefix}_{stratum}_{j}", "genome_id": g,
                    "aa_length": length, "gc_content": "0.5", "broad_label": "enzyme",
                    "primary_family_label": "PF1", "pfam_ids": "PF1",
                    "domain_architecture": "A",
                })
    with open(meta, "w", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=list(mrows[0].keys()),
            delimiter="\t",
        )
        w.writeheader()
        w.writerows(mrows)

    drows = []
    for g, prefix in (("gA", "a"), ("gB", "b")):
        for stratum in ("moe", "neither", "comp", "both"):
            for j in range(5):
                drows.append({
                    "query_cds_id": f"{prefix}_{stratum}_{j}",
                    "n_raw_hits": "0" if stratum == "neither" else "20",
                    "n_postmask_neighbors": "0" if stratum == "neither" else "2",
                    "top_bitscore": "10", "query_cover": "0.9", "abstain": "1",
                })
    with open(diamond, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(drows[0].keys()), delimiter="\t")
        w.writeheader()
        w.writerows(drows)


def test_prefer_a_snapshot_uses_memory_when_ok():
    fresh = {"status": "ok", "counts": {"moe_only": 1}}
    with tempfile.TemporaryDirectory() as tmp:
        disk = Path(tmp) / "a.json"
        disk.write_text('{"status": "ok", "counts": {"moe_only": 99}}\n')
        got, src = gap_t1._prefer_a_snapshot(fresh, str(disk))
        assert src == "in_memory"
        assert got["counts"]["moe_only"] == 1


def test_oracle_and_harm_and_c3_md():
    with tempfile.TemporaryDirectory() as tmp:
        pred = Path(tmp) / "pred.tsv"
        meta = Path(tmp) / "meta.tsv"
        diamond = Path(tmp) / "diamond.tsv"
        _write_mini(pred, meta, diamond)
        a, rows = gap_t1.build_rows(str(pred), str(meta), str(diamond), panel=None)
        assert a.get("status") == "ok"
        assert len(rows) == 40
        d2 = gap_t1.d2_oracle(rows)
        # 10 both + 10 moe + 10 comp = 30 oracle correct of 40
        assert d2["oracle_correct_n"] == 30
        assert abs(d2["oracle_lift_vs_bc3"] - (30 - 20) / 40) < 1e-9
        c2 = gap_t1.c2_harm_by_length(rows)
        assert c2["overall"]["n_comp_correct"] == 20  # both + comp
        assert c2["overall"]["n_moe_wrong"] == 10
        c3 = gap_t1.c3_genome_map(rows)
        assert "gA" in c3 and "gB" in c3
        md = gap_t1.render_md({
            "generated_at": "t",
            "status": "ok",
            "a_snapshot_source": "in_memory",
            "d2_oracle": d2,
            "c2_harm": c2,
            "c3_genome_map": c3,
            "c4_phenotype": gap_t1.c4_phenotype_rescue(rows),
            "length_within_phenotype": {},
            "length_within_multidomain": {},
            "from_enrichment_a": {"enrichments": a.get("enrichments")},
            "c1_case_studies": {"cases": {"moe_only": []}},
        })
        assert "## C3 per-genome rescue" in md
        assert "gA" in md


def test_missing_predictions_exits_nonzero():
    with tempfile.TemporaryDirectory() as tmp:
        out_json = Path(tmp) / "out.json"
        out_md = Path(tmp) / "out.md"
        rc = gap_t1.main([
            "--predictions", str(Path(tmp) / "missing.tsv"),
            "--out-json", str(out_json),
            "--out-md", str(out_md),
            "--sync-team-reviews", "",
        ])
        assert rc == 1
