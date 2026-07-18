"""Minimal stdlib GFF3 parser for Phase 0.

Only what the CDS extractor needs: iterate rows, decode the attribute column,
and expose helpers for the CDS + gene + pseudogene feature types. No indexing,
no coordinate arithmetic, no interval trees — those live in the caller.

GFF3 spec reference: https://github.com/The-Sequence-Ontology/Specifications/blob/master/gff3.md
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, TextIO
from urllib.parse import unquote

from lib.text_open import open_text


GFF_COLUMNS = (
    "seqid", "source", "type", "start", "end",
    "score", "strand", "phase", "attributes",
)


@dataclass(frozen=True)
class GffFeature:
    seqid: str
    source: str
    type: str
    start: int   # 1-based inclusive
    end: int     # 1-based inclusive
    score: str
    strand: str
    phase: str
    attributes: dict[str, str]


@dataclass(frozen=True)
class GffPragmas:
    """Metadata pragmas parsed from `##` and `#!` header lines."""
    sequence_regions: dict[str, tuple[int, int]]  # seqid -> (start, end)
    species_taxid: int | None
    assembly_accession: str | None
    genome_build: str | None
    processor: str | None
    gff_version: str | None


def _parse_attributes(attr_col: str) -> dict[str, str]:
    """Decode a GFF3 attribute column into a `{key: value}` dict.

    Values are URL-decoded. Multi-value fields (e.g. `Dbxref=a,b,c`) are kept
    as the raw comma-joined string — callers split on `,` if they need to.
    """
    if not attr_col or attr_col == ".":
        return {}
    out: dict[str, str] = {}
    for pair in attr_col.split(";"):
        pair = pair.strip()
        if not pair:
            continue
        if "=" not in pair:
            # tolerate malformed; store as key with empty value
            out[unquote(pair)] = ""
            continue
        k, v = pair.split("=", 1)
        out[unquote(k)] = unquote(v)
    return out


def iter_gff(source) -> Iterator[GffFeature | str]:
    """Yield `GffFeature` for data rows, and raw `##…` / `#!…` header lines
    as strings so callers can pluck out taxid / assembly / etc. Comment lines
    starting with `#` (but not `##` or `#!`) are skipped silently.
    """
    close = False
    if isinstance(source, (str, Path)):
        f, close = open_text(source)
    else:
        f = source
        close = False

    try:
        for raw in f:
            line = raw.rstrip("\r\n")
            if not line:
                continue
            if line.startswith("##") or line.startswith("#!"):
                yield line
                continue
            if line.startswith("#"):
                continue

            parts = line.split("\t")
            if len(parts) != 9:
                # skip malformed; log to stderr in caller if desired
                continue
            seqid, source_, type_, start_s, end_s, score, strand, phase, attr_s = parts
            try:
                start = int(start_s)
                end = int(end_s)
            except ValueError:
                continue
            yield GffFeature(
                seqid=seqid, source=source_, type=type_,
                start=start, end=end,
                score=score, strand=strand, phase=phase,
                attributes=_parse_attributes(attr_s),
            )
    finally:
        if close:
            f.close()


def parse_pragmas(source) -> GffPragmas:
    """One-shot header parser: reads `##` / `#!` lines only. Fast because it
    stops at the first non-header line."""
    sequence_regions: dict[str, tuple[int, int]] = {}
    species_taxid: int | None = None
    assembly_accession: str | None = None
    genome_build: str | None = None
    processor: str | None = None
    gff_version: str | None = None

    close = False
    if isinstance(source, (str, Path)):
        f, close = open_text(source)
    else:
        f = source
        close = False

    try:
        for raw in f:
            line = raw.rstrip("\r\n")
            if not line:
                continue
            if not (line.startswith("##") or line.startswith("#!") or line.startswith("#")):
                break  # end of header block
            if line.startswith("##sequence-region"):
                tokens = line.split()
                if len(tokens) >= 4:
                    try:
                        sequence_regions[tokens[1]] = (int(tokens[2]), int(tokens[3]))
                    except ValueError:
                        pass
            elif line.startswith("##species"):
                # `##species https://.../wwwtax.cgi?id=NNNNN`
                idx = line.find("id=")
                if idx >= 0:
                    tail = line[idx + 3:].split("&", 1)[0].strip()
                    try:
                        species_taxid = int(tail)
                    except ValueError:
                        pass
            elif line.startswith("#!genome-build-accession"):
                # `#!genome-build-accession NCBI_Assembly:GCF_000005845.2`
                tail = line.split(None, 1)[1] if " " in line else ""
                if ":" in tail:
                    assembly_accession = tail.split(":", 1)[1].strip()
                else:
                    assembly_accession = tail.strip() or None
            elif line.startswith("#!genome-build"):
                genome_build = line.split(None, 1)[1].strip() if " " in line else None
            elif line.startswith("#!processor"):
                processor = line.split(None, 1)[1].strip() if " " in line else None
            elif line.startswith("##gff-version"):
                gff_version = line.split(None, 1)[1].strip() if " " in line else None
    finally:
        if close:
            f.close()

    return GffPragmas(
        sequence_regions=sequence_regions,
        species_taxid=species_taxid,
        assembly_accession=assembly_accession,
        genome_build=genome_build,
        processor=processor,
        gff_version=gff_version,
    )
