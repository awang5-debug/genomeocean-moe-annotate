#!/usr/bin/env python3
"""Guardrail: `CDS_METADATA_COLUMNS` in code == column list in the schema doc.

Run with `python3 phase0/tests/test_schema_columns.py`. Returns non-zero on
any drift. This is the CI hook mentioned in `schemas/cds_metadata.md`
§"Deterministic column ordering".
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.schema_columns import CDS_METADATA_COLUMNS  # noqa: E402


SCHEMA_PATH = _HERE.parent / "schemas" / "cds_metadata.md"


def parse_schema_columns(path: Path) -> list[str]:
    """Read column names from the `| \`colname\` | type | ... |` rows in the
    schema doc. Returns them in doc order."""
    cols: list[str] = []
    pattern = re.compile(r"^\|\s*`([a-zA-Z0-9_]+)`\s*\|")
    for line in path.read_text().splitlines():
        m = pattern.match(line)
        if m and not line.startswith("| Column"):
            cols.append(m.group(1))
    return cols


def main() -> int:
    doc_cols = parse_schema_columns(SCHEMA_PATH)

    # Filter out the sidecar array names (`codon_usage`, `aa_composition`,
    # `tetranucleotide`) which live in the same doc's cds_vectors.npz table.
    sidecar_names = {"codon_usage", "aa_composition", "tetranucleotide"}
    doc_cols = [c for c in doc_cols if c not in sidecar_names]

    code_cols = list(CDS_METADATA_COLUMNS)

    if doc_cols == code_cols:
        print(f"OK: {len(code_cols)} columns match between "
              f"schemas/cds_metadata.md and lib/schema_columns.py")
        return 0

    # Report drift precisely.
    doc_set = set(doc_cols)
    code_set = set(code_cols)
    only_doc = doc_set - code_set
    only_code = code_set - doc_set

    print("FAIL: schema doc vs code column drift", file=sys.stderr)
    if only_doc:
        print(f"  only in schema doc: {sorted(only_doc)}", file=sys.stderr)
    if only_code:
        print(f"  only in code:       {sorted(only_code)}", file=sys.stderr)
    if not only_doc and not only_code:
        print("  same set, but different order:", file=sys.stderr)
        for i, (d, c) in enumerate(zip(doc_cols, code_cols)):
            if d != c:
                print(f"    row {i}: doc={d!r} code={c!r}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
