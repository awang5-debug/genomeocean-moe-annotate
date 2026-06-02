#!/usr/bin/env python3
"""
Parse GFF3 annotation files into simplified TSV format for expert
specialization analysis.

Input:  data/reference_genomes/gff3/*.gff
Output: data/reference_genomes/annotations/*.tsv

Each output TSV has columns: contig, start, end, label
Labels: CDS, rRNA, tRNA, ncRNA, intergenic

Usage:
    python scripts/preprocess_annotations.py [--gff-dir PATH] [--output-dir PATH]
"""

import argparse
import logging
import os
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

# GFF3 feature types we care about and their label mapping
FEATURE_MAP = {
    "CDS": "CDS",
    "gene": None,  # skip — we use CDS directly
    "mRNA": None,
    "rRNA": "rRNA",
    "tRNA": "tRNA",
    "ncRNA": "ncRNA",
    "tmRNA": "ncRNA",
    "RNase_P_RNA": "ncRNA",
    "SRP_RNA": "ncRNA",
    "antisense_RNA": "ncRNA",
    "snoRNA": "ncRNA",
    "snRNA": "ncRNA",
    "misc_RNA": "ncRNA",
    "regulatory_region": None,
    "repeat_region": None,
    "mobile_genetic_element": None,
}


def parse_gff3(gff_path: str) -> list[dict]:
    """
    Parse a GFF3 file and extract annotated regions.
    Returns list of {contig, start, end, label} dicts.
    """
    annotations = []
    seen_intervals = set()  # (contig, start, end, label) to deduplicate

    with open(gff_path) as f:
        for line in f:
            line = line.strip()
            if line.startswith("#") or not line:
                continue

            parts = line.split("\t")
            if len(parts) < 9:
                continue

            contig = parts[0]
            feature_type = parts[2]
            start = int(parts[3]) - 1  # GFF3 is 1-based, convert to 0-based
            end = int(parts[4])  # GFF3 end is inclusive, but we use exclusive

            # Map feature type to our label set
            label = FEATURE_MAP.get(feature_type)
            if label is None:
                continue

            # Deduplicate
            key = (contig, start, end, label)
            if key in seen_intervals:
                continue
            seen_intervals.add(key)

            annotations.append({
                "contig": contig,
                "start": start,
                "end": end,
                "label": label,
            })

    # Sort by contig, then start position
    annotations.sort(key=lambda a: (a["contig"], a["start"]))
    return annotations


def write_tsv(annotations: list[dict], output_path: str):
    """Write annotations to TSV format."""
    with open(output_path, "w") as f:
        f.write("contig\tstart\tend\tlabel\n")
        for a in annotations:
            f.write(f"{a['contig']}\t{a['start']}\t{a['end']}\t{a['label']}\n")


def summarize_annotations(annotations: list[dict], genome_name: str):
    """Print a summary of annotation counts."""
    label_counts = {}
    total_bp = {}
    for a in annotations:
        label = a["label"]
        label_counts[label] = label_counts.get(label, 0) + 1
        total_bp[label] = total_bp.get(label, 0) + (a["end"] - a["start"])

    logging.info("  %s: %d annotations", genome_name, len(annotations))
    for label in ["CDS", "rRNA", "tRNA", "ncRNA"]:
        count = label_counts.get(label, 0)
        bp = total_bp.get(label, 0)
        logging.info("    %s: %d features, %d bp", label, count, bp)


def main():
    parser = argparse.ArgumentParser(description="Preprocess GFF3 annotations")
    parser.add_argument(
        "--gff-dir",
        type=str,
        default="data/reference_genomes/gff3",
        help="Directory containing GFF3 files",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="data/reference_genomes/annotations",
        help="Output directory for TSV files",
    )
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    gff_files = sorted(Path(args.gff_dir).glob("*.gff"))
    if not gff_files:
        logging.error("No GFF files found in %s", args.gff_dir)
        return

    logging.info("Processing %d GFF files from %s", len(gff_files), args.gff_dir)

    for gff_path in gff_files:
        genome_name = gff_path.stem
        logging.info("Processing %s...", genome_name)

        annotations = parse_gff3(str(gff_path))
        if not annotations:
            logging.warning("  No annotations extracted from %s", gff_path.name)
            continue

        output_path = os.path.join(args.output_dir, f"{genome_name}.tsv")
        write_tsv(annotations, output_path)
        summarize_annotations(annotations, genome_name)
        logging.info("  Saved %s", output_path)

    logging.info("Done. Annotations saved to %s/", args.output_dir)


if __name__ == "__main__":
    main()
