"""Tests for stratified broad retrieval and extended reviewer diagnostics."""

from __future__ import annotations

import csv
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P0A = ROOT / "phase0" / "p0a"


def _run(script: Path, *args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
    )


def test_stratified_broad_retrieval_and_secondary_diag(tmp_path: Path) -> None:
    pq = tmp_path / "per_query.tsv"
    md_path = tmp_path / "meta.tsv"
    out_tsv = tmp_path / "strat.tsv"
    out_md = tmp_path / "strat.md"
    diag_md = tmp_path / "diag.md"
    metrics = tmp_path / "metrics.tsv"

    md_path.write_text(
        "cds_id\tstart\tend\tbroad_label\tsplit_random\n"
        "q1\t1\t100\tcentral-metabolism-enzyme-like\tquery\n"
        "q2\t1\t100\tcentral-metabolism-enzyme-like\tquery\n"
        "q3\t1\t100\thypothetical-uncharacterized\tquery\n",
        encoding="utf-8",
    )

    cols = [
        "query_cds_id", "identity_setting", "label_field", "query_label",
        "hit_at_10", "feature_view", "baseline_name", "method", "split_policy",
    ]
    rows = []
    for i in range(60):
        qid = f"q{i}"
        hit_f7 = "1" if i % 3 else "0"
        hit_bc = "1"
        rows.append({
            "query_cds_id": qid,
            "identity_setting": "hard",
            "label_field": "broad",
            "query_label": "central-metabolism-enzyme-like",
            "hit_at_10": hit_f7,
            "feature_view": "F7",
            "baseline_name": "",
            "method": "moe",
            "split_policy": "leave_genus",
        })
        rows.append({
            "query_cds_id": qid,
            "identity_setting": "hard",
            "label_field": "broad",
            "query_label": "central-metabolism-enzyme-like",
            "hit_at_10": hit_bc,
            "feature_view": "",
            "baseline_name": "BC3_aa",
            "method": "baseline",
            "split_policy": "leave_genus",
        })
        rows.append({
            "query_cds_id": qid,
            "identity_setting": "hard",
            "label_field": "broad",
            "query_label": "central-metabolism-enzyme-like",
            "hit_at_10": hit_f7,
            "feature_view": "F2",
            "baseline_name": "",
            "method": "moe",
            "split_policy": "leave_genus",
        })

    with open(pq, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, delimiter="\t")
        w.writeheader()
        w.writerows(rows)

    metrics.write_text(
        "feature_view\tsplit_policy\tlabel_field\tidentity_setting\t"
        "metric_name\tvalue\tn_scored\n"
        "F7\tleave_genus\tbroad\thard\tretrieval_at_10_broad\t0.5\t60\n"
        "BC3_aa\tleave_genus\tbroad\thard\tretrieval_at_10_broad\t0.75\t60\n",
        encoding="utf-8",
    )

    r = _run(
        P0A / "22_stratified_broad_retrieval.py",
        "--per-query", str(pq),
        "--split-policy", "leave_genus",
        "--identity", "hard",
        "--views", "F7,BC3_aa",
        "--min-queries", "50",
        "--output-tsv", str(out_tsv),
        "--output-md", str(out_md),
        cwd=ROOT,
    )
    assert r.returncode == 0, r.stderr
    assert out_tsv.is_file()
    body = out_tsv.read_text(encoding="utf-8")
    assert "central-metabolism-enzyme-like" in body

    r2 = _run(
        P0A / "20_f9_reviewer_diagnostics.py",
        "--metrics", str(metrics),
        "--per-query", str(pq),
        "--metadata", str(md_path),
        "--focus-view", "F7",
        "--control-view", "BC3_aa",
        "--secondary-view", "F2",
        "--output", str(diag_md),
        cwd=ROOT,
    )
    assert r2.returncode == 0, r2.stderr
    diag = diag_md.read_text(encoding="utf-8")
    assert "2b) Paired F7 vs F2" in diag
    assert "Provenance" in diag

    # Hybrid-style: focus in one file, BC3_aa control in another (baseline_name column)
    hyb_pq = tmp_path / "hybrid_pq.tsv"
    ctrl_pq = tmp_path / "ctrl_pq.tsv"
    hyb_rows = []
    ctrl_rows = []
    for i in range(60):
        qid = f"q{i}"
        hyb_rows.append({
            "query_cds_id": qid,
            "identity_setting": "hard",
            "label_field": "broad",
            "query_label": "central-metabolism-enzyme-like",
            "hit_at_10": "0",
            "feature_view": "HYBRID_F7_BC3_aa",
            "method": "hybrid",
            "split_policy": "leave_genus",
        })
        ctrl_rows.append({
            "query_cds_id": qid,
            "identity_setting": "hard",
            "label_field": "broad",
            "query_label": "central-metabolism-enzyme-like",
            "hit_at_10": "1",
            "feature_view": "",
            "baseline_name": "BC3_aa",
            "method": "baseline",
            "split_policy": "leave_genus",
        })
    for path, rows in ((hyb_pq, hyb_rows), (ctrl_pq, ctrl_rows)):
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=rows[0].keys(), delimiter="\t")
            w.writeheader()
            w.writerows(rows)

    hyb_diag = tmp_path / "hyb_diag.md"
    r3 = _run(
        P0A / "20_f9_reviewer_diagnostics.py",
        "--metrics", str(metrics),
        "--per-query", str(hyb_pq),
        "--control-per-query", str(ctrl_pq),
        "--metadata", str(md_path),
        "--focus-view", "HYBRID_F7_BC3_aa",
        "--control-view", "BC3_aa",
        "--output", str(hyb_diag),
        cwd=ROOT,
    )
    assert r3.returncode == 0, r3.stderr
    assert "leave_genus" in hyb_diag.read_text(encoding="utf-8")
