"""Phase 2 panel selection helpers (taxonomic groups, GC bins, Phase 1C exclusion)."""

from __future__ import annotations

import csv
import random
from collections import Counter, defaultdict
from pathlib import Path

from lib.phase2_annotator_config import PANEL_SEED

# Locked composition targets (reviewer plan 2026-07-17)
TAXONOMIC_GROUP_TARGETS: dict[str, int] = {
    "Proteobacteria": 40,
    "Firmicutes": 30,
    "Actinobacteria": 25,
    "Bacteroidota": 20,
    "Archaea": 12,
    "Cyanobacteria": 8,
    "Spirochaetota_or_AT_rich": 8,
    "Other_bacteria": 7,
}

GC_BIN_MINIMA: dict[str, int] = {
    "<35": 15,
    "35-45": 25,
    "45-55": 40,
    "55-65": 25,
    ">65": 20,
}

# Known NCBI ↔ GTDB / rename synonyms for Phase 1C exclusion
GENUS_SYNONYMS: dict[str, set[str]] = {
    "Borreliella": {"Borrelia", "Borreliella"},
    "Borrelia": {"Borrelia", "Borreliella"},
    "Lactiplantibacillus": {"Lactiplantibacillus", "Lactobacillus"},
    "Lactobacillus": {"Lactiplantibacillus", "Lactobacillus"},
    "Clostridioides": {"Clostridioides", "Clostridium"},
    "Mycobacterium": {"Mycobacterium", "Mycolicibacterium"},
}


def gc_bin(gc_fraction: float) -> str:
    """Whole-genome GC as fraction in [0,1]."""
    if gc_fraction < 0.35:
        return "<35"
    if gc_fraction < 0.45:
        return "35-45"
    if gc_fraction < 0.55:
        return "45-55"
    if gc_fraction < 0.65:
        return "55-65"
    return ">65"


def normalize_genus(genus: str) -> str:
    g = (genus or "").strip()
    if g.startswith("g__"):
        g = g[3:]
    return g


def phase1c_excluded_genera(manifest_path: Path) -> set[str]:
    """Genera from Phase 1C manifest plus known synonym spellings."""
    out: set[str] = set()
    with open(manifest_path) as f:
        for row in csv.DictReader(f, delimiter="\t"):
            g = normalize_genus(row.get("genus", ""))
            if not g:
                continue
            out.add(g)
            out |= GENUS_SYNONYMS.get(g, {g})
    return out


def taxonomic_group_from_gtdb(
    *,
    domain: str,
    phylum: str,
    gc_fraction: float | None = None,
) -> str:
    """Map GTDB domain/phylum (+ optional GC) to project taxonomic_group."""
    d = (domain or "").replace("d__", "")
    p = (phylum or "").replace("p__", "")
    arch_phyla = {
        "Halobacteriota", "Methanobacteriota", "Thermoproteota",
        "Nanobdellota", "Nanoarchaeota", "Thermoplasmatota",
        "Hadarchaeota", "Hydrothermarchaeota", "Methanobacteriota_A",
        "Methanobacteriota_B", "Thermoproteota_A",
    }
    if d == "Archaea" or p in arch_phyla or p.startswith("Methano") and d != "Bacteria":
        if d == "Archaea" or p in arch_phyla:
            return "Archaea"

    proteo = {"Pseudomonadota", "Proteobacteria"}
    firm = {"Bacillota", "Firmicutes"}
    actino = {"Actinomycetota", "Actinobacteria", "Actinobacteriota"}
    bacter = {"Bacteroidota", "Bacteroidetes"}
    cyano = {"Cyanobacteriota", "Cyanobacteria"}
    spiro = {"Spirochaetota", "Spirochaetes"}

    if p in proteo or p.startswith("Pseudomonadota"):
        return "Proteobacteria"
    if p in firm or p.startswith("Bacillota") or p.startswith("Firmicutes"):
        return "Firmicutes"
    if p in actino or p.startswith("Actinomycetota") or p.startswith("Actinobacter"):
        return "Actinobacteria"
    if p in bacter or p.startswith("Bacteroid"):
        return "Bacteroidota"
    if p in cyano or p.startswith("Cyano"):
        return "Cyanobacteria"
    if p in spiro or p.startswith("Spirochaet"):
        return "Spirochaetota_or_AT_rich"
    if d == "Archaea":
        return "Archaea"
    if gc_fraction is not None and gc_fraction < 0.35 and d == "Bacteria":
        return "Spirochaetota_or_AT_rich"
    return "Other_bacteria"


def parse_gtdb_lineage(lineage: str) -> dict[str, str]:
    """Parse ``d__…;p__…;…;g__…;s__…`` into rank → name."""
    out: dict[str, str] = {}
    for part in (lineage or "").split(";"):
        part = part.strip()
        if len(part) < 4 or "__" not in part:
            continue
        rank, name = part.split("__", 1)
        out[rank] = name
    return out


def load_gtdb_taxonomy(paths: list[Path]) -> dict[str, dict[str, str]]:
    """Map assembly accession (GCF_/GCA_) → lineage ranks."""
    mapping: dict[str, dict[str, str]] = {}
    for path in paths:
        if not path.is_file():
            continue
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split("\t")
                if len(parts) < 2:
                    continue
                raw_id, lineage = parts[0], parts[1]
                acc = raw_id
                if acc.startswith("RS_") or acc.startswith("GB_"):
                    acc = acc[3:]
                ranks = parse_gtdb_lineage(lineage)
                mapping[acc] = ranks
                if "." in acc:
                    mapping.setdefault(acc.split(".")[0], ranks)
    return mapping


def assembly_tie_break_key(row: dict) -> tuple:
    """Prefer reference, then longest Complete, then lowest accession."""
    cat = row.get("refseq_category", "")
    ref_rank = 0 if cat in {"reference genome", "representative genome"} else 1
    level = row.get("assembly_level", "")
    level_rank = 0 if level == "Complete Genome" else 1
    length = -int(row.get("total_length_bp") or 0)
    acc = row.get("assembly_accession") or row.get("genome_id") or ""
    return (ref_rank, level_rank, length, acc)


def dedupe_one_per_genus(rows: list[dict]) -> list[dict]:
    best: dict[str, dict] = {}
    for row in rows:
        genus = normalize_genus(row.get("genus", ""))
        if not genus:
            continue
        prev = best.get(genus)
        if prev is None or assembly_tie_break_key(row) < assembly_tie_break_key(prev):
            best[genus] = row
    return list(best.values())


def fill_taxonomic_quotas(
    pool: list[dict],
    *,
    targets: dict[str, int] | None = None,
    seed: int = PANEL_SEED,
) -> tuple[list[dict], dict]:
    """Sample without replacement per taxonomic_group until targets."""
    targets = dict(targets or TAXONOMIC_GROUP_TARGETS)
    rng = random.Random(seed)
    by_group: dict[str, list[dict]] = defaultdict(list)
    for row in pool:
        by_group[row.get("taxonomic_group") or "Other_bacteria"].append(row)
    for g in by_group:
        rng.shuffle(by_group[g])

    selected: list[dict] = []
    used_genera: set[str] = set()
    attrition: dict = {"per_group_available": {k: len(v) for k, v in by_group.items()}}
    shortfalls: dict[str, int] = {}

    for group, need in targets.items():
        picked = 0
        for row in by_group.get(group, []):
            genus = normalize_genus(row["genus"])
            if genus in used_genera:
                continue
            selected.append(dict(row))
            used_genera.add(genus)
            picked += 1
            if picked >= need:
                break
        if picked < need:
            shortfalls[group] = need - picked

    if shortfalls:
        remainder: list[dict] = []
        for rows in by_group.values():
            for row in rows:
                genus = normalize_genus(row["genus"])
                if genus not in used_genera:
                    remainder.append(row)
        rng.shuffle(remainder)
        for group, need in list(shortfalls.items()):
            borrowed = 0
            still: list[dict] = []
            for row in remainder:
                if borrowed >= need:
                    still.append(row)
                    continue
                genus = normalize_genus(row["genus"])
                if genus in used_genera:
                    continue
                rec = dict(row)
                rec["notes"] = (rec.get("notes") or "") + f"|borrowed_for:{group}"
                selected.append(rec)
                used_genera.add(genus)
                borrowed += 1
            remainder = still
            if borrowed < need:
                shortfalls[group] = need - borrowed
            else:
                del shortfalls[group]

    attrition["shortfalls_after_fill"] = shortfalls
    attrition["n_selected"] = len(selected)
    return selected, attrition


def enforce_gc_minima(
    selected: list[dict],
    pool: list[dict],
    *,
    minima: dict[str, int] | None = None,
    seed: int = PANEL_SEED,
) -> tuple[list[dict], dict]:
    """Swap within same taxonomic_group to meet GC minima when possible."""
    minima = dict(minima or GC_BIN_MINIMA)
    rng = random.Random(seed + 1)
    selected = [dict(r) for r in selected]
    selected_ids = {r["assembly_accession"] for r in selected}
    used_genera = {normalize_genus(r["genus"]) for r in selected}

    by_group_pool: dict[str, list[dict]] = defaultdict(list)
    for row in pool:
        if row["assembly_accession"] in selected_ids:
            continue
        if normalize_genus(row["genus"]) in used_genera:
            continue
        by_group_pool[row.get("taxonomic_group") or "Other_bacteria"].append(row)
    for g in by_group_pool:
        rng.shuffle(by_group_pool[g])

    swaps: list[dict] = []
    for _ in range(500):
        counts = Counter(r.get("gc_bin") for r in selected)
        short = [b for b, need in minima.items() if counts.get(b, 0) < need]
        if not short:
            break
        target_bin = short[0]
        over = [b for b, n in counts.items() if b and n > minima.get(b, 0)]
        if not over:
            over = [b for b, n in counts.items() if b != target_bin]
        progressed = False
        for i, row in enumerate(selected):
            if row.get("gc_bin") not in over:
                continue
            group = row.get("taxonomic_group") or "Other_bacteria"
            replacement = None
            for cand in by_group_pool.get(group, []):
                if cand.get("gc_bin") != target_bin:
                    continue
                g = normalize_genus(cand["genus"])
                if g in used_genera:
                    continue
                replacement = cand
                break
            if replacement is None:
                continue
            old = selected[i]
            selected[i] = dict(replacement)
            used_genera.discard(normalize_genus(old["genus"]))
            used_genera.add(normalize_genus(replacement["genus"]))
            selected_ids.discard(old["assembly_accession"])
            selected_ids.add(replacement["assembly_accession"])
            by_group_pool[group] = [
                c for c in by_group_pool[group]
                if c["assembly_accession"] != replacement["assembly_accession"]
            ]
            by_group_pool[group].append(old)
            swaps.append({
                "out": old["assembly_accession"],
                "in": replacement["assembly_accession"],
                "group": group,
                "for_gc_bin": target_bin,
            })
            progressed = True
            break
        if not progressed:
            break

    final_counts = dict(Counter(r.get("gc_bin") for r in selected))
    shortfalls = {
        b: need - final_counts.get(b, 0)
        for b, need in minima.items()
        if final_counts.get(b, 0) < need
    }
    return selected, {"swaps": swaps, "gc_counts": final_counts, "gc_shortfalls": shortfalls}
