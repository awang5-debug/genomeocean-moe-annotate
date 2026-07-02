"""Canonical column order for `cds_metadata.tsv`.

Kept in one place so the extractor, the vector-computer, the split pipeline,
and any downstream reader agree on the header row.

Any change here MUST be reflected in `phase0/schemas/cds_metadata.md` and vice
versa. A CI test (to be added) will compare `CDS_METADATA_COLUMNS` against a
grep of the schema doc.
"""

from __future__ import annotations


# Column groups mirror the schema doc sections one-for-one.
_IDENTITY = (
    "cds_id", "genome_id", "contig_id",
    "start", "end", "strand", "gene_index",
)

_SEQUENCE = (
    "nt_length", "aa_length",
    "gc_content", "gc3_content", "ambiguous_frac",
    "nt_sha1", "aa_sha1",
)

_ELIGIBILITY = (
    "pseudogene_flag", "partial_flag",
    "internal_stop_flag", "nonstandard_code_flag",
    "low_complexity_flag", "eligible",
)

_TAXONOMY = (
    "taxid", "superkingdom", "phylum",
    "class_", "order_", "family_tax",
    "genus", "species",
)

_LABELS_RAW = (
    "product_name", "product_is_generic",
    "pfam_ids", "interpro_ids", "tigrfam_ids",
    "eggnog_og", "cog_id", "kegg_ko",
)

_LABELS_DERIVED = (
    "primary_family_label", "primary_family_source",
    "broad_label", "domain_architecture", "label_confidence",
)

_SPLITS = (
    "split_random", "split_leave_genome", "split_leave_genus",
    "cluster_90", "cluster_70", "cluster_50",
)


CDS_METADATA_COLUMNS: tuple[str, ...] = (
    _IDENTITY
    + _SEQUENCE
    + _ELIGIBILITY
    + _TAXONOMY
    + _LABELS_RAW
    + _LABELS_DERIVED
    + _SPLITS
)


# Empty-string defaults for downstream-populated columns. Used by the
# extractor to guarantee every emitted row has all 47 fields even when the
# label pipeline / split pipeline haven't run yet.
_EMPTY_DEFAULTS: dict[str, str] = {
    # Raw labels (populated by 04_traditional_labels.py)
    "pfam_ids": "",
    "interpro_ids": "",
    "tigrfam_ids": "",
    "eggnog_og": "",
    "cog_id": "",
    "kegg_ko": "",
    # Derived labels (populated by 05_family_labels.py / 06_broad_labels.py)
    "primary_family_label": "",
    "primary_family_source": "",
    "broad_label": "",
    "domain_architecture": "",
    "label_confidence": "none",
    # Splits (populated by 07_splits.py)
    "split_random": "",
    "split_leave_genome": "",
    "split_leave_genus": "",
    "cluster_90": "",
    "cluster_70": "",
    "cluster_50": "",
}


def empty_row() -> dict[str, str]:
    """Return a dict pre-populated with empty strings for all 47 columns."""
    return {col: _EMPTY_DEFAULTS.get(col, "") for col in CDS_METADATA_COLUMNS}


def format_row(row: dict[str, object]) -> list[str]:
    """Serialize a metadata dict into a TSV-safe list of strings.

    Booleans → `True` / `False`. `None` → `""`. Everything else → `str(...)`.
    Tab and newline characters in values are replaced with spaces so a single
    misbehaving field can never break TSV parsing downstream.
    """
    out: list[str] = []
    for col in CDS_METADATA_COLUMNS:
        v = row.get(col, _EMPTY_DEFAULTS.get(col, ""))
        if v is None:
            s = ""
        elif isinstance(v, bool):
            s = "True" if v else "False"
        elif isinstance(v, float):
            # avoid `nan` / `inf` sneaking in; caller should have caught these
            s = repr(v)
        else:
            s = str(v)
        s = s.replace("\t", " ").replace("\n", " ").replace("\r", " ")
        out.append(s)
    return out


def header_line() -> str:
    return "\t".join(CDS_METADATA_COLUMNS)
