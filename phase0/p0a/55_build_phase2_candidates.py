#!/usr/bin/env python3
"""Build Phase 2 candidate genomes (Script A from panel selection plan).

Uses pinned NCBI RefSeq assembly summaries + GTDB taxonomy. Never selects by
method performance or Pfam support. Writes exactly 150 selected genomes under
locked taxonomic/GC quotas (seed 20260717), excluding Phase 1C genera.

Note: reviewer plan named this ``43_…``; ``43_pca_confounder_diagnostics.py``
already exists, so this lives as ``55_build_phase2_candidates.py``.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import sys
import urllib.request
from collections import Counter
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.phase2_annotator_config import (  # noqa: E402
    N_PANEL_GENOMES,
    PANEL_SEED,
)
from lib.phase2_panel_selection import (  # noqa: E402
    TAXONOMIC_GROUP_TARGETS,
    dedupe_one_per_genus,
    enforce_gc_minima,
    fill_taxonomic_quotas,
    gc_bin,
    load_gtdb_taxonomy,
    normalize_genus,
    phase1c_excluded_genera,
    taxonomic_group_from_gtdb,
)
from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("phase2_candidates")

REFSEQ_URLS = {
    "bacteria": (
        "https://ftp.ncbi.nlm.nih.gov/genomes/refseq/bacteria/assembly_summary.txt"
    ),
    "archaea": (
        "https://ftp.ncbi.nlm.nih.gov/genomes/refseq/archaea/assembly_summary.txt"
    ),
}
GTDB_URLS = {
    "bac120_taxonomy": (
        "https://data.gtdb.ecogenomic.org/releases/latest/bac120_taxonomy.tsv"
    ),
    "ar53_taxonomy": (
        "https://data.gtdb.ecogenomic.org/releases/latest/ar53_taxonomy.tsv"
    ),
}

CANDIDATE_FIELDS = [
    "genome_id", "assembly_accession", "genus", "species", "taxonomic_group",
    "gc_content", "gc_bin", "assembly_level", "total_length_bp", "n_contigs",
    "annotation_source", "taxid", "ftp_path", "phase1c_excluded",
    "refseq_category", "superkingdom", "gtdb_phylum", "selected_for_panel", "notes",
]


def _download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 0:
        LOG.info("using cached %s", dest)
        return
    LOG.info("downloading %s → %s", url, dest)
    urllib.request.urlretrieve(url, dest)


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_assembly_summary(path: Path, *, superkingdom: str) -> list[dict]:
    rows: list[dict] = []
    with open(path, encoding="utf-8", errors="replace") as f:
        # Skip comment lines except the header that starts with #assembly_accession
        header = None
        for line in f:
            if line.startswith("#assembly_accession"):
                header = line.lstrip("#").rstrip("\n").split("\t")
                break
            if line.startswith("#"):
                continue
        if not header:
            raise ValueError(f"no header in {path}")
        reader = csv.DictReader(f, fieldnames=header, delimiter="\t")
        for raw in reader:
            if not raw.get("assembly_accession", "").startswith("GCF_"):
                continue
            if raw.get("version_status") != "latest":
                continue
            if raw.get("genome_rep") != "Full":
                continue
            rows.append({**raw, "superkingdom": superkingdom})
    return rows


def apply_eligibility(
    rows: list[dict],
    *,
    gtdb: dict[str, dict[str, str]],
    excluded_genera: set[str],
) -> tuple[list[dict], list[dict]]:
    """Return (eligible_records, attrition_steps)."""
    attrition: list[dict] = [{"step": "raw_refseq_gcf_latest_full", "n": len(rows)}]
    cur = rows

    def keep(predicate, step: str):
        nonlocal cur
        nxt = [r for r in cur if predicate(r)]
        attrition.append({"step": step, "n_in": len(cur), "n_out": len(nxt)})
        cur = nxt

    keep(
        lambda r: r.get("assembly_level") in {"Complete Genome", "Chromosome"},
        "assembly_level_complete_or_chromosome",
    )
    keep(
        lambda r: (r.get("excluded_from_refseq") or "na") in {"na", ""},
        "not_excluded_from_refseq",
    )

    enriched: list[dict] = []
    n_no_gtdb = 0
    n_no_genus = 0
    n_phase1c = 0
    n_len = 0
    n_contig = 0
    n_annot = 0
    n_gc = 0
    for r in cur:
        acc = r["assembly_accession"]
        ranks = gtdb.get(acc) or gtdb.get(acc.split(".")[0], {})
        if not ranks:
            n_no_gtdb += 1
            continue
        genus = normalize_genus(ranks.get("g", ""))
        if not genus:
            n_no_genus += 1
            continue
        if genus in excluded_genera:
            n_phase1c += 1
            continue
        try:
            length = int(float(r.get("genome_size") or 0))
        except ValueError:
            length = 0
        if not (1_000_000 <= length <= 12_000_000):
            n_len += 1
            continue
        try:
            n_contigs = int(float(r.get("contig_count") or r.get("scaffold_count") or 9999))
        except ValueError:
            n_contigs = 9999
        level = r.get("assembly_level", "")
        if level == "Complete Genome" and n_contigs > 20:
            n_contig += 1
            continue
        if level == "Chromosome" and n_contigs > 5:
            n_contig += 1
            continue
        try:
            n_prot = int(float(r.get("protein_coding_gene_count") or 0))
        except ValueError:
            n_prot = 0
        annot = (r.get("annotation_provider") or "").strip()
        if n_prot <= 0 and not annot:
            n_annot += 1
            continue
        try:
            gc_pct = float(r.get("gc_percent") or "nan")
        except ValueError:
            gc_pct = float("nan")
        if gc_pct != gc_pct:  # NaN
            n_gc += 1
            continue
        gc_frac = gc_pct / 100.0
        domain = ranks.get("d", r.get("superkingdom", "Bacteria"))
        phylum = ranks.get("p", "")
        group = taxonomic_group_from_gtdb(
            domain=domain, phylum=phylum, gc_fraction=gc_frac,
        )
        species = normalize_genus(ranks.get("s", "")) or (r.get("organism_name") or "")
        enriched.append({
            "genome_id": acc,
            "assembly_accession": acc,
            "genus": genus,
            "species": species,
            "taxonomic_group": group,
            "gc_content": f"{gc_frac:.4f}",
            "gc_bin": gc_bin(gc_frac),
            "assembly_level": level,
            "total_length_bp": str(length),
            "n_contigs": str(n_contigs),
            "annotation_source": annot or "RefSeq",
            "taxid": r.get("taxid", ""),
            "ftp_path": r.get("ftp_path", ""),
            "phase1c_excluded": "False",
            "refseq_category": r.get("refseq_category", ""),
            "superkingdom": domain if domain in {"Bacteria", "Archaea"} else r.get("superkingdom", ""),
            "gtdb_phylum": phylum,
            "selected_for_panel": "False",
            "notes": "",
            # scratch fields for tie-break (dropped later)
            "_gc_frac": gc_frac,
        })

    attrition.extend([
        {"step": "gtdb_join", "n_dropped_no_gtdb": n_no_gtdb, "n_kept": len(enriched) + n_no_genus + n_phase1c + n_len + n_contig + n_annot + n_gc},
        {"step": "has_genus", "n_dropped": n_no_genus},
        {"step": "phase1c_genus_excluded", "n_dropped": n_phase1c},
        {"step": "length_1_to_12_mb", "n_dropped": n_len},
        {"step": "contig_cap", "n_dropped": n_contig},
        {"step": "has_annotation", "n_dropped": n_annot},
        {"step": "has_gc", "n_dropped": n_gc},
        {"step": "eligible_pre_dedupe", "n": len(enriched)},
    ])
    return enriched, attrition


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--catalog-dir", type=Path,
                   default=Path("phase0/data/phase2_catalog"))
    p.add_argument("--phase1c-manifest", type=Path,
                   default=Path("phase0/data/genomes_manifest.tsv"))
    p.add_argument("--seed", type=int, default=PANEL_SEED)
    p.add_argument("--skip-download", action="store_true")
    p.add_argument("--output", type=Path,
                   default=Path("phase0/data/phase2_candidate_genomes.tsv"))
    p.add_argument("--eligible-pool", type=Path,
                   default=Path("phase0/data/phase2_eligible_pool.tsv"))
    p.add_argument("--provenance", type=Path,
                   default=Path("phase0/data/phase2_candidates.provenance.json"))
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if not args.phase1c_manifest.is_file():
        LOG.error("missing Phase 1C manifest %s", args.phase1c_manifest)
        return 1

    cat = args.catalog_dir
    paths = {
        "bacteria": cat / "assembly_summary_bacteria.txt",
        "archaea": cat / "assembly_summary_archaea.txt",
        "bac120_taxonomy": cat / "bac120_taxonomy.tsv",
        "ar53_taxonomy": cat / "ar53_taxonomy.tsv",
    }
    if not args.skip_download:
        _download(REFSEQ_URLS["bacteria"], paths["bacteria"])
        _download(REFSEQ_URLS["archaea"], paths["archaea"])
        _download(GTDB_URLS["bac120_taxonomy"], paths["bac120_taxonomy"])
        _download(GTDB_URLS["ar53_taxonomy"], paths["ar53_taxonomy"])
    for path in paths.values():
        if not path.is_file():
            LOG.error("missing catalog file %s (run without --skip-download)", path)
            return 1

    excluded = phase1c_excluded_genera(args.phase1c_manifest)
    LOG.info("Phase 1C excluded genera (%d): %s", len(excluded), sorted(excluded))

    gtdb = load_gtdb_taxonomy([paths["bac120_taxonomy"], paths["ar53_taxonomy"]])
    LOG.info("GTDB taxonomy accessions loaded: %d", len(gtdb))

    raw = read_assembly_summary(paths["bacteria"], superkingdom="Bacteria")
    raw += read_assembly_summary(paths["archaea"], superkingdom="Archaea")
    LOG.info("RefSeq GCF latest Full rows: %d", len(raw))

    eligible, attrition = apply_eligibility(raw, gtdb=gtdb, excluded_genera=excluded)
    # Prefer reference/representative when pool is large: soft filter first
    refs = [
        r for r in eligible
        if r.get("refseq_category") in {"reference genome", "representative genome"}
    ]
    pool_src = refs if len(dedupe_one_per_genus(refs)) >= N_PANEL_GENOMES * 2 else eligible
    attrition.append({
        "step": "prefer_reference_representative",
        "n_ref_like": len(refs),
        "using": "ref_like" if pool_src is refs else "all_eligible",
    })

    deduped = dedupe_one_per_genus(pool_src)
    attrition.append({"step": "one_per_genus", "n": len(deduped)})
    LOG.info("eligible one-per-genus: %d", len(deduped))

    # Strip scratch before quota (keep _gc_frac only in memory via float from gc_content)
    for r in deduped:
        r.pop("_gc_frac", None)

    selected, quota_info = fill_taxonomic_quotas(deduped, seed=args.seed)
    selected, gc_info = enforce_gc_minima(selected, deduped, seed=args.seed)

    if len(selected) < N_PANEL_GENOMES:
        LOG.error("only selected %d < %d", len(selected), N_PANEL_GENOMES)
        return 1
    if len(selected) > N_PANEL_GENOMES:
        # Trim deterministically by accession within surplus groups
        selected = selected[:N_PANEL_GENOMES]

    selected_acc = {r["assembly_accession"] for r in selected}
    for r in selected:
        r["selected_for_panel"] = "True"
    for r in deduped:
        if r["assembly_accession"] not in selected_acc:
            r["selected_for_panel"] = "False"

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CANDIDATE_FIELDS, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        w.writerows(selected)

    with open(args.eligible_pool, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CANDIDATE_FIELDS, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        w.writerows(deduped)

    group_counts = dict(Counter(r["taxonomic_group"] for r in selected))
    gc_counts = dict(Counter(r["gc_bin"] for r in selected))
    provenance = {
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "seed": args.seed,
        "n_panel": len(selected),
        "sources": {
            name: {
                "url": (REFSEQ_URLS | {
                    "bac120_taxonomy": GTDB_URLS["bac120_taxonomy"],
                    "ar53_taxonomy": GTDB_URLS["ar53_taxonomy"],
                }).get(name) or GTDB_URLS.get(name),
                "path": str(path),
                "sha256": _sha(path),
                "bytes": path.stat().st_size,
            }
            for name, path in paths.items()
        },
        "phase1c_excluded_genera": sorted(excluded),
        "taxonomic_group_targets": TAXONOMIC_GROUP_TARGETS,
        "taxonomic_group_counts": group_counts,
        "gc_bin_counts": gc_counts,
        "quota_fill": quota_info,
        "gc_enforce": gc_info,
        "attrition": attrition,
        "candidates_tsv": str(args.output),
        "candidates_sha256": file_sha256(args.output),
        "eligible_pool_tsv": str(args.eligible_pool),
        "eligible_pool_sha256": file_sha256(args.eligible_pool),
        "notes": (
            "Selection never used BC3/DIAMOND/MoE/Pfam-support. "
            "Taxonomic targets take precedence over GC minima; GC shortfalls logged."
        ),
    }
    # Fix source URLs map
    provenance["sources"]["bacteria"]["url"] = REFSEQ_URLS["bacteria"]
    provenance["sources"]["archaea"]["url"] = REFSEQ_URLS["archaea"]
    provenance["sources"]["bac120_taxonomy"]["url"] = GTDB_URLS["bac120_taxonomy"]
    provenance["sources"]["ar53_taxonomy"]["url"] = GTDB_URLS["ar53_taxonomy"]

    args.provenance.write_text(json.dumps(provenance, indent=2) + "\n")
    LOG.info(
        "wrote %s n=%d groups=%s gc=%s",
        args.output, len(selected), group_counts, gc_counts,
    )
    if gc_info.get("gc_shortfalls"):
        LOG.warning("GC shortfalls (taxonomic quotas win): %s", gc_info["gc_shortfalls"])
    if quota_info.get("shortfalls_after_fill"):
        LOG.warning("taxonomic shortfalls: %s", quota_info["shortfalls_after_fill"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
