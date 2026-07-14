"""Unit tests for composition-weak slice helpers (no MMseqs required)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
P0A = ROOT / "phase0" / "p0a"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_middle_inframe_window_codon_aligned():
    pytest.importorskip("numpy")
    frag = _load("frag32", P0A / "32_build_short_fragments.py")
    seq = "A" * 1200
    window, start, end = frag.middle_inframe_window(seq, 600)
    assert len(window) == 600
    assert start % 3 == 0
    assert end - start == 600
    assert seq[start:end] == window


def test_middle_inframe_rejects_bad_length():
    pytest.importorskip("numpy")
    frag = _load("frag32b", P0A / "32_build_short_fragments.py")
    with pytest.raises(ValueError):
        frag.middle_inframe_window("ATG" * 100, 601)


def test_remote_select_respects_pident_threshold():
    pytest.importorskip("numpy")
    rem = _load("rem30", P0A / "30_build_remote_family_slice.py")

    rows = [
        {
            "cds_id": "q1", "genus": "G1", "cluster_70": "c1",
            "eligible": "True", "split_leave_genus": "query",
        },
        {
            "cds_id": "a1", "genus": "G2", "cluster_70": "c2",
            "eligible": "True", "split_leave_genus": "atlas",
        },
        {
            "cds_id": "a2", "genus": "G3", "cluster_70": "c3",
            "eligible": "True", "split_leave_genus": "atlas",
        },
        {
            "cds_id": "a3", "genus": "G4", "cluster_70": "c4",
            "eligible": "True", "split_leave_genus": "atlas",
        },
        {
            "cds_id": "a4", "genus": "G5", "cluster_70": "c5",
            "eligible": "True", "split_leave_genus": "atlas",
        },
        {
            "cds_id": "a5", "genus": "G6", "cluster_70": "c6",
            "eligible": "True", "split_leave_genus": "atlas",
        },
    ]
    # Matches 08_retrieval.load_family_label_map shape: cds_id → row dict
    family_map = {
        "q1": {"cds_id": "q1", "primary_family_label": "PF00001"},
        "a1": {"cds_id": "a1", "primary_family_label": "PF00001"},
        "a2": {"cds_id": "a2", "primary_family_label": "PF00001"},
        "a3": {"cds_id": "a3", "primary_family_label": "PF00001"},
        "a4": {"cds_id": "a4", "primary_family_label": "PF00001"},
        "a5": {"cds_id": "a5", "primary_family_label": "PF00001"},
    }

    atlas_idx = [1, 2, 3, 4, 5]
    query_idx = [0]
    pident_high = {("q1", f"a{i}"): 55.0 for i in range(1, 6)}
    kept, qc = rem.select_remote_queries(
        rows=rows,
        family_map=family_map,
        atlas_idx=atlas_idx,
        query_idx=query_idx,
        pident=pident_high,
        max_pident=40.0,
        min_same_family=5,
        identity="hard",
    )
    assert kept == []
    assert qc.get("filtered_high_id", 0) == 1

    pident_low = {("q1", f"a{i}"): 25.0 for i in range(1, 6)}
    kept2, _qc2 = rem.select_remote_queries(
        rows=rows,
        family_map=family_map,
        atlas_idx=atlas_idx,
        query_idx=query_idx,
        pident=pident_low,
        max_pident=40.0,
        min_same_family=5,
        identity="hard",
    )
    assert len(kept2) == 1
    assert kept2[0]["cds_id"] == "q1"
    assert float(kept2[0]["max_same_family_aa_id"]) == 25.0
    assert kept2[0]["id_source"] == "observed"

    # Missing m8 → default zero unless require_observed
    kept3, qc3 = rem.select_remote_queries(
        rows=rows,
        family_map=family_map,
        atlas_idx=atlas_idx,
        query_idx=query_idx,
        pident={},
        max_pident=40.0,
        min_same_family=5,
        identity="hard",
        require_observed=False,
    )
    assert len(kept3) == 1
    assert kept3[0]["id_source"] == "default_zero"
    kept4, qc4 = rem.select_remote_queries(
        rows=rows,
        family_map=family_map,
        atlas_idx=atlas_idx,
        query_idx=query_idx,
        pident={},
        max_pident=40.0,
        min_same_family=5,
        identity="hard",
        require_observed=True,
    )
    assert kept4 == []
    assert qc4.get("no_observed_m8", 0) == 1


def test_load_query_id_set_from_tsv(tmp_path: Path):
    pytest.importorskip("numpy")
    ret = _load("ret08", P0A / "08_retrieval.py")
    p = tmp_path / "slice.tsv"
    p.write_text("cds_id\tprimary_family_label\nq1\tPF1\nq2\tPF2\n")
    ids = ret.load_query_id_set(p)
    assert ids == {"q1", "q2"}


def test_load_query_id_set_one_per_line(tmp_path: Path):
    pytest.importorskip("numpy")
    ret = _load("ret08b", P0A / "08_retrieval.py")
    p = tmp_path / "ids.txt"
    p.write_text("a|b|1|2|+|0\nc|d|3|4|-|1\n")
    ids = ret.load_query_id_set(p)
    assert ids == {"a|b|1|2|+|0", "c|d|3|4|-|1"}
