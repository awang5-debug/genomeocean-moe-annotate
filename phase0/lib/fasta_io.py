"""Minimal stdlib FASTA reader/writer for Phase 0.

Handles multi-line sequences, arbitrary header content, and IUPAC ambiguity
codes. Uses upper-case internally; preserves the original case only if the
caller requests it via `keep_case=True`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterator, TextIO


def iter_fasta(source, keep_case: bool = False) -> Iterator[tuple[str, str]]:
    """Yield `(header, sequence)` tuples from a FASTA `source`.

    `source` may be a filesystem path (str or Path) or an open text-mode file
    object. Headers are returned with the leading `>` stripped and trailing
    whitespace removed; only the first whitespace-delimited token is used as
    the "id" by convention (the full header line is returned so callers can
    parse further attributes if needed).

    Sequences are joined across continuation lines with no whitespace, and
    upper-cased unless `keep_case=True`.
    """
    close = False
    if isinstance(source, (str, Path)):
        f: TextIO = open(source, "r")
        close = True
    else:
        f = source

    header: str | None = None
    chunks: list[str] = []
    try:
        for raw in f:
            line = raw.rstrip("\r\n")
            if not line:
                continue
            if line.startswith(">"):
                if header is not None:
                    seq = "".join(chunks)
                    yield header, (seq if keep_case else seq.upper())
                header = line[1:].strip()
                chunks = []
            else:
                # Ignore inline whitespace conservatively.
                chunks.append(line.strip())
        if header is not None:
            seq = "".join(chunks)
            yield header, (seq if keep_case else seq.upper())
    finally:
        if close:
            f.close()


def load_fasta(source) -> dict[str, str]:
    """Load a FASTA file into `{first_token_of_header: sequence}`.

    Raises `ValueError` on duplicate first-token IDs.
    """
    out: dict[str, str] = {}
    for header, seq in iter_fasta(source):
        seq_id = header.split(None, 1)[0]
        if seq_id in out:
            raise ValueError(f"Duplicate FASTA ID: {seq_id!r} in {source}")
        out[seq_id] = seq
    return out


def write_fasta_record(fh: TextIO, header: str, sequence: str, wrap: int = 60) -> None:
    """Write a single FASTA record with line-wrapped sequence.

    `header` is written verbatim after a leading `>` (no whitespace added).
    Set `wrap=0` to disable wrapping.
    """
    fh.write(">")
    fh.write(header)
    fh.write("\n")
    if wrap and wrap > 0:
        for i in range(0, len(sequence), wrap):
            fh.write(sequence[i:i + wrap])
            fh.write("\n")
    else:
        fh.write(sequence)
        fh.write("\n")
