#!/usr/bin/env python3
"""Diagnose why gap family retrieval sees 0 labeled atlas/queries (Workstream A mode b)."""

from __future__ import annotations

import csv
import sys
from pathlib import Path


def _ids_from_members(path: Path) -> list[str]:
    text = path.read_text().splitlines()
    if not text:
        return []
    if "\t" in text[0] and "cds_id" in text[0].split("\t"):
        with open(path) as f:
            return [r["cds_id"] for r in csv.DictReader(f, delimiter="\t") if r.get("cds_id")]
    out = []
    for ln in text:
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        out.append(ln.split("\t")[0])
    return out


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    meta_path = root / "phase0/cds_phase2/cds_metadata.tsv"
    atlas_path = root / "phase0/atlas/phase2_development_atlas_members.tsv"
    gap_path = root / "phase0/diamond_phase2/confirm/gap_query_ids.tsv"
    hmmer_path = root / "phase0/labels/family_labels_hmmer.tsv"

    for p in (meta_path, atlas_path, gap_path):
        if not p.is_file():
            print("MISSING", p, file=sys.stderr)
            return 1

    meta = list(csv.DictReader(open(meta_path), delimiter="\t"))
    meta_ids = {r["cds_id"] for r in meta if r.get("cds_id")}
    print("metadata_n", len(meta_ids))
    print("has_primary_family_label_col", "primary_family_label" in (meta[0] if meta else {}))
    n_fam_meta = sum(1 for r in meta if (r.get("primary_family_label") or "").strip())
    print("metadata_with_primary_family_label", n_fam_meta)

    atlas = _ids_from_members(atlas_path)
    atlas_set = set(atlas)
    print("atlas_n", len(atlas))
    print("atlas_in_meta", sum(1 for x in atlas if x in meta_ids))

    with open(gap_path) as f:
        grows = list(csv.DictReader(f, delimiter="\t"))
    gaps = [(r.get("cds_id") or r.get("query_cds_id") or "") for r in grows]
    gaps = [g for g in gaps if g]
    gap_set = set(gaps)
    print("gap_n", len(gaps))
    print("gaps_in_meta", sum(1 for g in gaps if g in meta_ids))
    print(
        "gaps_eligible",
        sum(1 for r in meta if r["cds_id"] in gap_set and r.get("eligible") == "True"),
    )
    print(
        "gaps_with_meta_family",
        sum(
            1
            for r in meta
            if r["cds_id"] in gap_set and (r.get("primary_family_label") or "").strip()
        ),
    )

    hmmer_n = 0
    hmmer_meta = 0
    hmmer_atlas = 0
    hmmer_gaps = 0
    if hmmer_path.is_file():
        h = {
            r["cds_id"]
            for r in csv.DictReader(open(hmmer_path), delimiter="\t")
            if r.get("cds_id")
        }
        hmmer_n = len(h)
        hmmer_meta = len(h & meta_ids)
        hmmer_atlas = len(h & atlas_set)
        hmmer_gaps = len(h & gap_set)
        print("hmmer_n", hmmer_n)
        print("hmmer_intersect_meta", hmmer_meta)
        print("hmmer_intersect_atlas", hmmer_atlas)
        print("hmmer_intersect_gaps", hmmer_gaps)
    else:
        print("hmmer_n", 0)
        print("hmmer_file_missing", str(hmmer_path))

    if n_fam_meta == 0 and hmmer_meta == 0:
        hint = "NO_PHASE2_FAMILY_LABELS"
    elif hmmer_meta == 0 and n_fam_meta > 0:
        hint = "USE_METADATA_FAMILY_NOT_HMMER"
    else:
        hint = "FAMILY_LABELS_PRESENT_CHECK_ELIGIBLE_AND_ATLAS_JOIN"
    print("diagnosis_hint", hint)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
