#!/usr/bin/env python3
"""Unit tests for multi-domain label assignment (stdlib only)."""

from __future__ import annotations

import csv
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "phase0"))

from lib.multidomain_labels import (  # noqa: E402
    DomainHit,
    assign_multidomain_label,
    classify_architecture,
    component_recall,
    composite_broad_label,
    parse_component_labels,
    parse_domtblout,
    resolve_overlaps,
)
from lib.broad_rules import load_rules  # noqa: E402

RULES = ROOT / "phase0" / "data" / "broad_label_rules.yaml"


def test_resolve_overlaps_keeps_better_evalue() -> None:
    a = DomainHit("PF00005", 10, 100, 1e-10)
    b = DomainHit("PF00196", 50, 150, 1e-3)
    kept = resolve_overlaps([b, a])
    assert len(kept) == 1
    assert kept[0].pfam == "PF00005"


def test_classify_tandem_vs_multi_distinct() -> None:
    tandem = [DomainHit("PF00005", 1, 50, 1e-5), DomainHit("PF00005", 60, 120, 1e-6)]
    n, is_md, cls = classify_architecture(tandem, has_coordinates=True)
    assert is_md
    assert cls == "tandem_repeat"
    multi = [DomainHit("PF00005", 1, 50, 1e-5), DomainHit("PF00196", 60, 120, 1e-6)]
    n, is_md, cls = classify_architecture(multi, has_coordinates=True)
    assert cls == "multi_distinct"


def test_composite_label_sorted() -> None:
    assert composite_broad_label(["transporter-like", "central-metabolism-enzyme-like"]) == (
        "central-metabolism-enzyme-like+transporter-like"
    )


def test_component_recall() -> None:
    q = {"transporter-like", "central-metabolism-enzyme-like"}
    n = {"transporter-like"}
    assert component_recall(q, n) == 0.5
    assert component_recall(q, q) == 1.0


def test_assign_multidomain_label_hmmer_multi_distinct() -> None:
    ruleset = load_rules(RULES)
    # Arbitrary distinct Pfams — eligibility no longer requires broad hits.
    pfams = ["PF02878", "PF02880"]
    rec = assign_multidomain_label(
        "cds1",
        pfams,
        architecture_class="multi_distinct",
        is_multidomain=True,
        n_domains=2,
        label_source="hmmer",
        ruleset=ruleset,
        metadata_eligible=True,
    )
    assert parse_component_labels(rec["component_pfam"]) == {"PF02878", "PF02880"}
    assert rec["evaluation_eligible"] == "True"


def test_assign_multidomain_versioned_pfam_accessions() -> None:
    """HMMER may emit PF00005.28 — strip versions for components + eligibility."""
    ruleset = load_rules(RULES)
    rec = assign_multidomain_label(
        "cds_ver",
        ["PF00005.28", "PF00196.22"],
        architecture_class="multi_distinct",
        is_multidomain=True,
        n_domains=2,
        label_source="hmmer",
        ruleset=ruleset,
        metadata_eligible=True,
    )
    assert parse_component_labels(rec["component_pfam"]) == {"PF00005", "PF00196"}
    assert rec["evaluation_eligible"] == "True"
    # Rules still map known Pfams to broad when present.
    assert len(parse_component_labels(rec["component_broad_labels"])) >= 2


def test_assign_multidomain_gff_unresolved_not_eval_eligible() -> None:
    ruleset = load_rules(RULES)
    rec = assign_multidomain_label(
        "cds2",
        ["PF00005", "PF00196"],
        architecture_class="unresolved",
        is_multidomain=True,
        n_domains=2,
        label_source="gff",
        ruleset=ruleset,
        metadata_eligible=True,
    )
    assert rec["evaluation_eligible"] == "False"


def test_parse_domtblout_minimal(tmp_path: Path) -> None:
    p = tmp_path / "dom.tbl"
    p.write_text(
        "# hmmscan domtblout\n"
        "PF00005.28  PF00005  200  q1  -  400  1e-50  100.0  0.0  1  1"
        "  1e-10  50.0  0.0  1  200  10  100  10  100  1.0  ABC\n",
        encoding="utf-8",
    )
    hits = parse_domtblout(p)
    assert "q1" in hits
    assert hits["q1"][0].pfam == "PF00005"
    assert hits["q1"][0].start == 10


def test_04b_assign_script_gff_tier(tmp_path: Path) -> None:
    meta = tmp_path / "meta.tsv"
    meta.write_text(
        "cds_id\teligible\tpfam_ids\tsplit_random\n"
        "a\tTrue\tPF00005|PF00196\tquery\n"
        "b\tTrue\tPF00005\tatlas\n",
        encoding="utf-8",
    )
    out = tmp_path / "md.tsv"
    script = ROOT / "phase0" / "p0a" / "04b_assign_multidomain_labels.py"
    proc = subprocess.run(
        [sys.executable, str(script),
         "--metadata", str(meta),
         "--output", str(out),
         "--coverage-report", str(tmp_path / "cov.md"),
         "--no-update-metadata",
         "--tier", "gff"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert proc.returncode == 0, proc.stderr
    with open(out) as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    assert len(rows) == 2
    multi = [r for r in rows if r["is_multidomain"] == "True"]
    assert len(multi) == 1
