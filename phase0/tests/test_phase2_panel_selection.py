"""Tests for Phase 2 candidate selection + panel freeze."""

from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path

PHASE0 = Path(__file__).resolve().parents[1]
P0A = PHASE0 / "p0a"
sys.path.insert(0, str(PHASE0))

from lib.phase2_panel_selection import (  # noqa: E402
    TAXONOMIC_GROUP_TARGETS,
    dedupe_one_per_genus,
    fill_taxonomic_quotas,
    gc_bin,
    normalize_genus,
    phase1c_excluded_genera,
    taxonomic_group_from_gtdb,
)


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, P0A / filename)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_tsv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), delimiter="\t")
        w.writeheader()
        w.writerows(rows)


def test_gc_bin_and_taxonomic_mapping() -> None:
    assert gc_bin(0.30) == "<35"
    assert gc_bin(0.50) == "45-55"
    assert taxonomic_group_from_gtdb(domain="Bacteria", phylum="Pseudomonadota") == (
        "Proteobacteria"
    )
    assert taxonomic_group_from_gtdb(domain="Archaea", phylum="Halobacteriota") == "Archaea"
    assert taxonomic_group_from_gtdb(
        domain="Bacteria", phylum="Weirdota", gc_fraction=0.30,
    ) == "Spirochaetota_or_AT_rich"


def test_phase1c_exclusion_includes_synonyms(tmp_path: Path) -> None:
    man = tmp_path / "m.tsv"
    _write_tsv(man, [
        {"genome_id": "g1", "genus": "Borreliella"},
        {"genome_id": "g2", "genus": "Lactiplantibacillus"},
    ])
    excl = phase1c_excluded_genera(man)
    assert "Borrelia" in excl and "Borreliella" in excl
    assert "Lactobacillus" in excl and "Lactiplantibacillus" in excl


def test_quota_fill_seed_reproducible() -> None:
    pool = []
    for group, n_need in TAXONOMIC_GROUP_TARGETS.items():
        for i in range(n_need + 5):
            pool.append({
                "genus": f"{group}_g{i}",
                "taxonomic_group": group,
                "assembly_accession": f"GCF_{group}_{i:04d}",
                "gc_bin": "45-55",
                "notes": "",
            })
    a, _ = fill_taxonomic_quotas(pool, seed=20260717)
    b, _ = fill_taxonomic_quotas(pool, seed=20260717)
    assert [r["assembly_accession"] for r in a] == [r["assembly_accession"] for r in b]
    assert len(a) == 150


def test_dedupe_prefers_reference() -> None:
    rows = [
        {
            "genus": "Foo",
            "assembly_accession": "GCF_000000002.1",
            "refseq_category": "na",
            "assembly_level": "Complete Genome",
            "total_length_bp": 5_000_000,
        },
        {
            "genus": "Foo",
            "assembly_accession": "GCF_000000001.1",
            "refseq_category": "reference genome",
            "assembly_level": "Complete Genome",
            "total_length_bp": 4_000_000,
        },
    ]
    out = dedupe_one_per_genus(rows)
    assert len(out) == 1
    assert out[0]["assembly_accession"] == "GCF_000000001.1"


def test_frozen_panel_files_if_present() -> None:
    """Integration check against frozen artifacts when present on disk."""
    import os
    from collections import Counter

    panel = PHASE0 / "data" / "phase2_panel_genomes.tsv"
    cand = PHASE0 / "data" / "phase2_candidate_genomes.tsv"
    man = PHASE0 / "data" / "genomes_manifest.tsv"
    prov_path = PHASE0 / "data" / "phase2_panel_genomes.provenance.json"
    require = os.environ.get("PHASE2_REQUIRE_FREEZE", "1") == "1"
    if not panel.is_file() or not cand.is_file() or not man.is_file():
        if require:
            raise AssertionError("frozen panel artifacts missing (PHASE2_REQUIRE_FREEZE=1)")
        return
    rows = list(csv.DictReader(open(panel), delimiter="\t"))
    assert len(rows) == 150
    genera = [r["genus"] for r in rows]
    assert len(set(genera)) == 150
    dev = {r["genus"] for r in rows if r["phase2_role"] == "development"}
    conf = {r["genus"] for r in rows if r["phase2_role"] == "confirmation"}
    assert len(dev) == 75 and len(conf) == 75
    assert not (dev & conf)
    excl = phase1c_excluded_genera(man)
    assert not (excl & (dev | conf))
    crows = list(csv.DictReader(open(cand), delimiter="\t"))
    counts = Counter(r["taxonomic_group"] for r in crows)
    for g, need in TAXONOMIC_GROUP_TARGETS.items():
        assert counts[g] == need, (g, counts[g], need)
    gc_counts = Counter(r["gc_bin"] for r in crows)
    from lib.phase2_panel_selection import GC_BIN_MINIMA
    for b, need in GC_BIN_MINIMA.items():
        assert gc_counts.get(b, 0) >= need, (b, gc_counts.get(b, 0), need)
    if prov_path.is_file():
        prov = json.loads(prov_path.read_text())
        assert prov.get("panel_sha256") == (
            "0ee71c349a405025ac779bfa6733496887e115b245a5546e3944bda04b946449"
        )
        assert "role_wise" in prov
        # Verify SHA of panel file matches provenance
        import hashlib
        h = hashlib.sha256(panel.read_bytes()).hexdigest()
        assert h == prov["panel_sha256"]
